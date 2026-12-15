"""
voice_command_node.py
---------------------
ROS 2 STT node using Whisper.
- Sample rate automatically detected from the device
- Resampled to 16000 Hz for Whisper (np.interp, no scipy)
- device_index and sample_rate configurable as ROS parameters
"""

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from llm_app_skill_msgs.action import LlmApp
from std_skills.msg import Meta
from llm_app.intent_classifier import VOICE_CALLER, is_confirmation
from llm_app.voice_calibration import threshold_from_noise

import numpy as np
import sys
import threading
import time

# Longer than the longest skill timeout (execute_tasks, 600 s) plus the LLM
RESULT_TIMEOUT_S = 660.0

try:
    import pyaudio
    PYAUDIO_OK = True
except ImportError:
    PYAUDIO_OK = False

try:
    import whisper
    WHISPER_OK = True
except ImportError:
    WHISPER_OK = False



WHISPER_SR = 16000   # Whisper always wants 16 kHz
CHUNK      = 1024


class VoiceCommandNode(Node):

    def __init__(self):
        super().__init__('voice_command_node')
        self._cb_group = ReentrantCallbackGroup()

        self.declare_parameter('whisper_model',  'base')
        # Fixed speech threshold, used when calibrate_sec is 0.
        self.declare_parameter('rms_threshold',  600)
        # At startup the node listens this long to the background noise (stay silent) and
        # sets the threshold to noise_factor x noise, never below rms_floor. 0 = off.
        self.declare_parameter('calibrate_sec',  1.5)
        self.declare_parameter('noise_factor',   3.0)
        self.declare_parameter('rms_floor',      100)
        self.declare_parameter('silence_sec',    1.5)
        self.declare_parameter('min_speech_sec', 1.0)
        self.declare_parameter('language',       'en')
        # -1 = use the system's default device
        self.declare_parameter('device_index',   -1)
        # 0  = auto-detect from the device
        self.declare_parameter('sample_rate',    0)

        model_name     = self.get_parameter('whisper_model').value
        self._rms_th   = self.get_parameter('rms_threshold').value
        self._sil_s    = self.get_parameter('silence_sec').value
        self._min_s    = self.get_parameter('min_speech_sec').value
        self._lang     = self.get_parameter('language').value or None
        self._dev_idx  = self.get_parameter('device_index').value
        self._sr_param = self.get_parameter('sample_rate').value
        self._calibrate_s = self.get_parameter('calibrate_sec').value
        self._noise_factor = self.get_parameter('noise_factor').value
        self._rms_floor = self.get_parameter('rms_floor').value
        # Set when the microphone cannot be opened: main() then exits with an error.
        self.fatal = False

        # A voice node that cannot listen must not look alive: fail the process.
        if not PYAUDIO_OK:
            raise RuntimeError("pyaudio not found: pip install pyaudio")
        if not WHISPER_OK:
            raise RuntimeError("openai-whisper not found: pip install openai-whisper")

        # Detect supported sample rate
        self._sample_rate = self._detect_sample_rate()
        if self._sample_rate is None:
            raise RuntimeError(
                "No supported sample rate found. "
                "Run audio_diagnostic.py and set the 'sample_rate' parameter."
            )

        self.get_logger().info(
            f"Loading Whisper model '{model_name}'..."
        )
        self._model = whisper.load_model(model_name)
        self.get_logger().info("Whisper model loaded.")

        self._action_client = ActionClient(
            self, LlmApp, '/skill/llm_app',
            callback_group=self._cb_group,
        )
        self.get_logger().info("Waiting for action server /skill/llm_app...")
        self._action_client.wait_for_server()
        self.get_logger().info("Action server ready.")

        self._running      = True
        self._listen_thread = threading.Thread(
            target=self._listen_loop, daemon=True
        )
        self._listen_thread.start()

        self.get_logger().info(
            f"Voice node ready — microphone at {self._sample_rate} Hz "
            f"(resampled to {WHISPER_SR} Hz for Whisper). Speak!"
        )

    # ------------------------------------------------------------------
    # Automatic sample rate detection
    # ------------------------------------------------------------------

    def _detect_sample_rate(self) -> int:
        pa = pyaudio.PyAudio()

        # If the user passed an explicit value, use it directly
        if self._sr_param > 0:
            pa.terminate()
            self.get_logger().info(
                f"Sample rate from parameter: {self._sr_param} Hz"
            )
            return self._sr_param

        dev_idx = None if self._dev_idx < 0 else self._dev_idx

        # Fetch the device's default rate
        try:
            if dev_idx is None:
                info = pa.get_default_input_device_info()
            else:
                info = pa.get_device_info_by_index(dev_idx)
            default_sr = int(info['defaultSampleRate'])
            dev_idx    = int(info['index'])
            self.get_logger().info(
                f"Device: [{dev_idx}] {info['name']} "
                f"— default rate: {default_sr} Hz"
            )
        except Exception as e:
            self.get_logger().error(f"Error reading device info: {e}")
            pa.terminate()
            return None

        # Try the default rate first, then the common ones
        candidates = [default_sr, 48000, 44100, 32000, 22050, 16000, 8000]
        chosen     = None
        for rate in candidates:
            try:
                ok = pa.is_format_supported(
                    rate,
                    input_device=dev_idx,
                    input_channels=1,
                    input_format=pyaudio.paInt16,
                )
                if ok:
                    chosen = rate
                    break
            except Exception:
                continue

        pa.terminate()

        if chosen:
            self.get_logger().info(f"Sample rate chosen: {chosen} Hz")
        else:
            self.get_logger().error("No supported sample rate found.")
        return chosen

    # ------------------------------------------------------------------
    # Listening loop
    # ------------------------------------------------------------------

    def _listen_loop(self):
        pa     = pyaudio.PyAudio()
        kwargs = dict(
            format=pyaudio.paInt16,
            channels=1,
            rate=self._sample_rate,
            input=True,
            frames_per_buffer=CHUNK,
        )
        if self._dev_idx >= 0:
            kwargs['input_device_index'] = self._dev_idx

        try:
            stream = pa.open(**kwargs)
        except Exception as e:
            self.get_logger().error(
                f"Unable to open audio stream: {e}\n"
                "Run audio_diagnostic.py to find the correct parameters."
            )
            pa.terminate()
            self.fatal = True
            rclpy.shutdown()  # wakes main(), which exits with an error
            return

        if self._calibrate_s > 0:
            self._calibrate(stream)

        self.get_logger().info(
            f"Microphone open. RMS threshold={self._rms_th}"
        )

        while self._running:
            frames        = []
            recording     = False
            silence_start = None

            while self._running:
                try:
                    data = stream.read(CHUNK, exception_on_overflow=False)
                except Exception as e:
                    self.get_logger().warn(f"Microphone read error: {e}")
                    time.sleep(0.1)
                    continue

                rms = self._rms(data)

                if rms > self._rms_th:
                    if not recording:
                        self.get_logger().info("🎙️  Listening...")
                        recording = True
                    frames.append(data)
                    silence_start = None

                elif recording:
                    frames.append(data)
                    if silence_start is None:
                        silence_start = time.time()
                    elif time.time() - silence_start >= self._sil_s:
                        break   # end of phrase

            if not frames:
                continue

            duration = len(frames) * CHUNK / self._sample_rate
            if duration < self._min_s:
                self.get_logger().debug(
                    f"Speech too short ({duration:.2f}s), ignored."
                )
                continue

            text = self._transcribe(frames)
            if text and self._is_valid_command(text):
                self.get_logger().info(f"Transcribed: '{text}'")
                self._send_to_llm(text)

        stream.stop_stream()
        stream.close()
        pa.terminate()

    def _calibrate(self, stream):
        self.get_logger().info(
            f"Measuring background noise for {self._calibrate_s:.1f} s: stay silent...")
        levels = []
        end = time.time() + self._calibrate_s
        while time.time() < end and self._running:
            try:
                levels.append(self._rms(stream.read(CHUNK, exception_on_overflow=False)))
            except Exception as e:
                self.get_logger().warn(f"Microphone read error: {e}")
                time.sleep(0.1)
        noise = sum(levels) / len(levels) if levels else 0.0
        self._rms_th = threshold_from_noise(levels, self._noise_factor, self._rms_floor)
        self.get_logger().info(
            f"Background noise RMS {noise:.0f}: speech threshold set to {self._rms_th:.0f}.")

    # ------------------------------------------------------------------
    # RMS
    # ------------------------------------------------------------------

    def _rms(self, data: bytes) -> float:
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0

    # ------------------------------------------------------------------
    # Transcription with resampling
    # ------------------------------------------------------------------

    def _transcribe(self, frames: list) -> str:
        raw   = b"".join(frames)
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

        # Resample to 16 kHz if needed — NumPy linear interpolation
        # (avoids scipy, which has issues with NumPy 2.x)
        if self._sample_rate != WHISPER_SR:
            orig_len   = len(audio)
            target_len = int(orig_len * WHISPER_SR / self._sample_rate)
            audio      = np.interp(
                np.linspace(0, orig_len - 1, target_len),
                np.arange(orig_len),
                audio,
            ).astype(np.float32)

        self.get_logger().info("Transcribing...")
        try:
            result = self._model.transcribe(
                audio,
                language=self._lang,
                fp16=False,
            )
            return result.get("text", "").strip()
        except Exception as e:
            self.get_logger().error(f"Whisper error: {e}")
            return ""

    # ------------------------------------------------------------------
    # Send to llm_app
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Transcription quality filter
    # ------------------------------------------------------------------

    # Words Whisper often generates for noise/silence — should be discarded
    _NOISE_PHRASES = {
        "you", "you.", "thank you", "thank you.", "thanks", "bye", "bye.",
        "oh", "oh.", "hmm", "hmm.", "uh", "uh.", "ah", "ah.",
        ".", "..", "...", " ", "",
    }

    def _is_valid_command(self, text: str) -> bool:
        """Discards transcriptions that are too short or noise-generated."""
        clean = text.strip().lower()

        # Discard known Whisper hallucination phrases
        if clean in self._NOISE_PHRASES:
            self.get_logger().info(
                f"Transcription discarded (noise/hallucination): '{text}'"
            )
            return False

        if is_confirmation(clean):
            return True  # one word, but it answers the skill's "reply conferma"

        # Discard if fewer than 2 real words (len > 1 char)
        words = [w for w in clean.split() if len(w) > 1]
        if len(words) < 2:
            self.get_logger().info(
                f"Transcription discarded (too short): '{text}'"
            )
            return False

        return True

    def _send_to_llm(self, text: str):
        goal            = LlmApp.Goal()
        goal.skill_data = text
        goal.meta = Meta(caller=VOICE_CALLER, priority=Meta.NORMAL_PRIORITY)

        self.get_logger().info(f"Sending to llm_app: '{text}'")

        future = self._action_client.send_goal_async(goal)
        start  = time.time()
        while not future.done():
            time.sleep(0.01)
            if time.time() - start > 10.0:
                self.get_logger().warn("Timeout sending goal.")
                return

        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().warn("Goal rejected by llm_app.")
            return

        result_future = goal_handle.get_result_async()
        start = time.time()
        while not result_future.done():
            time.sleep(0.01)
            if time.time() - start > RESULT_TIMEOUT_S:
                self.get_logger().warn("Timeout waiting for llm_app result.")
                return

        result = result_future.result()
        self.get_logger().info(f"🤖 Robot Response: {result.result.value}")

    def destroy_node(self):
        self._running = False
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    try:
        node = VoiceCommandNode()
    except RuntimeError as e:
        print(f"voice_command_node: {e}", file=sys.stderr)
        rclpy.shutdown()
        sys.exit(1)
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.remove_node(node)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    if node.fatal:
        sys.exit(1)


if __name__ == '__main__':
    main()