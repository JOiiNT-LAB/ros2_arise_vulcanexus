#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from llm_app_skill_msgs.action import LlmApp
from std_skills.msg import Meta
from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger
import threading
import sys
import time
import requests

from llm_app.ollama_client import OLLAMA_MODEL  # the model the skill asks

OLLAMA_BASE_URL = "http://localhost:11434"


# Terminal colors for professional look
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

class LlmChatClient(Node):
    def __init__(self):
        super().__init__('llm_chat_client')
        self._action_client = ActionClient(self, LlmApp, '/skill/llm_app')
        # Only for the startup health-check: verify that the services
        # skill_impl.py actually calls are registered, BEFORE the user
        # discovers the problem by sending a command and seeing no response.
        self._save_pose_client = self.create_client(SavePose, '/save_pose')
        self._gripper_client = self.create_client(GripperCommand, '/gripper/command')
        self._execute_client = self.create_client(Trigger, '/execute_saved_tasks')

    def check_ros_services(self, timeout_sec: float = 2.0):
        """Returns [(name, ok), ...] for the action server and the services used by skill_impl.py."""
        checks = [
            ('/skill/llm_app (action server)', lambda: self._action_client.wait_for_server(timeout_sec=timeout_sec)),
            ('/save_pose', lambda: self._save_pose_client.wait_for_service(timeout_sec=timeout_sec)),
            ('/gripper/command', lambda: self._gripper_client.wait_for_service(timeout_sec=timeout_sec)),
            ('/execute_saved_tasks', lambda: self._execute_client.wait_for_service(timeout_sec=timeout_sec)),
        ]
        return [(name, check()) for name, check in checks]

    @staticmethod
    def _on_feedback(feedback_msg):
        """Prints live the progress messages published by skill_impl.py
        (describe_intent()/_publish_feedback()) while the action is running -
        e.g. "Executing saved task sequence..." before the final result
        arrives, which for execute_tasks can take up to 10 minutes."""
        text = feedback_msg.feedback.feedback.data_str
        if text:
            print(f"{Colors.YELLOW}   → {text}{Colors.ENDC}")

    def send_prompt(self, text):
        if not self._action_client.server_is_ready():
            print(f"{Colors.FAIL}❌ Error: LLM skill server is not available.{Colors.ENDC}")
            return

        goal_msg = LlmApp.Goal()
        goal_msg.skill_data = text
        goal_msg.meta = Meta(caller="chat", priority=Meta.NORMAL_PRIORITY)

        print(f"{Colors.YELLOW}⚙️  Processing command...{Colors.ENDC}")
        self._action_client.send_goal_async(
            goal_msg, feedback_callback=self._on_feedback
        ).add_done_callback(self.goal_response_callback)

    def send_prompt_sync(self, text: str, timeout: float = 15.0) -> str:
        """Like send_prompt(), but blocking: used for the startup auto-check
        (system status), where the result is needed before opening the
        interactive prompt. Non-blocking poll (like skill_impl._wait_future)
        instead of spin_until_future_complete: the node already spins on a
        separate thread (see thread in main()), so polling from the main
        thread doesn't conflict with that spin."""
        if not self._action_client.server_is_ready():
            return "LLM skill server is not available."

        goal_msg = LlmApp.Goal()
        goal_msg.skill_data = text
        goal_msg.meta = Meta(caller="chat", priority=Meta.NORMAL_PRIORITY)
        send_future = self._action_client.send_goal_async(
            goal_msg, feedback_callback=self._on_feedback
        )

        start = time.time()
        while not send_future.done():
            time.sleep(0.01)
            if time.time() - start > timeout:
                return "Timeout waiting for goal acceptance."

        goal_handle = send_future.result()
        if not goal_handle.accepted:
            return "Goal rejected by the robot."

        result_future = goal_handle.get_result_async()
        while not result_future.done():
            time.sleep(0.01)
            if time.time() - start > timeout:
                return "Timeout waiting for result."

        return result_future.result().result.value

    def goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            print(f"{Colors.FAIL}❌ Goal rejected by the robot.{Colors.ENDC}")
            return
        goal_handle.get_result_async().add_done_callback(self.get_result_callback)

    def get_result_callback(self, future):
        result = future.result().result
        print(f"\n{Colors.BLUE}{Colors.BOLD}🤖 Robot Response:{Colors.ENDC} {result.value}\n")
        print(f"{Colors.BOLD}Prompt >>> {Colors.ENDC}", end='', flush=True)

