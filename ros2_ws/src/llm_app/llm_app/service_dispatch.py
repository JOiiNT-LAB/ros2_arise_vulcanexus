#!/usr/bin/env python3
# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Dispatch of an already-resolved intent JSON to the service of the skill the
robot declares for it (skills.py).

Extracted from skill_impl.py for modularity: receives the skills with their clients (created
in LlmAppSkillImpl.on_configure()), the non-blocking wait helper
(LlmAppSkillImpl._wait_future) and the SystemStatusChecker already built,
instead of reading them from `self`.
"""

from llm_app.skills import make_request, read_fields


class ServiceDispatcher:

    def __init__(self, *, skills, wait_future, status_checker, logger):
        self._skills = skills
        self._wait_future = wait_future
        self._status_checker = status_checker
        self._logger = logger

    def dispatch(self, json_data) -> str:
        if not isinstance(json_data, dict):
            return "Error: invalid command format."
        intent = json_data.get("intent")

        # ---- system_status ---------------------------------------------
        if intent == "system_status":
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
            timeout = skill.get('timeout_s', 10.0)
            res = self._wait_future(skill['client'].call_async(make_request(skill, fields)),
                                    timeout=timeout)
            if res is None:
                return (f"Error: Timeout during {intent} after {timeout:.0f} s: "
                        "it may still be running.")
            return res.message if res.success else f"Error in {intent}: {res.message}"

        else:
            return f"Error: Intent '{intent}' not recognized or not offered by this robot."
