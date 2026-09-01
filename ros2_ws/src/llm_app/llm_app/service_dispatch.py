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

from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger


class ServiceDispatcher:

    def __init__(self, *, save_pose_client, gripper_client, clear_poses_client,
                 execute_tasks_client, save_gripper_client, relock_marker_client,
                 wait_future, status_checker, logger):
        self._save_pose_client = save_pose_client
        self._gripper_client = gripper_client
        self._clear_poses_client = clear_poses_client
        self._execute_tasks_client = execute_tasks_client
        self._save_gripper_client = save_gripper_client
        self._relock_marker_client = relock_marker_client
        self._wait_future = wait_future
        self._status_checker = status_checker
        self._logger = logger

    def dispatch(self, json_data) -> str:
        intent = json_data.get("intent")

        # ---- save_pose ------------------------------------------------
        if intent == "save_pose":
            req = SavePose.Request()
            req.save_mode       = json_data.get("save_mode", 0)
            req.task_name       = json_data.get("task_name", "default_pose")
            req.reference_frame = json_data.get("reference_frame", "")
            res = self._wait_future(self._save_pose_client.call_async(req))
            if res is None:
                return "Error: Timeout during save_pose"
            return res.message if res.success else f"Error in save_pose: {res.message}"

        # ---- gripper --------------------------------------------------
        elif intent == "gripper":
            req          = GripperCommand.Request()
            req.command  = json_data.get("command", "open")
            raw_pos      = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "auto")

            self._logger.info(
                f"Gripper call → cmd={req.command}, "
                f"position={req.position:.2f}, type={req.gripper_type}"
            )
            res = self._wait_future(self._gripper_client.call_async(req))
            if res is None:
                return "Error: Timeout during gripper command"
            return res.message if res.success else f"Error in gripper: {res.message}"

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
                timeout=60.0,
            )
            if res is None:
                return "Error: Timeout during execute_tasks"
            return res.message if res.success else f"Error in execute_tasks: {res.message}"

        # ---- save_gripper ---------------------------------------------
        elif intent == "save_gripper":
            req = GripperCommand.Request()
            req.command = json_data.get("command", "open")
            raw_pos = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "auto")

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

        # ---- system_status ---------------------------------------------
        elif intent == "system_status":
            return self._status_checker.check()

        else:
            return f"Error: Intent '{intent}' not recognized."
