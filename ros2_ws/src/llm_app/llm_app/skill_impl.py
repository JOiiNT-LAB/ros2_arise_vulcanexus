# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

import time
import rclpy

from rclpy.lifecycle import Node, State, TransitionCallbackReturn
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.action import ActionServer, GoalResponse

from llm_app_skill_msgs.action import LlmApp
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from ur_msgs.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger
from geometry_msgs.msg import PoseStamped
import requests
import json

# ---------------------------------------------------------------------------
# Configurazione LLM
# ---------------------------------------------------------------------------
OLLAMA_MODEL = "mistral"
OLLAMA_URL   = "http://localhost:11434/api/generate"

# ---------------------------------------------------------------------------
# Prompt NL → JSON ROS (Versione Ottimizzata)
# ---------------------------------------------------------------------------
PROMPT = """
You are an AI that converts natural language into ROS2 service calls for a robot arm and an RG2 gripper.

You MUST output a STRICT JSON with these fields:
{{
  "intent": "save_pose" | "save_gripper" | "gripper" | "clear_poses" | "execute_tasks",
  "save_mode": 0 | 1 | 2,
  "task_name": "<string>",
  "reference_frame": "<string or empty>",
  "command": "open" | "close" | "move",
  "position": <float 0.0 to 1.0>,
  "gripper_type": "rg2"
}}

RULES FOR INTENT:
1. "save_pose": Use this ONLY if the user wants to save the ARM position (coordinates).
2. "save_gripper": Use this if the user wants to SAVE or RECORD a gripper action (open/close/move) to the sequence.
3. "gripper": Use this ONLY if the user wants the gripper to move IMMEDIATELY (no "save" or "record" in the sentence).
4. "clear_poses": To delete everything.
5. "execute_tasks": To run the saved sequence.

GRIPPER COMMANDS (Applied to "gripper" or "save_gripper"):
- If user says "open" or "apri" or "apertura" -> command="open", position=1.0
- If user says "close" or "chiudi" or "chiusura" -> command="close", position=0.0
- If user specifies a percentage or partial movement -> command="move", position=<value>
  - "metà" (half) -> 0.5
  - "20mm" -> 0.24 (since 85mm is 1.0)

CRITICAL DISTINCTION:
- "salva posizione robot" -> intent: "save_pose"
- "salva apertura/chiusura/posizione pinza" -> intent: "save_gripper" (even if they use the word 'posizione', if it refers to 'pinza' it is a gripper task).

- gripper_type: always "rg2" unless "softhand" is mentioned.
- Do NOT output any text besides valid JSON.

User: "{command}"
ONLY JSON.
"""















