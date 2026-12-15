#!/usr/bin/env python3
# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Connection checks for arm / gripper / camera, used by the
"system_status" intent (see intent_classifier.py).

Extracted from skill_impl.py for modularity. Unlike intent_classifier it
still needs the node (for create_subscription/count_publishers) and the
gripper client already created in LlmAppSkillImpl.on_configure(), so it's
not pure: it receives them explicitly in the constructor instead of
reading them from `self`.
"""

import time

from sensor_msgs.msg import JointState

STALE_AFTER_SEC = 5.0


class SystemStatusChecker:

    def __init__(self, node, joint_states_topic, camera_image_topic,
                 gripper_client, callback_group):
        self._node = node
        self._joint_states_topic = joint_states_topic
        self._camera_image_topic = camera_image_topic
        self._gripper_client = gripper_client
        self._last_joint_state_time = None
        node.create_subscription(
            JointState, joint_states_topic, self._on_joint_states,
            10, callback_group=callback_group,
        )

    def _on_joint_states(self, msg):
        self._last_joint_state_time = time.time()

    def check(self) -> str:
        arm_ok = (
            self._last_joint_state_time is not None
            and time.time() - self._last_joint_state_time < STALE_AFTER_SEC
        )
        arm_detail = (
            f"{self._joint_states_topic} active" if arm_ok
            else f"no recent messages on {self._joint_states_topic}"
        )

        if self._gripper_client is None:
            gripper_ok, gripper_detail = False, "no gripper skill declared"
        else:
            gripper_ok = self._gripper_client.service_is_ready()
            gripper_detail = (f"{self._gripper_client.srv_name} service "
                              + ("ready" if gripper_ok else "not available"))

        camera_ok = self._node.count_publishers(self._camera_image_topic) > 0
        camera_detail = (
            f"publisher found on {self._camera_image_topic}" if camera_ok
            else f"no publisher on {self._camera_image_topic}"
        )

        lines = ["System status:"]
        for label, ok, detail in (
            ("Arm", arm_ok, arm_detail),
            ("Gripper", gripper_ok, gripper_detail),
            ("Camera", camera_ok, camera_detail),
        ):
            mark = "[OK]  " if ok else "[FAIL]"
            lines.append(f"  {mark} {label} — {detail}")
        return "\n".join(lines)
