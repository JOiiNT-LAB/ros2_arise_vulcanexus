#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from ur_msgs.srv import SavePose
import requests
import json

OLLAMA_MODEL = "mistral"
OLLAMA_URL = "http://localhost:11434/api/generate"

PROMPT = """
You are an AI that converts natural language into ROS2 SavePose service calls.

You MUST output a STRICT JSON with the following fields:

{{
  "intent": "save_pose",
  "save_mode": 0 | 1 | 2,
  "task_name": "<string>",
  "reference_frame": "<string or empty>"
}}

Rules:
- Mode 0 → absolute pose (world / robot base)
- Mode 1 → relative to camera
- Mode 2 → relative to ArUco markers (format: "aruco_marker_<id>")
- If the user mentions an ArUco ID (e.g. 257), output reference_frame = "aruco_marker_<id>".
- Do NOT output any text besides valid JSON.

NOW CONVERT THIS:
User: "{command}"
ONLY JSON.
"""

class NLTextToSavePose(Node):
    def __init__(self):
        super().__init__('nl_text_to_savepose')
        self.client = self.create_client(SavePose, 'save_pose')
        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo il servizio SavePose...")
        self.get_logger().info("🎤 NLTextToSavePose pronto!")

    def ask_ollama(self, text):
        prompt = PROMPT.format(command=text)
        try:
            response = requests.post(
                OLLAMA_URL,
                json={"model": OLLAMA_MODEL, "prompt": prompt},
                stream=True,
                timeout=60
            )
        except Exception as e:
            self.get_logger().error(f"Errore richiesta LLM: {e}")
            return None

        collected = ""
        for line in response.iter_lines():
            if line:
                data = json.loads(line.decode("utf-8"))
                collected += data.get("response", "")

        # Estrai JSON
        start = collected.find("{")
        end = collected.rfind("}") + 1
        if start == -1 or end == -1:
            return None
        try:
            return json.loads(collected[start:end])
        except Exception as e:
            self.get_logger().error(f"Errore parsing JSON: {e}")
            return None

    def call_savepose_service(self, json_data):
        req = SavePose.Request()
        req.task_name = json_data['task_name']
        req.save_mode = json_data['save_mode']
        req.reference_frame = json_data['reference_frame']

        future = self.client.call_async(req)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        if result.success:
            self.get_logger().info(f"✅ Posa salvata: {result.message}")
        else:
            self.get_logger().error(f"❌ Errore: {result.message}")

    def main_loop(self):
        print("\n🚀 Scrivi un comando in linguaggio naturale (es. 'Salva la posa home'):")
        print("Scrivi 'exit' per uscire.\n")
        while rclpy.ok():
            text = input("🗣️ Comando: ").strip()
            if text.lower() in ["exit", "quit"]:
                break
            json_data = self.ask_ollama(text)
            if json_data:
                print("🧠 Interpretazione NLP:")
                print(json.dumps(json_data, indent=2))
                self.call_savepose_service(json_data)
            else:
                print("⚠️ Nessun JSON valido ottenuto dal modello.")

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
