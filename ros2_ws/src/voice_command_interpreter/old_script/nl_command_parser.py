#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
import requests
import json
import os

OLLAMA_MODEL = "mistral"
OLLAMA_URL = "http://localhost:11434/api/generate"

# # Percorso file JSON di output
# OUTPUT_DIR = "/home/rosuser/commands"
# OUTPUT_FILE = os.path.join(OUTPUT_DIR, "last_command.json")

# Percorso assoluto della cartella dove si trova questo script
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "last_command.json")

PROMPT_TEMPLATE = """
You are a natural language command interpreter for a robot.
Understand the user's command and translate it into a JSON with clear fields.

Respond ONLY with valid JSON. Do not include explanations or extra text.

Example 1:
User: Move the robot 10 cm to the left
Output:
{"intent": "move_robot", "direction": "left", "distance_m": 0.10}

Example 2:
User: Rotate the end-effector by 30 degrees clockwise
Output:
{"intent": "rotate_end_effector", "angle_deg": 30, "direction": "clockwise"}

Example 3:
User: Go to the home position
Output:
{"intent": "go_home"}

Now interpret this command:
User: {command}
"""
class NLCommandParser(Node):
    def __init__(self):
        super().__init__("nl_command_parser")

        # Percorso pacchetto ROS2
        self.package_dir = os.path.dirname(os.path.abspath(__file__))
        self.output_file = os.path.join(self.package_dir, "last_command.json")

        self.get_logger().info("🧩 Node 'nl_command_parser' attivo (usa Ollama Mistral)")
        self.get_logger().info(f"📁 File output: {self.output_file}")

        self.run_loop()

    def run_loop(self):
        while rclpy.ok():
            try:
                user_input = input("\n🎙️  Inserisci un comando in linguaggio naturale (oppure 'exit' per uscire):\n> ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ["exit", "quit", "q"]:
                    print("👋 Uscita dal parser.")
                    break

                json_result = self.query_ollama(user_input)
                if json_result:
                    self.save_json(json_result)
                    print(f"✅ JSON salvato in: {self.output_file}\n")
                else:
                    print("⚠️ Nessun risultato ricevuto da Ollama.")

            except KeyboardInterrupt:
                break

    def query_ollama(self, user_text: str):
        """Invia il comando a Ollama Mistral e riceve il JSON tradotto"""
        prompt = f"""
Sei un traduttore di comandi robotici.
Ricevi un comando in linguaggio naturale e restituisci un JSON formattato così:

{{
  "action": "move" | "open_gripper" | "close_gripper" | "stop",
  "parameters": {{
      "direction": "forward" | "backward" | "left" | "right" | "up" | "down",
      "distance_cm": <numero opzionale>
  }}
}}

Comando: "{user_text}"
Risposta solo in JSON valido, senza testo aggiuntivo.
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

            # Pulizia: cerca JSON nella risposta
            start = collected.find("{")
            end = collected.rfind("}") + 1
            if start != -1 and end != -1:
                json_str = collected[start:end]
                return json.loads(json_str)
            else:
                self.get_logger().warning("❌ Nessun JSON valido trovato nella risposta.")
                return None

        except Exception as e:
            self.get_logger().error(f"Errore Ollama: {e}")
            return None

    def save_json(self, data):
        """Salva il JSON nel file locale"""
        try:
            with open(self.output_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            self.get_logger().error(f"Errore salvataggio JSON: {e}")


def main(args=None):
    rclpy.init(args=args)
    node = NLCommandParser()
    rclpy.shutdown()

if __name__ == "__main__":
    main()