# ---------------------------------------------------------------------------
# Nodo principale
# ---------------------------------------------------------------------------
class LlmAppSkillImpl(Node):

    def __init__(self) -> None:
        super().__init__('skill_llm_app')

        self.declare_parameter(
            'parameter_name', 'parameter_value',
            ParameterDescriptor(description='A parameter for the skill')
        )

        self.get_logger().info("Initialising...")
        self._timer       = None
        self._diag_pub    = None
        self._diag_timer  = None
        self._nb_requests = 0

        # ReentrantCallbackGroup condiviso da tutti i client e dall'action server.
        # Necessario affinché _wait_future() funzioni senza deadlock dentro
        # un callback con MultiThreadedExecutor.
        self._cb_group = ReentrantCallbackGroup()

        self.get_logger().info('Skill llm_app started, but not yet configured.')

    # ------------------------------------------------------------------
    # Helper: attesa non bloccante di un future
    # ------------------------------------------------------------------
    # rclpy.spin_until_future_complete(self, future) blocca lo spin del nodo
    # dall'interno di un callback — il future non può mai completare perché
    # il nodo è fermo ad aspettarlo → deadlock dopo la prima chiamata.
    #
    # Soluzione: loop time.sleep(0.01) che cede il controllo ogni 10 ms.
    # Funziona perché siamo in un ReentrantCallbackGroup con
    # MultiThreadedExecutor: gli altri thread continuano a girare.
    def _wait_future(self, future, timeout: float = 10.0):
        start = time.time()
        while not future.done():
            time.sleep(0.01)
            if time.time() - start > timeout:
                self.get_logger().warn(
                    f"Timeout ({timeout:.1f}s) attesa risposta servizio."
                )
                return None
        return future.result()

    # ------------------------------------------------------------------
    # Skill execution
    # ------------------------------------------------------------------

    def run_skill(self, skill_data: str):
        self.get_logger().info(f"Eseguendo skill con input: {skill_data}")
        json_data = self.ask_ollama(skill_data)
        if not json_data:
            return "Nessun JSON valido ottenuto dal modello"
        result_msg = self.call_service(json_data)
        self.get_logger().info(f"Skill completata: {result_msg}")
        return result_msg

    def on_request_goal(self, goal_handle):
        if self._state_machine.current_state[1] != "active":
            self.get_logger().error("Skill is not active yet, rejecting goal")
            return GoalResponse.REJECT
        self.get_logger().info("Accepted a new goal")
        return GoalResponse.ACCEPT

    def on_request_exec(self, goal_handle):
        self.get_logger().info(
            f"Executing skill with data: {goal_handle.request.skill_data}"
        )
        result_msg = self.run_skill(goal_handle.request.skill_data)
        goal_handle.succeed()
        return LlmApp.Result(value=result_msg)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_configure(self, state: State) -> TransitionCallbackReturn:
        self._nb_requests = 0

        # Tutti i client usano _cb_group per permettere il wait non bloccante
        self.save_pose_client = self.create_client(
            SavePose, '/save_pose', callback_group=self._cb_group
        )
        while not self.save_pose_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /save_pose...")

        self.clear_poses_client = self.create_client(
            Trigger, '/clear_saved_poses', callback_group=self._cb_group
        )
        while not self.clear_poses_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /clear_saved_poses...")

        self.execute_tasks_client = self.create_client(
            Trigger, '/execute_saved_tasks', callback_group=self._cb_group
        )
        while not self.execute_tasks_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /execute_saved_tasks...")

        self.gripper_client = self.create_client(
            GripperCommand, '/gripper/command', callback_group=self._cb_group
        )
        


        # AGGIUNGI QUESTO: Client per SALVARE l'azione
        self.save_gripper_client = self.create_client(
            GripperCommand, '/save_gripper_action', callback_group=self._cb_group
        )




        while not self.gripper_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /gripper/command...")

        self.skill_server = ActionServer(
            self,
            LlmApp,
            "/skill/llm_app",
            goal_callback=self.on_request_goal,
            execute_callback=self.on_request_exec,
            callback_group=self._cb_group,
        )

        self._diag_pub   = self.create_publisher(DiagnosticArray, '/diagnostics', 1)
        self._diag_timer = self.create_timer(1., self.publish_diagnostics)

        self.get_logger().info("Skill llm_app configured.")
        return TransitionCallbackReturn.SUCCESS

    def on_activate(self, state: State) -> TransitionCallbackReturn:
        self._timer = self.create_timer(1, self.run)
        self.get_logger().info("Skill llm_app active.")
        return super().on_activate(state)

    def on_deactivate(self, state: State) -> TransitionCallbackReturn:
        self.destroy_timer(self._timer)
        self.get_logger().info("Skill llm_app inactive.")
        return super().on_deactivate(state)

    def on_shutdown(self, state: State) -> TransitionCallbackReturn:
        self.skill_server.destroy()
        self.destroy_timer(self._diag_timer)
        self.destroy_publisher(self._diag_pub)
        self.get_logger().info("Skill llm_app finalized.")
        return TransitionCallbackReturn.SUCCESS

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def publish_diagnostics(self):
        arr = DiagnosticArray()
        msg = DiagnosticStatus(
            level=DiagnosticStatus.OK,
            name="/skill/llm_app",
            message="skill llm_app is running",
            values=[
                KeyValue(key="Module name",             value="llm_app"),
                KeyValue(key="Current lifecycle state", value=self._state_machine.current_state[1]),
                KeyValue(key="# invokations",           value=str(self._nb_requests)),
            ],
        )
        arr.header.stamp = self.get_clock().now().to_msg()
        arr.status = [msg]
        self._diag_pub.publish(arr)

    # ------------------------------------------------------------------
    # LLM
    # ------------------------------------------------------------------

    def ask_ollama(self, text):
        prompt = PROMPT.format(command=text)
        try:
            response = requests.post(
                OLLAMA_URL,
                json={"model": OLLAMA_MODEL, "prompt": prompt},
                stream=True,
                timeout=60,
            )
        except Exception as e:
            self.get_logger().error(f"Errore richiesta LLM: {e}")
            return None

        collected = ""
        for line in response.iter_lines():
            if line:
                data = json.loads(line.decode("utf-8"))
                collected += data.get("response", "")

        start = collected.find("{")
        end   = collected.rfind("}") + 1
        if start == -1 or end == 0:
            self.get_logger().error(f"Nessun JSON nell'output LLM: {collected}")
            return None
        try:
            result = json.loads(collected[start:end])
            self.get_logger().info(f"JSON estratto: {result}")
            return result
        except Exception as e:
            self.get_logger().error(f"Errore parsing JSON: {e}")
            return None

    # ------------------------------------------------------------------
    # Dispatch servizi ROS
    # ------------------------------------------------------------------

    def call_service(self, json_data):
        intent = json_data.get("intent")
        self._nb_requests += 1

        # ---- save_pose ------------------------------------------------
        if intent == "save_pose":
            req = SavePose.Request()
            req.save_mode       = json_data.get("save_mode", 0)
            req.task_name       = json_data.get("task_name", "default_pose")
            req.reference_frame = json_data.get("reference_frame", "")
            res = self._wait_future(self.save_pose_client.call_async(req))
            if res is None:
                return "Timeout save_pose"
            return res.message if res.success else f"Errore save_pose: {res.message}"

        # ---- gripper --------------------------------------------------
        elif intent == "gripper":
            req          = GripperCommand.Request()
            req.command  = json_data.get("command", "open")
            raw_pos      = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "auto")

            self.get_logger().info(
                f"Gripper call → cmd={req.command}, "
                f"position={req.position:.2f}, type={req.gripper_type}"
            )
            res = self._wait_future(self.gripper_client.call_async(req))
            if res is None:
                return "Timeout gripper"
            return res.message if res.success else f"Errore gripper: {res.message}"

        # ---- clear_poses ----------------------------------------------
        elif intent == "clear_poses":
            res = self._wait_future(
                self.clear_poses_client.call_async(Trigger.Request())
            )
            if res is None:
                return "Timeout clear_poses"
            return res.message if res.success else f"Errore clear_poses: {res.message}"

        # ---- execute_tasks --------------------------------------------
        elif intent == "execute_tasks":
            res = self._wait_future(
                self.execute_tasks_client.call_async(Trigger.Request()),
                timeout=60.0,   # la sequenza può essere lunga
            )
            if res is None:
                return "Timeout execute_tasks"
            return res.message if res.success else f"Errore execute_tasks: {res.message}"
    # ---- save_gripper ---------------------------------------------
        elif intent == "save_gripper":
            req = GripperCommand.Request()
            req.command = json_data.get("command", "open")
            raw_pos = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "rg2")

            self.get_logger().info(f"Saving Gripper action → {req.command} ({req.position})")
            
            # Chiamiamo il client del PoseSaverNode
            res = self._wait_future(self.save_gripper_client.call_async(req))
            
            if res is None:
                return "Timeout save_gripper"
            return res.message if res.success else f"Errore: {res.message}"
        

        else:
            return f"Intent non riconosciuto: {intent}"

    # ------------------------------------------------------------------
    # Background task
    # ------------------------------------------------------------------

    def run(self) -> None:
        self.get_logger().info("skill llm_app: performing background task...")





























































































































