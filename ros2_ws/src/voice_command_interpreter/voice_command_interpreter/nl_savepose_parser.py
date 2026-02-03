#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from ur_msgs.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger
import requests
import json

OLLAMA_MODEL = "mistral"
OLLAMA_URL = "http://localhost:11434/api/generate"

PROMPT = """
You are an AI that converts natural language into ROS2 service calls.

You MUST output a STRICT JSON with the following fields:

{{
  "intent": "save_pose" | "gripper" | "clear_poses" | "execute_tasks",
  "save_mode": 0 | 1 | 2,
  "task_name": "<string>",
  "reference_frame": "<string or empty>",
  "command": "open" | "close"
}}

Rules:
- Mode 0 → absolute pose (world / robot base)
- Mode 1 → relative to camera
- Mode 2 → relative to ArUco markers (format: "aruco_marker_<id>")
- If the user wants to open/close the gripper, set intent = "gripper" and command = "open"/"close"
- For clearing poses, set intent = "clear_poses"
- For executing tasks, set intent = "execute_tasks"
- Do NOT output any text besides valid JSON.

NOW CONVERT THIS:
User: "{command}"
ONLY JSON.
"""

class NLTextToROS(Node):
    def __init__(self):
        super().__init__('nl_text_to_ros')

        # --- Client servizi ---
        self.save_pose_client = self.create_client(SavePose, '/save_pose')
        while not self.save_pose_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /save_pose...")

        self.gripper_client = self.create_client(GripperCommand, '/gripper_control')
        while not self.gripper_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /gripper_control...")

        self.clear_poses_client = self.create_client(Trigger, '/clear_saved_poses')
        while not self.clear_poses_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /clear_saved_poses...")

        self.execute_tasks_client = self.create_client(Trigger, '/execute_saved_tasks')
        while not self.execute_tasks_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /execute_saved_tasks...")

        self.get_logger().info("🎤 NLTextToROS pronto!")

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

    def call_service(self, json_data):
        intent = json_data.get("intent")
        if intent == "save_pose":
            req = SavePose.Request()
            req.save_mode = json_data.get("save_mode", 0)
            req.task_name = json_data.get("task_name", "default_pose")
            req.reference_frame = json_data.get("reference_frame", "")
            future = self.save_pose_client.call_async(req)
            rclpy.spin_until_future_complete(self, future)
            res = future.result()
            if res.success:
                self.get_logger().info(f"✅ Posa salvata: {res.message}")
            else:
                self.get_logger().error(f"❌ Errore save_pose: {res.message}")

        elif intent == "gripper":
            req = GripperCommand.Request()
            req.command = json_data.get("command", "open")
            future = self.gripper_client.call_async(req)
            rclpy.spin_until_future_complete(self, future)
            res = future.result()
            if res.success:
                self.get_logger().info(f"✅ Gripper {req.command} inviato: {res.message}")
            else:
                self.get_logger().error(f"❌ Errore gripper: {res.message}")

        elif intent == "clear_poses":
            future = self.clear_poses_client.call_async(Trigger.Request())
            rclpy.spin_until_future_complete(self, future)
            res = future.result()
            if res.success:
                self.get_logger().info(f"✅ Pose pulite: {res.message}")
            else:
                self.get_logger().error(f"❌ Errore clear_poses: {res.message}")

        elif intent == "execute_tasks":
            future = self.execute_tasks_client.call_async(Trigger.Request())
            rclpy.spin_until_future_complete(self, future)
            res = future.result()
            if res.success:
                self.get_logger().info(f"✅ Tasks eseguiti: {res.message}")
            else:
                self.get_logger().error(f"❌ Errore execute_tasks: {res.message}")

        else:
            self.get_logger().warn(f"⚠️ Intent non riconosciuto: {intent}")

    def main_loop(self):
        print("\n🚀 Scrivi un comando in linguaggio naturale (es. 'Salva la posa home', 'Apri la mano'):")
        print("Scrivi 'exit' per uscire.\n")
        while rclpy.ok():
            text = input("🗣️ Comando: ").strip()
            if text.lower() in ["exit", "quit"]:
                break
            json_data = self.ask_ollama(text)
            if json_data:
                print("🧠 Interpretazione NLP:")
                print(json.dumps(json_data, indent=2))
                self.call_service(json_data)
            else:
                print("⚠️ Nessun JSON valido ottenuto dal modello.")

def main(args=None):
    rclpy.init(args=args)
    node = NLTextToROS()
    try:
        node.main_loop()
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == "__main__":
    main()
