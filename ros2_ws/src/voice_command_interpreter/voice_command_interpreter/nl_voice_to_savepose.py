#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from ur_msgs.srv import SavePose
from std_srvs.srv import Trigger 
import requests
import json
import sounddevice as sd
import numpy as np
import whisper
import librosa 
import sys
import time
import requests.exceptions

# --- LLM Configuration (Ollama) ---
OLLAMA_MODEL = "mistral"
OLLAMA_URL = "http://localhost:11434/api/generate"

PROMPT = """
You are an AI that converts natural language into ROS2 service calls.

You MUST output a STRICT JSON with the following fields:

{{
  "intent": "save_pose" | "execute_tasks" | "clear_poses" | "unrecognized",
  "task_name": "<string, required only for save_pose>",
  "save_mode": 0 | 1 | 2,
  "reference_frame": "<string or empty>"
}}

Rules:
- If the user asks to "save", "memorize", "record", "store", or "define" a position, use "intent": "save_pose".
    - Mode 0 (absolute): Recognized by words like "absolute", "world frame", "base link", "robot frame".
    - Mode 1 (camera): Recognized by words like "relative to camera", "camera link", "camera frame".
    - Mode 2 (ArUco): Recognized by words like "relative to marker", "Aruco", "ID", or any numerical ID (e.g., 100). Format: "aruco_marker_<id>".
- If the user asks to "execute", "run", "start", "perform", "go through", or "begin" the saved sequence, use "intent": "execute_tasks".
- If the user asks to "clear", "delete", "remove", "forget", or "reset" all saved poses, use "intent": "clear_poses".
- If the user's command is NOT clearly related to saving, executing, or clearing poses (e.g., noise, small talk, or incomprehensible), you MUST use "intent": "unrecognized".
- Do NOT output any text besides valid JSON.

NOW CONVERT THIS:
User: "{command}"
ONLY JSON.
"""
# ------------------------------------