# # Copyright (c) 2026 TODO. All rights reserved.
# #
# # Licensed under the Apache License, Version 2.0 (the "License");
# # you may not use this file except in compliance with the License.
# # You may obtain a copy of the License at
# #
# #     http://www.apache.org/licenses/LICENSE-2.0
# #
# # Unless required by applicable law or agreed to in writing, software
# # distributed under the License is distributed on an "AS IS" BASIS,
# # WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# # See the License for the specific language governing permissions and
# # limitations under the License.

# import time
# import rclpy

# from rclpy.lifecycle import Node
# from rclpy.lifecycle import State
# from rclpy.lifecycle import TransitionCallbackReturn
# from rcl_interfaces.msg import ParameterDescriptor

# from rclpy.action import ActionServer, GoalResponse

# # this is an example of a custom skill action message generated by
# # rpk. We use it to create our API to start/stop the skill
# from llm_app_skill_msgs.action import LlmApp

# from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
# # --- Client servizi NL → ROS ---
# from ur_msgs.srv import SavePose, GripperCommand
# from std_srvs.srv import Trigger


# import requests
# import json

# # --- Configurazione modello LLM ---
# OLLAMA_MODEL = "mistral"
# OLLAMA_URL = "http://localhost:11434/api/generate"

# # --- Prompt che trasforma NL in JSON ROS ---
# PROMPT = """
# You are an AI that converts natural language into ROS2 service calls.

