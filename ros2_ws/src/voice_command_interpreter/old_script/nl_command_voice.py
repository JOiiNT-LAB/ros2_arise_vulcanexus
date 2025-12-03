#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
import os
import json
import queue
import requests
import numpy as np
import sounddevice as sd
import librosa
import whisper

# ==============================
# CONFIGURAZIONE GLOBALE
# ==============================
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "mistral"
RECORD_SECONDS = 10     # Durata registrazione in secondi
TARGET_SR = 16000       # Sample rate richiesto da Whisper (Hz)


DEVICE_INDEX = 4
CHANNELS = 2  # di solito stereo per Bluetooth

class NLCommandVoice(Node):
    def __init__(self):
        super().__init__("nl_command_voice")

        # ==============================
        # INFORMAZIONI MICROFONO
        # ==============================
        try:
            device_info = sd.query_devices(DEVICE_INDEX)
            self.SAMPLE_RATE = int(device_info['default_samplerate'])
            self.get_logger().info(f"🎤 Dispositivo selezionato: {device_info['name']}")
            self.get_logger().info(f"Usando sample rate {self.SAMPLE_RATE} Hz")
        except Exception as e:
            self.get_logger().error(f"Errore accesso microfono: {e}")
            raise

        self.CHANNELS = CHANNELS
        self.DEVICE = DEVICE_INDEX

        # Percorso file di output JSON
        package_dir = os.path.dirname(os.path.abspath(__file__))
        self.output_file = os.path.join(package_dir, "last_command.json")
        self.get_logger().info(f"📁 File output: {self.output_file}")

        # ==============================
        # MODELLI
        # ==============================
        self.get_logger().info("💾 Caricamento modello Whisper...")
        self.model = whisper.load_model("small")

        # ==============================
        # LOOP PRINCIPALE
        # ==============================
        self.run_loop()

    # =====================================================
    # LOOP PRINCIPALE DI INTERAZIONE
    # =====================================================
    def run_loop(self):
        while rclpy.ok():
            try:
                input("🎙️ Premi Invio per registrare un comando vocale (10s)...")
                audio_data = self.record_audio(RECORD_SECONDS)
                command_text = self.transcribe_audio(audio_data)

                if not command_text:
                    self.get_logger().warn("⚠️ Nessun testo trascritto.")
                    continue

                self.get_logger().info(f"📝 Trascrizione: {command_text}")
                json_result = self.query_ollama(command_text)

                if json_result:
                    self.save_json(json_result)
                    self.get_logger().info(f"✅ JSON salvato in: {self.output_file}")
                else:
                    self.get_logger().warn("⚠️ Nessun JSON valido restituito da Ollama.")
            except KeyboardInterrupt:
                self.get_logger().info("🛑 Interrotto manualmente.")
                break
            except Exception as e:
                self.get_logger().error(f"Errore nel ciclo principale: {e}")

    # =====================================================
    # REGISTRAZIONE AUDIO
    # =====================================================
    def record_audio(self, duration_sec: int) -> np.ndarray:
        self.get_logger().info("🎧 Registrazione in corso...")

        try:
            # Registrazione in stereo, formato compatibile con ALSA
            audio = sd.rec(
                int(duration_sec * self.SAMPLE_RATE),
                samplerate=self.SAMPLE_RATE,
                channels=2,       # stereo
                dtype='int16',    # formato compatibile
                device=self.DEVICE
            )
            sd.wait()

            # Stereo -> Mono per Whisper
            audio = audio.mean(axis=1)

            # Conversione in float32
            audio = audio.astype(np.float32)
            audio = audio / np.max(np.abs(audio))

            # Resample a 16 kHz
            if self.SAMPLE_RATE != 16000:
                audio_16k = librosa.resample(audio, orig_sr=self.SAMPLE_RATE, target_sr=16000)
            else:
                audio_16k = audio

            return audio_16k

        except Exception as e:
            self.get_logger().error(f"Errore durante la registrazione: {e}")
            return np.zeros(int(16000 * duration_sec))

    # =====================================================
    # TRASCRIZIONE AUDIO CON WHISPER
    # =====================================================
    def transcribe_audio(self, audio: np.ndarray) -> str:
        try:
            result = self.model.transcribe(audio, fp16=False)
            return result.get("text", "").strip()
        except Exception as e:
            self.get_logger().error(f"Errore trascrizione Whisper: {e}")
            return ""

    # =====================================================
    # RICHIESTA A OLLAMA (MISTRAL)
    # =====================================================
    def query_ollama(self, user_text: str):
        prompt = f"""
        Sei un traduttore di comandi vocali per un robot.
        Ricevi un comando in linguaggio naturale e restituisci un JSON con la seguente struttura:

        [
        {{
            "action": "move" | "open_gripper" | "close_gripper" | "stop",
            "parameters": {{
            "direction": "forward" | "backward" | "left" | "right" | "up" | "down" | null,
            "distance_cm": <numero se presente, altrimenti null>
            }}
        }},
        ...
        ]

        Il comando può contenere più azioni concatenate da parole come "poi", "e", "dopo".
        Rispondi solo con JSON valido.

        Comando: "{user_text}"
        """

        try:
            response = requests.post(
                OLLAMA_URL,
                json={"model": OLLAMA_MODEL, "prompt": prompt},
                stream=True,
                timeout=60
            )

            collected = ""
            for line in response.iter_lines():
                if line:
                    data = json.loads(line.decode("utf-8"))
                    collected += data.get("response", "")

            response.close()

            # Estrai solo la parte JSON
            start = collected.find("[")
            end = collected.rfind("]") + 1
            if start != -1 and end != -1:
                parsed = json.loads(collected[start:end])
                return parsed

            self.get_logger().warn("❌ Nessun JSON valido trovato.")
            return None

        except Exception as e:
            self.get_logger().error(f"Errore nella chiamata a Ollama: {e}")
            return None

    # =====================================================
    # SALVATAGGIO RISULTATO
    # =====================================================
    def save_json(self, data: dict):
        try:
            with open(self.output_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            self.get_logger().error(f"Errore nel salvataggio JSON: {e}")


# ===========================================================
# ENTRY POINT
# ===========================================================
def main(args=None):
    rclpy.init(args=args)
    node = NLCommandVoice()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
