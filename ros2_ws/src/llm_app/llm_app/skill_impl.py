# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

import threading
import time

from rclpy.lifecycle import Node, State, TransitionCallbackReturn
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.action import ActionServer, CancelResponse, GoalResponse

from llm_app_skill_msgs.action import LlmApp
from std_skills.msg import Result as SkillResult
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import SetBool, Trigger

from llm_app import intent_classifier, ollama_client
from llm_app.system_status import SystemStatusChecker
from llm_app.service_dispatch import ServiceDispatcher
from llm_app.skills import load_skills, read_fields

_NO_JSON_MESSAGE = "No valid JSON obtained from the model"
# Overall time on_configure waits for the controller services before failing.
CONFIGURE_TIMEOUT_S = 60.0


def _is_failure(result_msg: str) -> bool:
    """Every failure of run_skill/ServiceDispatcher starts with "Error"."""
    return result_msg.startswith("Error") or result_msg == _NO_JSON_MESSAGE


# ---------------------------------------------------------------------------
# Main node
#
# The NL->intent classifier (rules + Ollama fallback) lives in
# intent_classifier.py/ollama_client.py, the arm/gripper/camera connection
# checks in system_status.py, and the dispatch to generic_arm_controller's
# ROS2 services in service_dispatch.py. This node stays a thin
# orchestrator: it creates the clients/dependencies in on_configure() and
# hands them to those modules, without reimplementing their logic.
# ---------------------------------------------------------------------------
class LlmAppSkillImpl(Node):

    def __init__(self) -> None:
        super().__init__('skill_llm_app')

        self.get_logger().info("Initialising...")
        self._diag_pub    = None
        self._diag_timer  = None
        self._nb_requests = 0
        # caller -> (LLM intent, time) waiting for "conferma": a confirmation only counts
        # from the source that gave the command. Goals run on parallel threads: _lock
        # guards _pending and _nb_requests.
        self._pending = {}
        self._skills = {}
        self._lock = threading.Lock()
        # Set when a goal is canceled: ends the wait on a service reply.
        self._cancel_event = threading.Event()

        # ReentrantCallbackGroup shared by all clients and the action server.
        # Needed so _wait_future() can work without deadlocking inside a
        # callback with MultiThreadedExecutor.
        self._cb_group = ReentrantCallbackGroup()

        self.get_logger().info('Skill llm_app started, but not yet configured.')

    # ------------------------------------------------------------------
    # Helper: non-blocking wait for a future
    # ------------------------------------------------------------------
    # rclpy.spin_until_future_complete(self, future) blocks the node's spin
    # from inside a callback — the future can never complete because the
    # node is stuck waiting on it → deadlock after the first call.
    #
    # Solution: a time.sleep(0.01) loop that yields control every 10ms.
    # This works because we're in a ReentrantCallbackGroup with
    # MultiThreadedExecutor: the other threads keep running.
    def _wait_future(self, future, timeout: float = 10.0):
        start = time.time()
        while not future.done():
            time.sleep(0.01)
            if self._cancel_event.is_set():
                return None
            if time.time() - start > timeout:
                self.get_logger().warn(
                    f"Timeout ({timeout:.1f}s) waiting for service response."
                )
                return None
        return future.result()

    # ------------------------------------------------------------------
    # Action feedback: publishes a human-readable description of what is
    # about to be executed on the LlmApp action's feedback channel
    # (previously unused), so the chat (chatlive.py) can show it while
    # waiting for the final result (especially useful for execute_tasks,
    # which can take up to 10 minutes).
    # ------------------------------------------------------------------
    def _publish_feedback(self, goal_handle, text: str):
        self.get_logger().info(f"[feedback] {text}")
        if goal_handle is None:
            return
        try:
            fb_msg = LlmApp.Feedback()
            fb_msg.feedback.data_str = text
            goal_handle.publish_feedback(fb_msg)
        except Exception as e:
            self.get_logger().warn(f"Unable to publish feedback: {e}")

    # ------------------------------------------------------------------
    # Skill execution
    # ------------------------------------------------------------------

    def run_skill(self, skill_data: str, goal_handle=None, caller: str = "unknown"):
        self.get_logger().info(f"Executing skill with input: {skill_data}")
        with self._lock:
            pending = self._pending.pop(caller, None)
        confirmed = intent_classifier.take_pending(skill_data, pending, time.monotonic())
        if confirmed:
            return self._dispatch(confirmed, goal_handle)
        if intent_classifier.is_confirmation(skill_data):
            return "Nothing to confirm (or more than 15 s passed): give the command again."

        json_data = intent_classifier.parse_structured_intent(skill_data)
        structured = bool(json_data)
        if json_data:
            self.get_logger().info(f"Structured intent received: {json_data}")
        else:
            json_data = intent_classifier.parse_intent_rule_based(skill_data)
            if json_data and self._declared(json_data)[1]:
                json_data = None  # the rules' fields don't fit this robot's skill: ask the LLM
            if json_data:
                self.get_logger().info(f"Intent resolved without the LLM (rules): {json_data}")
        from_llm = not json_data
        if from_llm:
            if intent_classifier.is_negated(skill_data):
                return intent_classifier._NEGATION_MESSAGE
            self._publish_feedback(goal_handle, f"🤔 Interpreting command via Ollama ({ollama_client.OLLAMA_MODEL})...")
            json_data = ollama_client.ask_ollama(skill_data, logger=self.get_logger(),
                                                 skills=self._skills)
        if not json_data:
            return _NO_JSON_MESSAGE
        if isinstance(json_data, dict) and json_data.get("intent") == "none":
            # Refused by the rules (negated command): no service call, no feedback.
            return json_data.get("message", "Command not executed.")
        json_data, error = self._declared(json_data)
        if error:
            return error
        from_voice_rules = (caller == intent_classifier.VOICE_CALLER and not structured
                            and json_data.get("intent") in intent_classifier.VOICE_CONFIRM_INTENTS)
        if (from_llm and self._needs_confirmation(json_data)) or from_voice_rules:
            with self._lock:
                self._pending[caller] = (json_data, time.monotonic())
            return intent_classifier.confirmation_request(json_data)
        return self._dispatch(json_data, goal_handle)

    def _declared(self, json_data):
        """Return (intent, error); a skill keeps only its declared fields."""
        skill = self._skills.get(str(json_data.get("intent")))
        if skill is None:
            return json_data, None
        fields, error = read_fields(skill, json_data)
        return {"intent": skill["id"], **(fields or {})}, error

    def _needs_confirmation(self, json_data):
        skill = self._skills.get(str(json_data.get("intent")))
        if skill is None:
            return intent_classifier.needs_confirmation(json_data)
        return skill.get("confirm", True) is not False  # undeclared risk: ask

    def _dispatch(self, json_data, goal_handle):
        self._publish_feedback(goal_handle, intent_classifier.describe_intent(json_data))
        with self._lock:
            self._nb_requests += 1
        result_msg = self._dispatcher.dispatch(json_data)
        self.get_logger().info(f"Skill completed: {result_msg}")
        return result_msg

    def on_request_goal(self, goal_handle):
        if self._state_machine.current_state[1] != "active":
            self.get_logger().error("Skill is not active yet, rejecting goal")
            return GoalResponse.REJECT
        self.get_logger().info("Accepted a new goal")
        return GoalResponse.ACCEPT

    def on_cancel(self, goal_handle):
        # Cancel = stop the robot too, not only stop waiting for it.
        self.get_logger().warn("Goal cancel requested: stopping the sequence.")
        self._cancel_event.set()
        if self.stop_sequence_client.service_is_ready():
            self.stop_sequence_client.call_async(Trigger.Request())
        return CancelResponse.ACCEPT

    def on_request_exec(self, goal_handle):
        self._cancel_event.clear()
        caller = goal_handle.request.meta.caller or "unknown"
        self.get_logger().info(
            f"Executing skill with data: {goal_handle.request.skill_data} (caller: {caller})"
        )
        result_msg = self.run_skill(goal_handle.request.skill_data, goal_handle, caller)
        failed = _is_failure(result_msg)
        if goal_handle.is_cancel_requested:
            goal_handle.canceled()
        elif failed:
            goal_handle.abort()
        else:
            goal_handle.succeed()
        result = LlmApp.Result(value=result_msg)
        # Mirror failures in the std_skills error code, so programmatic callers
        # (e.g. the gesture commander) don't have to parse the text.
        if failed:
            result.result.error_code = SkillResult.ROS_EOTHER
            result.result.error_msg = result_msg
        return result

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_configure(self, state: State) -> TransitionCallbackReturn:
        with self._lock:
            self._nb_requests = 0

        # All clients use _cb_group to allow the non-blocking wait
        self.save_pose_client = self.create_client(
            SavePose, '/save_pose', callback_group=self._cb_group
        )

        self.clear_poses_client = self.create_client(
            Trigger, '/clear_saved_poses', callback_group=self._cb_group
        )

        self.execute_tasks_client = self.create_client(
            Trigger, '/execute_saved_tasks', callback_group=self._cb_group
        )

        # /relock_marker: rilascia e ri-acquisisce l'aggancio della posa del
        # marker (task_saving_node_complete.py). Volutamente SENZA il
        # wait_for_service bloccante usato per gli altri: e' un servizio
        # aggiunto di recente, e un bring-up con una versione precedente del
        # nodo di salvataggio lascerebbe l'intero llm_app bloccato in
        # on_configure. Se manca, il dispatcher lo segnala e basta.
        self.relock_marker_client = self.create_client(
            Trigger, '/relock_marker', callback_group=self._cb_group
        )

        # /set_teach_mode (task_executor_node_complete.py): no blocking wait,
        # same reason as /relock_marker - robots without teach mode and older
        # controllers don't offer it.
        self.teach_mode_client = self.create_client(
            SetBool, '/set_teach_mode', callback_group=self._cb_group
        )

        # /stop_sequence (task_executor_node_complete.py): no blocking wait, same reason.
        self.stop_sequence_client = self.create_client(
            Trigger, '/stop_sequence', callback_group=self._cb_group
        )

        # The robot's own skills; one whose service is missing is reported when it is used.
        self._skills = load_skills(self.get_logger())
        for skill in self._skills.values():
            skill['client'] = self.create_client(
                skill['srv'], skill['default_interface_path'], callback_group=self._cb_group)
        self.get_logger().info(f"Robot skills: {', '.join(self._skills) or 'none'}")

        # Client to SAVE the gripper action
        self.save_gripper_client = self.create_client(
            GripperCommand, '/save_gripper_action', callback_group=self._cb_group
        )

        # The services the skill cannot work without: one overall deadline, then a visible
        # failure of the transition instead of waiting forever.
        required = {'/save_pose': self.save_pose_client,
                    '/clear_saved_poses': self.clear_poses_client,
                    '/execute_saved_tasks': self.execute_tasks_client}
        deadline = time.monotonic() + CONFIGURE_TIMEOUT_S
        for name, client in required.items():
            while not client.wait_for_service(timeout_sec=1.0):
                if time.monotonic() > deadline:
                    self.get_logger().error(
                        f"Service {name} not available after {CONFIGURE_TIMEOUT_S:.0f} s: "
                        "is generic_arm_controller running? Configuration failed.")
                    return TransitionCallbackReturn.FAILURE
                self.get_logger().info(f"Waiting for service {name}...")

        # "system_status" check: arm detected via freshness of /joint_states
        # (no dedicated FollowJointTrajectory action server: the name
        # changes between robot profiles, while /joint_states is common to
        # all of them), camera detected via presence of a publisher on the
        # image topic.
        self.declare_parameter('joint_states_topic', '/joint_states')
        self.declare_parameter('camera_image_topic', '/camera/camera/color/image_raw')
        self.joint_states_topic = self.get_parameter('joint_states_topic').value
        self.camera_image_topic = self.get_parameter('camera_image_topic').value
        self._status_checker = SystemStatusChecker(
            self, self.joint_states_topic, self.camera_image_topic,
            self._skills.get('gripper', {}).get('client'), self._cb_group,
        )

        self._dispatcher = ServiceDispatcher(
            save_pose_client=self.save_pose_client,
            skills=self._skills,
            clear_poses_client=self.clear_poses_client,
            execute_tasks_client=self.execute_tasks_client,
            save_gripper_client=self.save_gripper_client,
            relock_marker_client=self.relock_marker_client,
            teach_mode_client=self.teach_mode_client,
            stop_sequence_client=self.stop_sequence_client,
            wait_future=self._wait_future,
            status_checker=self._status_checker,
            logger=self.get_logger(),
        )

        self.skill_server = ActionServer(
            self,
            LlmApp,
            "/skill/llm_app",
            goal_callback=self.on_request_goal,
            execute_callback=self.on_request_exec,
            cancel_callback=self.on_cancel,
            callback_group=self._cb_group,
        )

        self._diag_pub   = self.create_publisher(DiagnosticArray, '/diagnostics', 1)
        self._diag_timer = self.create_timer(1., self.publish_diagnostics)

        # Load the LLM only now that the services are up (a failed configure must not leave a
        # model loading), so the first phrase the rules don't resolve doesn't wait for it.
        threading.Thread(target=self._preload_llm, daemon=True).start()

        self.get_logger().info("Skill llm_app configured.")
        return TransitionCallbackReturn.SUCCESS

    def destroy_node(self):
        # The model is kept loaded with no expiry: free its GPU memory when the skill exits
        # (start_skill calls this on Ctrl+C).
        ollama_client.unload_model(logger=self.get_logger())
        return super().destroy_node()

    def _preload_llm(self):
        start = time.monotonic()
        if ollama_client.preload_model(logger=self.get_logger()):
            self.get_logger().info(
                f"LLM {ollama_client.OLLAMA_MODEL} loaded in {time.monotonic() - start:.1f} s.")
        else:
            self.get_logger().warning(
                "LLM preload failed: the first phrase the rules don't resolve may be slow.")

    def on_activate(self, state: State) -> TransitionCallbackReturn:
        self.get_logger().info("Skill llm_app active.")
        return super().on_activate(state)

    def on_deactivate(self, state: State) -> TransitionCallbackReturn:
        self.get_logger().info("Skill llm_app inactive.")
        return super().on_deactivate(state)

    def on_shutdown(self, state: State) -> TransitionCallbackReturn:
        # A configure that failed (services missing) leaves these unset.
        if self._diag_timer is not None:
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