# You MUST output a STRICT JSON with the following fields:

# {{
#   "intent": "save_pose" | "gripper" | "clear_poses" | "execute_tasks",
#   "save_mode": 0 | 1 | 2,
#   "task_name": "<string>",
#   "reference_frame": "<string or empty>",
#   "command": "open" | "close"
# }}

# Rules:
# - Mode 0 → absolute pose (world / robot base)
# - Mode 1 → relative to camera
# - Mode 2 → relative to ArUco markers (format: "aruco_marker_<id>")
# - If the user wants to open/close the gripper, set intent = "gripper" and command = "open"/"close"
# - For clearing poses, set intent = "clear_poses"
# - For executing tasks, set intent = "execute_tasks"
# - Do NOT output any text besides valid JSON.

# NOW CONVERT THIS:
# User: "{command}"
# ONLY JSON.
# """












# class LlmAppSkillImpl(Node):
#     """
#     Implementation of llm_app.

#     This is the main class for the skill. It is a ROS2 node that uses the
#     lifecycle feature of ROS2 to manage its states.

#     This basic skill template does not perform any particular task, and
#     should be used as a starting point to implement your own skills.

#     Don't forget to update accordingly the manifest of the skill, included in
#     package.xml, to describe what your skill is actually doing.
#     """

#     def __init__(self) -> None:
#         """Construct the node."""
#         super().__init__('skill_llm_app')

#         # Declare ROS parameters
#         #
#         # You can add here any parameters that you want to be configurable
#         # from the command line or from a launch file.
#         #
#         # You should also add the same parameters to config/00-defaults.yml
#         self.declare_parameter(
#             'parameter_name', 'parameter_value',
#             ParameterDescriptor(description='A parameter for the skill')
#         )

#         self.get_logger().info("Initialising...")
#         self._timer = None
#         self._diag_pub = None
#         self._diag_timer = None

#         #######################################
#         #
#         # TODO: Add here any other variables
#         # that you need in your node
#         # Initialisation should happen in the
#         # on_configure state.
#         #

#         self._nb_requests = 0

#         self.get_logger().info('Skill llm_app started, but not yet configured.')

#     def run_skill(self, skill_data: str):
#         """
#         Esegue il comando NL ricevuto come goal Action.
#         """
#         self.get_logger().info(f"Eseguendo skill con input: {skill_data}")

#         json_data = self.ask_ollama(skill_data)
#         if not json_data:
#             return "❌ Nessun JSON valido ottenuto dal modello"

#         result_msg = self.call_service(json_data)
#         self.get_logger().info(f"Skill completata con risultato: {result_msg}")

#         return result_msg


#     def on_request_goal(self, goal_handle):
#         """Accept incoming goal if appropriate."""
#         if self._state_machine.current_state[1] != "active":
#             self.get_logger().error("Skill is not active yet, rejecting goal")
#             return GoalResponse.REJECT