class NLTextToSavePose(Node):
    # Sampling frequencies and Device ID
    FS_RECORD = 44100
    FS_WHISPER = 16000
    INPUT_DEVICE_ID = 4
    
    # Anti-noise filter parameters
    MIN_TEXT_LENGTH = 4 
    MAX_REPETITION_THRESHOLD = 0.5 
    SILENCE_THRESHOLD = 0.01     

    def __init__(self):
        super().__init__('nl_text_to_savepose')
        
        # 1. Ollama Connection Check
        self.check_ollama_connection()

        # 2. ROS2 Clients Initialization
        self.get_logger().info("Initializing ROS2 Clients...")
        self.save_pose_client = self.create_client(SavePose, 'save_pose')
        self.execute_client = self.create_client(Trigger, 'execute_saved_tasks')
        self.clear_client = self.create_client(Trigger, 'clear_saved_poses')
        
        # Robust service waiting
        self.wait_for_service(self.save_pose_client, 'save_pose')
        self.wait_for_service(self.execute_client, 'execute_saved_tasks')
        self.wait_for_service(self.clear_client, 'clear_saved_poses')
        
        # 3. Whisper Model Loading
        self.get_logger().info("Loading Whisper model (small)...")
        try:
            self.whisper_model = whisper.load_model("small") 
            self.get_logger().info("Whisper model loaded!")
        except Exception as e:
            self.get_logger().error(f"❌ Error loading Whisper: {e}")
            sys.exit(1)

        self.get_logger().info("🎤 NLTextToSavePose ready for listening!")

    def wait_for_service(self, client, service_name):
        """Helper method to wait for a ROS2 service."""
        while not client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info(f"Waiting for {service_name} service...")
        self.get_logger().info(f"{service_name} service found.")

    def check_ollama_connection(self):
        """Verifies connectivity with the Ollama server."""
        try:
            requests.get(OLLAMA_URL.replace("/api/generate", "/api/tags"), timeout=5)
            self.get_logger().info("✅ Ollama connection successful.")
        except requests.exceptions.ConnectionError:
            self.get_logger().error("❌ CRITICAL ERROR: Could not connect to Ollama server.")
            sys.exit(1)
        except Exception as e:
            self.get_logger().error(f"❌ Error during Ollama check: {e}")
            sys.exit(1)


    def ask_ollama(self, text):
        """Sends transcribed text to Ollama for JSON conversion."""
        prompt = PROMPT.format(command=text)
        self.get_logger().info("Sending to Ollama...")
        
        try:
            response = requests.post(
                OLLAMA_URL,
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": True},
                timeout=60
            )
        except requests.exceptions.RequestException as e:
            self.get_logger().error(f"❌ LLM request error (Timeout/Connection): {e}")
            return {"intent": "unrecognized"}

        collected = ""
        # Decode the output stream
        for line in response.iter_lines():
            if line:
                try:
                    data = json.loads(line.decode("utf-8"))
                    collected += data.get("response", "")
                except json.JSONDecodeError:
                    continue 

        # Extract JSON from the model's output
        start = collected.find("{")
        end = collected.rfind("}") + 1
        
        if start == -1 or end == -1:
            self.get_logger().error(f"❌ No valid JSON found in output: {collected}")
            return {"intent": "unrecognized"}
            
        try:
            return json.loads(collected[start:end])
        except json.JSONDecodeError as e:
            self.get_logger().error(f"❌ JSON parsing error: {e}")
            self.get_logger().error(f"String causing the error: {collected[start:end]}")
            return {"intent": "unrecognized"}

    def get_voice_command(self):
        """Records audio, downsamples, and transcribes it using Whisper."""
        
        DURATION = 5

        print("\n🎙️ Recording in progress... Speak now (max 5s).")
        try:
            # Record at the common frequency (FS_RECORD)
            recording = sd.rec(
                int(DURATION * self.FS_RECORD), 
                samplerate=self.FS_RECORD, 
                channels=1, 
                dtype=np.float32,
                device=self.INPUT_DEVICE_ID 
            )
            sd.wait()
            
            audio_array = recording.flatten()
            
            # --- SILENCE DETECTION (Basic VAD) ---
            max_amplitude = np.max(np.abs(audio_array))
            if max_amplitude < self.SILENCE_THRESHOLD:
                self.get_logger().warn(f"Transcription filtered: Silence detected (amplitude: {max_amplitude:.4f}).")
                return ""
            
            print("🛑 Recording finished. Downsampling and Transcription in progress...")

            # Downsampling with librosa
            audio_resampled = librosa.resample(
                audio_array, 
                orig_sr=self.FS_RECORD, 
                target_sr=self.FS_WHISPER
            )
            
            # Transcription with Whisper
            result = self.whisper_model.transcribe(audio_resampled)
            transcribed_text = result["text"].strip()
            
            self.get_logger().info(f"🗣️ Transcribed: '{transcribed_text}'")

            # --- ANTI-NOISE FILTER ---
            if len(transcribed_text) < self.MIN_TEXT_LENGTH:
                self.get_logger().warn(f"Transcription filtered: too short ({len(transcribed_text)} chars).")
                return ""
            
            # Repetition check (typical of noise)
            split_text = transcribed_text.split()
            if len(split_text) > 4:
                first_words = " ".join(split_text[:4])
                repetition_count = transcribed_text.count(first_words)
                
                if repetition_count * len(first_words) > self.MAX_REPETITION_THRESHOLD * len(transcribed_text) and repetition_count > 1:
                    self.get_logger().warn("Transcription filtered: excessive noise or repetitions detected.")
                    return ""
            # --------------------------
            
            return transcribed_text
            
        except Exception as e:
            self.get_logger().error(f"❌ Error during voice acquisition/transcription: {e}")
            return ""

    def call_savepose_service(self, json_data):
        """Calls the ROS2 SavePose service."""
        req = SavePose.Request()
        req.task_name = json_data.get('task_name', 'default_pose')
        req.save_mode = json_data.get('save_mode', 0)
        req.reference_frame = json_data.get('reference_frame', '')

        future = self.save_pose_client.call_async(req)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        if result.success:
            self.get_logger().info(f"✅ Pose saved: {result.message}")
        else:
            self.get_logger().error(f"❌ Error saving pose: {result.message}")

    def call_execute_service(self):
        """Calls the ROS2 service for executing saved tasks."""
        self.get_logger().info("Requesting task execution...")
        req = Trigger.Request()
        future = self.execute_client.call_async(req)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        if result.success:
            self.get_logger().info(f"✅ Task execution started: {result.message}")
        else:
            self.get_logger().error(f"❌ Error starting task execution: {result.message}")

    def call_clear_service(self):
        """Calls the ROS2 service for clearing saved poses."""
        self.get_logger().info("Requesting clearance of saved poses...")
        req = Trigger.Request()
        future = self.clear_client.call_async(req)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        if result.success:
            self.get_logger().info(f"✅ Saved poses cleared: {result.message}")
        else:
            self.get_logger().error(f"❌ Error clearing poses: {result.message}")

    def main_loop(self):
        print("\n--- NL Text To Service Call V2 (Robust, English Commands) ---")
        print(f"📡 Microphone selected: Device ID {self.INPUT_DEVICE_ID} (G635)")
        print("🚀 Speak a command (e.g., 'Save home pose', 'Execute the tasks', 'Clear the poses'):")
        print("Type 'exit' to quit.\n")
        
        while rclpy.ok():
            text = self.get_voice_command()

            if text.lower() in ["exit", "quit"]:
                break
            
            if not text:
                print("⚠️ No useful voice command detected. Please try again.")
                continue

            json_data = self.ask_ollama(text)
            
            if json_data:
                intent = json_data.get('intent')
                print("🧠 NLP Interpretation:")
                print(json.dumps(json_data, indent=2))
                
                if intent == 'save_pose':
                    self.call_savepose_service(json_data)
                elif intent == 'execute_tasks':
                    self.call_execute_service()
                elif intent == 'clear_poses':
                    self.call_clear_service()
                elif intent == 'unrecognized':
                    print("🚫 Unrecognized command or noise. No action taken.")
                else:
                    self.get_logger().warn(f"Unhandled intent: {intent}")
            else:
                print("⚠️ Critical Ollama error. No valid JSON obtained.")

def main(args=None):
    rclpy.init(args=args)
    node = NLTextToSavePose()
    try:
        node.main_loop()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == "__main__":
    main()