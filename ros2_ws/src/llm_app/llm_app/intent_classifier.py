#!/usr/bin/env python3
# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""NL -> intent JSON classifier.

Extracted from skill_impl.py for modularity: contains only the
deterministic rule-based classifier (no ROS dependency) and the
human-readable description of an already-resolved intent, used for the
action feedback. The Ollama call (fallback when the rules aren't enough)
lives in ollama_client.py.
"""

import re

# ---------------------------------------------------------------------------
# Deterministic classifier (EN/IT), tried BEFORE Ollama.
#
# The local Mistral-7B can misclassify even simple phrases (e.g. "save
# position" read as "gripper" instead of "save_pose", seen in production).
# Common phrasings don't need an LLM: a handful of deterministic, instant
# keywords are enough (no round-trip to Ollama). Ollama remains the
# fallback for anything that doesn't fit these patterns (freer/unusual
# phrasings).
# ---------------------------------------------------------------------------
# Trailing \w* stem to absorb inflections (open/opened/opening,
# chiudi/chiuso/chiusura, ...) - only a leading \b so it doesn't match
# inside other words (e.g. "handle" must NOT trigger "hand").
_CLEAR_WORDS   = (r'\bclear\w*', r'\bcancell\w*', r'\bpulisc\w*', r'\breset\w*')
_EXEC_WORDS    = (r'\bexecut\w*', r'\beseg\w*', r'\brun\w*')
_SAVE_WORDS    = (r'\bsav\w*', r'\bsalv\w*', r'\brecord\w*', r'\bregistr\w*')
_GRIPPER_WORDS = (r'\bgripper\w*', r'\bhand\b', r'\bpinz\w*', r'\bmano\b')
_OPEN_WORDS    = (r'\bopen\w*', r'\bapr\w*')
_CLOSE_WORDS   = (r'\bclos\w*', r'\bchiud\w*', r'\bchius\w*')
_CAMERA_WORDS  = (r'\bcamera\w*', r'\btelecamer\w*')
_MARKER_WORDS  = (r'\bmarker\w*', r'\baruco\w*', r'\bmarkator\w*')
_STATUS_WORDS  = (r'\bstatus\w*', r'\bstato\w*', r'\bconnect\w*',
                   r'\bcolleg\w*', r'\bconness\w*')


def _has_any(text: str, patterns) -> bool:
    return any(re.search(p, text) for p in patterns)


def parse_intent_rule_based(text: str):
    t = text.lower().strip()

    is_save    = _has_any(t, _SAVE_WORDS)
    is_gripper = _has_any(t, _GRIPPER_WORDS)
    is_open    = _has_any(t, _OPEN_WORDS)
    is_close   = _has_any(t, _CLOSE_WORDS)

    if _has_any(t, _CLEAR_WORDS):
        return {"intent": "clear_poses"}

    if _has_any(t, _EXEC_WORDS):
        return {"intent": "execute_tasks"}

    if _has_any(t, _STATUS_WORDS):
        return {"intent": "system_status"}

    if is_save and is_gripper:
        if is_open:
            return {"intent": "save_gripper", "command": "open",
                    "position": 1.0, "gripper_type": "auto"}
        if is_close:
            return {"intent": "save_gripper", "command": "close",
                    "position": 0.0, "gripper_type": "auto"}
        return None  # e.g. percentages ("save gripper at 50%") -> needs the LLM

    if is_save and not is_gripper:
        if _has_any(t, _CAMERA_WORDS):
            save_mode, reference_frame = 1, "camera_color_optical_frame"
        elif _has_any(t, _MARKER_WORDS):
            save_mode, reference_frame = 2, "aruco_marker"
        else:
            save_mode, reference_frame = 0, ""
        return {"intent": "save_pose", "save_mode": save_mode,
                "task_name": "voice_saved_pose", "reference_frame": reference_frame}

    if is_gripper and (is_open or is_close):
        command = "open" if is_open else "close"
        return {"intent": "gripper", "command": command,
                "position": 1.0 if command == "open" else 0.0,
                "gripper_type": "auto"}

    return None  # phrase not recognized by the rules -> fallback to Ollama


# ---------------------------------------------------------------------------
# Action feedback: human-readable description of what is about to be
# executed, published BEFORE the service call so the chat (chatlive.py) can
# show it while waiting for the final result (especially useful for
# execute_tasks, which can take up to 60s).
# ---------------------------------------------------------------------------
_SAVE_MODE_NAMES = {0: "absolute (base frame)", 1: "camera-relative", 2: "marker-relative"}


def describe_intent(json_data) -> str:
    intent = json_data.get("intent")
    if intent == "save_pose":
        mode = json_data.get("save_mode", 0)
        mode_name = _SAVE_MODE_NAMES.get(mode, f"mode {mode}")
        return f"💾 Saving current arm position ({mode_name})..."
    if intent == "gripper":
        cmd = json_data.get("command", "?")
        gtype = json_data.get("gripper_type", "auto")
        return f"✋ Moving gripper: {cmd} (type={gtype})..."
    if intent == "save_gripper":
        cmd = json_data.get("command", "?")
        return f"💾 Saving gripper action to sequence: {cmd}..."
    if intent == "clear_poses":
        return "🗑️  Clearing all saved poses..."
    if intent == "execute_tasks":
        return "▶️  Executing saved task sequence (this can take a while)..."
    if intent == "system_status":
        return "📡 Checking connected systems (arm / gripper / camera)..."
    return f"⚙️  Processing intent '{intent}'..."