#         self.get_logger().info("Accepted a new goal")
#         return GoalResponse.ACCEPT

#     def on_request_exec(self, goal_handle):
#         """Process incoming goal."""
#         self.get_logger().info(f"Executing the skill with data: {goal_handle.request.skill_data}")

#         # chiama run_skill
#         result_msg = self.run_skill(goal_handle.request.skill_data)

#         goal_handle.succeed()
#         return LlmApp.Result(value=result_msg)


#     #################################
#     #
#     # Lifecycle transitions callbacks
#     #
#     def on_configure(self, state: State) -> TransitionCallbackReturn:
#         """
#         Configure the skill.

#         You usually want to do the following in this state:
#         - Read ROS parameters (if any)
#         - Create ROS action clients and servers
#         - Create ROS publishers and subscribers
#         - Start publishing diagnostic information

#         While the skill is configured, but not activated, it should not
#         perform any actions that are not required for configuration, such as
#         effectively processing data or calling external services.
#         For instance, incoming goals on an action server should be rejected.

#         :return: The state machine either invokes a transition to the
#             "inactive" state or stays in "unconfigured" depending on the
#             return value.
#             TransitionCallbackReturn.SUCCESS transitions to "inactive".
#             TransitionCallbackReturn.FAILURE transitions to "unconfigured".
#             TransitionCallbackReturn.ERROR or any uncaught exceptions to
#             "errorprocessing"
#         """
#         self._nb_requests = 0
#         self.save_pose_client = self.create_client(SavePose, '/save_pose')
#         while not self.save_pose_client.wait_for_service(timeout_sec=1.0):
#             self.get_logger().info("Attendo servizio /save_pose...")


#         self.clear_poses_client = self.create_client(Trigger, '/clear_saved_poses')
#         while not self.clear_poses_client.wait_for_service(timeout_sec=1.0):
#             self.get_logger().info("Attendo servizio /clear_saved_poses...")

#         self.execute_tasks_client = self.create_client(Trigger, '/execute_saved_tasks')
#         while not self.execute_tasks_client.wait_for_service(timeout_sec=1.0):
#             self.get_logger().info("Attendo servizio /execute_saved_tasks...")
#         # example API for our skill
#         # (note that we create the action server in the configure state,
#         # so that the API is available to users, but we only start accepting
#         # goals in the activate state)
#         self.skill_server = ActionServer(self,
#                                          LlmApp,
#                                          "/skill/llm_app",
#                                          goal_callback=self.on_request_goal,
#                                          execute_callback=self.on_request_exec)

#         # configure and start diagnostics publishing
#         self._diag_pub = self.create_publisher(DiagnosticArray, '/diagnostics', 1)
#         self._diag_timer = self.create_timer(1., self.publish_diagnostics)

#         self.get_logger().info("Skill llm_app is configured, but not yet active")



        
#         return TransitionCallbackReturn.SUCCESS
#     def on_activate(self, state: State) -> TransitionCallbackReturn:
#         """
#         Activate the skill.

#         You usually want to do the following in this state:
#         - Create and start any timers performing periodic tasks
#         - Start processing data, and accepting action goals, if any

#         """
#         # Define a timer that fires every second to call the run function
#         timer_period = 1  # in sec
#         self._timer = self.create_timer(timer_period, self.run)

#         self.get_logger().info("Skill llm_app is active and running")
#         return super().on_activate(state)

#     def on_deactivate(self, state: State) -> TransitionCallbackReturn:
#         """Stop the timer to stop calling the `run` function (main task of your application)."""
#         self.get_logger().info("Stopping skill...")
#         self.destroy_timer(self._timer)

#         self.get_logger().info("Skill llm_app is stopped (inactive)")
#         return super().on_deactivate(state)

#     def on_shutdown(self, state: State) -> TransitionCallbackReturn:
#         """
#         Shutdown the node, after a shutting-down transition is requested.

