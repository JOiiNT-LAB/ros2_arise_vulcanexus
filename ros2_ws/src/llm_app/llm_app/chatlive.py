#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from llm_app_skill_msgs.action import LlmApp
import sys

class LlmChatClient(Node):
    def __init__(self):
        super().__init__('llm_chat_client')
        self._action_client = ActionClient(self, LlmApp, '/skill/llm_app')

    def send_prompt(self, text):
        if not self._action_client.wait_for_server(timeout_sec=2.0):
            self.get_logger().error('Server non disponibile! Assicurati che start_skill sia attivo.')
            return

        goal_msg = LlmApp.Goal()
        goal_msg.skill_data = text
        
        self.get_logger().info(f'Inviando comando: "{text}"...')
        self._send_goal_future = self._action_client.send_goal_async(goal_msg)
        self._send_goal_future.add_done_callback(self.goal_response_callback)

    def goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            print("❌ Comando rifiutato dal robot.")
            return

        self._get_result_future = goal_handle.get_result_async()
        self._get_result_future.add_done_callback(self.get_result_callback)

    def get_result_callback(self, future):
        result = future.result().result
        print(f"\n🤖 Risposta Robot: {result.value}\n")
        print("Prompt >>> ", end='', flush=True)

def main():
    rclpy.init()
    chat_node = LlmChatClient()
    
    print("-" * 30)
    print("ROS2 LLM INTERACTIVE CHAT")
    print("Scrivi un comando (es: 'save pose' o 'execute task')")
    print("Digita 'exit' per uscire")
    print("-" * 30)

    import threading
    # Spin in un thread separato per non bloccare l'input()
    thread = threading.Thread(target=rclpy.spin, args=(chat_node,), daemon=True)
    thread.start()

    try:
        while rclpy.ok():
            user_input = input("Prompt >>> ")
            if user_input.lower() in ['exit', 'quit']:
                break
            if user_input.strip():
                chat_node.send_prompt(user_input)
    except KeyboardInterrupt:
        pass
    
    chat_node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()