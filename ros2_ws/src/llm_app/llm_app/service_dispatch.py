#!/usr/bin/env python3
# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Dispatch of an already-resolved intent JSON to generic_arm_controller's
ROS2 services - one branch per intent, the exact same behavior that used to
live in LlmAppSkillImpl.call_service().

Extracted from skill_impl.py for modularity: receives the clients (created
in LlmAppSkillImpl.on_configure()), the non-blocking wait helper
(LlmAppSkillImpl._wait_future) and the SystemStatusChecker already built,
instead of reading them from `self`.
"""

import re

from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import SetBool, Trigger

from llm_app.skills import read_fields

# A replay runs every saved step (up to 20 s per move, 10 s per gripper step, plus pauses):
# answering "timeout" while the arm still moves made the front ends take new commands.
EXECUTE_TASKS_TIMEOUT_S = 600.0

# What the LLM may put in save_pose: it ends up in a TF frame name and in the JSON file.
_MARKER_FRAME_RE = re.compile(r'^aruco_marker(_\d+)?$')
_TASK_NAME_RE = re.compile(r'^[a-z0-9_]{1,40}$')


class ServiceDispatcher:

    def __init__(self, *, save_pose_client, skills, clear_poses_client,
                 execute_tasks_client, save_gripper_client, relock_marker_client,
                 wait_future, status_checker, logger, teach_mode_client=None,
                 stop_sequence_client=None):
        self._save_pose_client = save_pose_client
        self._skills = skills
        self._clear_poses_client = clear_poses_client
        self._execute_tasks_client = execute_tasks_client
        self._save_gripper_client = save_gripper_client
        self._relock_marker_client = relock_marker_client
        self._teach_mode_client = teach_mode_client
        self._stop_sequence_client = stop_sequence_client
        self._wait_future = wait_future
        self._status_checker = status_checker
        self._logger = logger

    @staticmethod
    def _gripper_fields(json_data):
        """
        Validate command, position and gripper_type of an LLM/rule JSON.

        Return ((command, position, gripper_type), None) or (None, error_msg).
        """
        command = json_data.get("command", "open")
        if not isinstance(command, str):
            return None, "Error: invalid gripper command."

        raw_pos = json_data.get("position", None)
        if raw_pos is None:
            if command not in ("open", "close"):
                # was 0.0 = fully closed: an LLM "move" without a position must not grasp
                return None, f"Error: gripper '{command}' needs a position between 0 and 1."
            position = 1.0 if command == "open" else 0.0
        else:
            try:
                position = float(raw_pos)
            except (TypeError, ValueError):
                return None, "Error: invalid gripper position."
            if not 0.0 <= position <= 1.0:  # also rejects NaN
                return None, "Error: gripper position must be between 0 and 1."

        gripper_type = json_data.get("gripper_type", "auto")
        if not isinstance(gripper_type, str):
            return None, "Error: invalid gripper type."
        return (command, position, gripper_type), None

    def dispatch(self, json_data) -> str:
        if not isinstance(json_data, dict):
            return "Error: invalid command format."
        intent = json_data.get("intent")

        # ---- save_pose ------------------------------------------------
        if intent == "save_pose":
            save_mode = json_data.get("save_mode", 0)
            # bool is an int subclass: reject it explicitly.
            if isinstance(save_mode, bool) or save_mode not in (0, 1):
                return (f"Error: invalid save_mode {save_mode!r} "
                        "(expected 0 = robot base or 1 = marker).")
            frame = json_data.get("reference_frame", "")
            if not isinstance(frame, str) or (frame and not _MARKER_FRAME_RE.match(frame)):
                return (f"Error: invalid reference_frame {frame!r} "
                        "(expected aruco_marker or aruco_marker_<N>).")
            if (save_mode == 1) != bool(frame):
                return ("Error: save_mode 1 needs a marker reference_frame, "
                        "save_mode 0 needs none.")
            task_name = json_data.get("task_name", "default_pose")
            if not isinstance(task_name, str) or not _TASK_NAME_RE.match(task_name):
                task_name = "voice_saved_pose"
            req = SavePose.Request()
            req.save_mode       = int(save_mode)
            req.task_name       = task_name
            req.reference_frame = frame
            res = self._wait_future(self._save_pose_client.call_async(req))
            if res is None:
                return "Error: Timeout during save_pose"
            return res.message if res.success else f"Error in save_pose: {res.message}"

        # ---- clear_poses ----------------------------------------------
        elif intent == "clear_poses":
            res = self._wait_future(
                self._clear_poses_client.call_async(Trigger.Request())
            )
            if res is None:
                return "Error: Timeout during clear_poses"
            return res.message if res.success else f"Error in clear_poses: {res.message}"

        # ---- execute_tasks --------------------------------------------
        elif intent == "execute_tasks":
            res = self._wait_future(
                self._execute_tasks_client.call_async(Trigger.Request()),
                timeout=EXECUTE_TASKS_TIMEOUT_S,
            )
            if res is None:
                return (f"Error: Timeout during execute_tasks after "
                        f"{EXECUTE_TASKS_TIMEOUT_S:.0f} s: the sequence may still be running.")
            return res.message if res.success else f"Error in execute_tasks: {res.message}"

        # ---- save_gripper ---------------------------------------------
        elif intent == "save_gripper":
            fields, error = self._gripper_fields(json_data)
            if error:
                return error
            req = GripperCommand.Request()
            req.command, req.position, req.gripper_type = fields

            self._logger.info(f"Saving Gripper action → {req.command} ({req.position})")

            res = self._wait_future(self._save_gripper_client.call_async(req))

            if res is None:
                return "Error: Timeout during save_gripper"
            return res.message if res.success else f"Error: {res.message}"

        # ---- relock_marker ---------------------------------------------
        # Serve solo quando l'oggetto viene spostato durante una sessione di
        # insegnamento: l'aggancio iniziale e' automatico, questo lo rifa'.
        elif intent == "relock_marker":
            if not self._relock_marker_client.service_is_ready():
                return ("Error: /relock_marker non disponibile "
                        "(nodo di salvataggio non avviato o versione precedente).")
            res = self._wait_future(
                self._relock_marker_client.call_async(Trigger.Request())
            )
            if res is None:
                return "Error: Timeout during relock_marker"
            return res.message if res.success else f"Error in relock_marker: {res.message}"

        # ---- teach_mode ------------------------------------------------
        # Hand-guiding on/off (/set_teach_mode in task_executor_node_complete).
        # Like /relock_marker the service may be missing (robot without teach
        # mode, older controller): report it instead of waiting.
        elif intent == "teach_mode":
            enable = json_data.get("enable")
            if not isinstance(enable, bool):
                return 'Error: teach_mode needs "enable": true or false.'
            if (self._teach_mode_client is None
                    or not self._teach_mode_client.service_is_ready()):
                return ("Error: /set_teach_mode not available "
                        "(task executor not started or older version).")
            res = self._wait_future(
                self._teach_mode_client.call_async(SetBool.Request(data=enable))
            )
            if res is None:
                return "Error: Timeout during teach_mode"
            return res.message if res.success else f"Error in teach_mode: {res.message}"

        # ---- stop -------------------------------------------------------
        # Optional like /relock_marker: older controllers don't offer it.
        elif intent == "stop":
            if (self._stop_sequence_client is None
                    or not self._stop_sequence_client.service_is_ready()):
                return "Error: /stop_sequence not available."
            res = self._wait_future(
                self._stop_sequence_client.call_async(Trigger.Request())
            )
            if res is None:
                return "Error: Timeout during stop"
            return res.message if res.success else f"Error in stop: {res.message}"

        # ---- system_status ---------------------------------------------
        elif intent == "system_status":
            return self._status_checker.check()

        # ---- skills declared by the robot (skills.py) --------------------
        elif str(intent) in self._skills:
            skill = self._skills[intent]
            fields, error = read_fields(skill, json_data)
            if error:
                return error
            if not skill['client'].service_is_ready():
                return f"Error: {skill['default_interface_path']} not available."
            self._logger.info(f"{skill['default_interface_path']} ← {fields}")
            res = self._wait_future(skill['client'].call_async(skill['srv'].Request(**fields)),
                                    timeout=skill.get('timeout_s', 10.0))
            if res is None:
                return f"Error: Timeout during {intent}"
            return res.message if res.success else f"Error in {intent}: {res.message}"

        else:
            return f"Error: Intent '{intent}' not recognized or not offered by this robot."