#         :return: The state machine either invokes a transition to the
#             "finalized" state or stays in the current state depending on the
#             return value.
#             TransitionCallbackReturn.SUCCESS transitions to "finalized".
#             TransitionCallbackReturn.FAILURE remains in current state.
#             TransitionCallbackReturn.ERROR or any uncaught exceptions to
#             "errorprocessing"
#         """
#         self.get_logger().info('Shutting down llm_app skill.')

#         self.skill_server.destroy()

#         self.destroy_timer(self._diag_timer)
#         self.destroy_publisher(self._diag_pub)

#         self.get_logger().info("Skill llm_app finalized.")
#         return TransitionCallbackReturn.SUCCESS

#     #################################

#     def publish_diagnostics(self):

#         arr = DiagnosticArray()
#         msg = DiagnosticStatus(
#             level=DiagnosticStatus.OK,
#             name="/skill/llm_app",
#             message="skill llm_app is running",
#             values=[
#                 KeyValue(key="Module name", value="llm_app"),
#                 KeyValue(key="Current lifecycle state",
#                          value=self._state_machine.current_state[1]),
#                 KeyValue(key="# invokations", value=str(self._nb_requests)),
#             ],
#         )

#         arr.header.stamp = self.get_clock().now().to_msg()
#         arr.status = [msg]
#         self._diag_pub.publish(arr)
#     def ask_ollama(self, text):
#         prompt = PROMPT.format(command=text)
#         try:
#             response = requests.post(
#                 OLLAMA_URL,
#                 json={"model": OLLAMA_MODEL, "prompt": prompt},
#                 stream=True,
#                 timeout=60
#             )
#         except Exception as e:
#             self.get_logger().error(f"Errore richiesta LLM: {e}")
#             return None

#         collected = ""
#         for line in response.iter_lines():
#             if line:
#                 data = json.loads(line.decode("utf-8"))
#                 collected += data.get("response", "")

#         # Estrai JSON
#         start = collected.find("{")
#         end = collected.rfind("}") + 1
#         if start == -1 or end == -1:
#             return None
#         try:
#             return json.loads(collected[start:end])
#         except Exception as e:
#             self.get_logger().error(f"Errore parsing JSON: {e}")
#             return None
#     def call_service(self, json_data):
#         intent = json_data.get("intent")
#         self._nb_requests += 1  # incrementa contatore richieste

#         if intent == "save_pose":
#             req = SavePose.Request()
#             req.save_mode = json_data.get("save_mode", 0)
#             req.task_name = json_data.get("task_name", "default_pose")
#             req.reference_frame = json_data.get("reference_frame", "")
#             future = self.save_pose_client.call_async(req)
#             rclpy.spin_until_future_complete(self, future)
#             res = future.result()
#             return res.message if res.success else f"Errore save_pose: {res.message}"

#         elif intent == "gripper":
#             req = GripperCommand.Request()
#             req.command = json_data.get("command", "open")
#             future = self.gripper_client.call_async(req)
#             rclpy.spin_until_future_complete(self, future)
#             res = future.result()
#             return res.message if res.success else f"Errore gripper: {res.message}"

#         elif intent == "clear_poses":
#             future = self.clear_poses_client.call_async(Trigger.Request())
#             rclpy.spin_until_future_complete(self, future)
#             res = future.result()
#             return res.message if res.success else f"Errore clear_poses: {res.message}"

#         elif intent == "execute_tasks":
#             future = self.execute_tasks_client.call_async(Trigger.Request())
#             rclpy.spin_until_future_complete(self, future)
#             res = future.result()
#             return res.message if res.success else f"Errore execute_tasks: {res.message}"

#         else:
#             return f"Intent non riconosciuto: {intent}"

#     def run(self) -> None:
#         """
#         Background task of the skill.

#         The main task of your skill. This function will be triggered by
#         the timer in the class, and only when the timer is active.
#         """
#         #######################################
#         #
#         # TODO: Implement here any background
#         # task required by your skill
#         # If the skill is deactivated,
#         # this function is not called anymore
#         #

#         self.get_logger().info("skill llm_app: performing background task...")