def check_ollama():
    """Returns (server_ok, model_ok, detail). Doesn't block the chat on
    failure - it's just here to give an immediate diagnosis instead of a
    silent timeout."""
    try:
        requests.get(f"{OLLAMA_BASE_URL}/api/version", timeout=2).raise_for_status()
    except Exception as e:
        return False, False, f"Ollama unreachable at {OLLAMA_BASE_URL} ({e})"

    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2)
        resp.raise_for_status()
        models = [m.get('name', '') for m in resp.json().get('models', [])]
        model_ok = any(OLLAMA_MODEL in m for m in models)
        detail = "" if model_ok else f"model '{OLLAMA_MODEL}' not found among: {models or 'none'}"
        return True, model_ok, detail
    except Exception as e:
        return True, False, f"Unable to read the model list ({e})"


def run_health_check(chat_node: LlmChatClient):
    print(f"{Colors.BOLD}🩺 Health check...{Colors.ENDC}")
    all_ok = True

    server_ok, model_ok, detail = check_ollama()
    for label, ok, extra in (
        ("Ollama server", server_ok, "" if server_ok else detail),
        (f"Model '{OLLAMA_MODEL}'", model_ok, "" if model_ok else detail),
    ):
        all_ok &= ok
        mark = f"{Colors.GREEN}[OK]  {Colors.ENDC}" if ok else f"{Colors.FAIL}[FAIL]{Colors.ENDC}"
        print(f"  {mark} {label}" + (f" - {extra}" if extra else ""))

    for name, ok in chat_node.check_ros_services():
        all_ok &= ok
        mark = f"{Colors.GREEN}[OK]  {Colors.ENDC}" if ok else f"{Colors.FAIL}[FAIL]{Colors.ENDC}"
        detail = "" if ok else "not found within the timeout"
        print(f"  {mark} {name}" + (f" - {detail}" if detail else ""))

    print()
    if all_ok:
        print(f"{Colors.GREEN}✅ All checks passed.{Colors.ENDC}\n")
    else:
        print(f"{Colors.YELLOW}⚠️  Some checks failed: the corresponding commands "
              f"may not respond. Check that 'bringup.launch.py' was launched "
              f"with enable_llm:=true and that all nodes had time to start up."
              f"{Colors.ENDC}\n")


def main():
    rclpy.init()
    chat_node = LlmChatClient()

    # English Welcome Message
    print(f"\n{Colors.HEADER}{'='*50}")
    print(f"{Colors.BOLD}🤖 ROS2 LLM AI ROBOTIC ASSISTANT{Colors.ENDC}")
    print(f"{Colors.HEADER}{'='*50}{Colors.ENDC}")
    print(f"{Colors.BLUE}Welcome! You can send natural language commands to the robot.{Colors.ENDC}")
    print("\n" + f"{Colors.BOLD}Supported commands:{Colors.ENDC}")
    print(" • Arm: 'save position', 'save relative to marker'")
    print(" • Gripper: 'open gripper', 'close gripper', 'save open', 'save close'")
    print(" • Workflow: 'execute tasks', 'clear poses'")
    print(" • Status: 'is everything connected?', 'system status'")
    print("-" * 50)
    print(f"{Colors.YELLOW}Tip: Always specify if you want to 'save' or 'execute'.{Colors.ENDC}")
    print(f"{Colors.YELLOW}Type 'exit' or 'quit' to finish.{Colors.ENDC}\n")

    thread = threading.Thread(target=rclpy.spin, args=(chat_node,), daemon=True)
    thread.start()

    run_health_check(chat_node)

    print(chat_node.send_prompt_sync("status"))
    print()

    try:
        while rclpy.ok():
            try:
                user_input = input(f"{Colors.BOLD}Prompt >>> {Colors.ENDC}")
                if user_input.lower() in ['exit', 'quit']:
                    break
                if user_input.strip():
                    chat_node.send_prompt(user_input)
            except EOFError:
                break
    except KeyboardInterrupt:
        pass
    
    print(f"\n{Colors.YELLOW}Shutting down chat...{Colors.ENDC}")
    
    # Correct shutdown logic
    chat_node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
    thread.join()

if __name__ == '__main__':
    main()
