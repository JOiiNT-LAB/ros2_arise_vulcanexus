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
import json
import difflib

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
_CLEAR_WORDS   = (r'\bclear\w*', r'\bcancell\w*', r'\bpulisc\w*')
# "run" as a whole word only: "\brun\w*" also matched "runway", "running late", ...
_EXEC_WORDS    = (r'\bexecut\w*', r'\beseg\w*', r'\brun\b')
_SAVE_WORDS    = (r'\bsav\w*', r'\bsalv\w*', r'\brecord\w*', r'\bregistr\w*')
_GRIPPER_WORDS = (r'\bgripper\w*', r'\bhand\b', r'\bpinz\w*', r'\bmano\b')
_OPEN_WORDS    = (r'\bopen\w*', r'\bapr\w*')
# Whole words, and not "close to": "move closer", "bring the hand close to the box" are motion.
_CLOSE_WORDS   = (r'\bclos(e|ed|ing)\b(?!\s+to\b)', r'\bchiud\w*', r'\bchius\w*')
_CAMERA_WORDS  = (r'\bcamera\w*', r'\btelecamer\w*')
_MARKER_WORDS  = (r'\bmarker\w*', r'\baruco\w*', r'\bmarkator\w*')
# "marker 31", "marker numero 31", "marker n. 31", "aruco id 31": the frame aruco_marker_31.
_MARKER_NUMBER = re.compile(r'\b(?:marker|aruco|markator)\w*\s+(?:(?:numero|number|num|nr|n|id)\.?\s*)?(\d+)\b')
# What clear/execute act on. Without one of these, "all clear, you can go" or "I need to
# run" would delete the poses or move the arm; a lone verb ("clear", "run") still counts.
_SEQUENCE_WORDS = (r'\bpos[ea]\b', r'\bposes\b', r'\bposition\w*', r'\bposizion\w*',
                   r'\bsequen\w*', r'\btask\w*', r'\beverything\b', r'\btutt[oaie]\b')
_STATUS_WORDS  = (r'\bstatus\w*', r'\bstato\w*', r'\bconnect\w*',
                   r'\bcolleg\w*', r'\bconness\w*')
# Ri-aggancio della posa del marker (/relock_marker). Richiede SEMPRE anche una
# parola di _MARKER_WORDS: da sole "lock"/"aggancia" sono troppo generiche.
_RELOCK_WORDS  = (r'\brelock\w*', r'\block\w*', r'\baggancia\w*',
                   r'\baggancio\w*', r'\briaggancia\w*', r'\briaggancio\w*',
                   r'\bririlev\w*', r'\briguarda\w*')
# Teach mode (hand-guiding: /set_teach_mode). The direction must be explicit:
# "teach mode" alone is ambiguous and is left to the LLM. Leading \b only, so
# "deactivate"/"disattiva"/"disabilita" never match the enable words.
# "teach"/"insegna" need "mode"/"modalità": "we start the teach demo" is not a command.
_TEACH_WORDS = (r'\bteach\w* mode\b', r'\bmodalit\w* (di )?insegn\w*', r'\bhand[- ]?guid\w*',
                r'\bguida manuale\b', r'\bfree[- ]?driv\w*')
_ENABLE_WORDS = (r'\benabl\w*', r'\bactivat\w*', r'\bon\b', r'\bstart\w*',
                 r'\benter\w*', r'\battiv\w*', r'\babilit\w*', r'\bentra\w*')
_DISABLE_WORDS = (r'\bdisabl\w*', r'\bdeactivat\w*', r'\boff\b', r'\bstop\w*',
                  r'\bexit\w*', r'\bleav\w*', r'\bdisattiv\w*',
                  r'\bdisabilit\w*', r'\besc[ie]\b')


# Emergency stop of the running sequence. Checked after teach mode: "stop teach mode" is
# teach_mode enable=false (\bstop\w* is in _DISABLE_WORDS). Exempt from negation: when in
# doubt ("non fermarti") stopping is the safe reading.
_STOP_WORDS = (r'\bstop\b', r'\bferma\w*', r'\balt\b', r'\babort\w*',
               r'\bemergency\b', r'\barresto\b')


# A negated command ("don't execute", "non eseguire") must never trigger the
# action it names. The apostrophe class also covers the typographic one that
# speech-to-text and phone keyboards produce.
# "no" / "non" are also ordinary words ("non relativo al marker", "no, save it"): they negate
# only right before an action verb, at most 2 words away and in the same clause.
_ACTION_VERBS = (_EXEC_WORDS + _CLEAR_WORDS + _SAVE_WORDS + _OPEN_WORDS + _CLOSE_WORDS
                 + _RELOCK_WORDS + (r'\bmov\w*', r'\bmuov\w*', r'\bspost\w*'))
_NEAR_ACTION = r"\b(?:no|non)\s+(?:\w+\s+){0,2}(?:" + "|".join(_ACTION_VERBS) + ")"
_NEGATION_WORDS = (r"\bnot\b", r"\bnever\b", r"\bwithout\b",
                   r"\bdon['’]?t\b", r"\bdoesn['’]?t\b", r"\bcan['’]?t\b",
                   r"\bcannot\b", r"\bmai\b", r"\bsenza\b", _NEAR_ACTION)

_CAMERA_MESSAGE = ("Saving relative to the camera is not supported: the camera moves with "
                   "the arm. Save relative to the robot base or to the marker instead.")
# "cancella l'ultima posa", "delete pose 3": the controller can only clear the whole sequence.
# Refused here and not in the LLM prompt, where it changed Mistral's answer to other phrases.
_DELETE_WORDS = _CLEAR_WORDS + (r"\bdelet\w*", r"\bremov\w*", r"\belimin\w*", r"\btogli\w*")
_POINT_WORDS = _SEQUENCE_WORDS + (r"\bpoints?\b", r"\bpunt[oi]\b")
_SINGLE_POSE_WORDS = (r"\blast\b", r"ultim[aoei]\b", r"\d",
                      r"\b(?:first|prim[ao])\s+(?:pos|point|punt|step|task)")
_SINGLE_POSE_MESSAGE = ("Deleting a single pose is not supported, nothing was deleted: "
                        "only the whole sequence can be cleared.")
_NEGATION_MESSAGE = ("Negated command, nothing was done. "
                     "Please rephrase it without the negation.")


def _has_any(text: str, patterns) -> bool:
    return any(re.search(p, text) for p in patterns)


# ---------------------------------------------------------------------------
# Tolleranza ai typo sul reference frame di save_pose ("amerkl" invece di
# "marker", "cammera" invece di "camera", ...): senza questo controllo, una
# parola col typo non matcha _CAMERA_WORDS/_MARKER_WORDS e il codice sotto
# ricadeva SILENZIOSAMENTE su save_mode=0 (absolute) - salvataggio "riuscito"
# ma nel frame sbagliato, senza nessun errore visibile (visto in produzione:
# "save position relative to amerkl" -> salvato come absolute). Se una
# parola non riconosciuta da NESSUN pattern del classificatore è comunque
# molto simile a "marker"/"aruco"/"camera", è più sicuro non indovinare e
# lasciar decidere al fallback Ollama (ritornando None) invece di salvare
# nel frame di default.
# ---------------------------------------------------------------------------
_MARKER_ROOTS = ("marker", "aruco")
_CAMERA_ROOTS = ("camera", "telecamera")

_KNOWN_COMMAND_ROOTS = (
    "clear", "cancel", "pulisc", "reset",
    "execut", "eseg", "run",
    "sav", "salv", "record", "registr",
    "gripper", "hand", "pinz", "mano",
    "open", "apr",
    "clos", "chiud", "chius",
    "camera", "telecamer", "marker", "aruco", "markator",
    "status", "stato", "connect", "colleg", "conness",
    "relock", "lock", "aggancia", "aggancio", "riaggan", "riguarda", "ririlev",
    "posit", "posizion", "pose", "posa", "relativ", "rispett",
    "current", "attual", "pleas", "robot", "arm", "this", "the", "al", "la",
)


def _is_known_word(word: str) -> bool:
    return any(word.startswith(root) for root in _KNOWN_COMMAND_ROOTS)


def _looks_like_typo_of(text: str, roots, min_ratio: float = 0.6) -> bool:
    for word in re.findall(r"[a-zà-ù]+", text):
        if len(word) < 5 or _is_known_word(word):
            continue
        if any(difflib.SequenceMatcher(None, word, root).ratio() >= min_ratio
               for root in roots):
            return True
    return False


# ---------------------------------------------------------------------------
# Confirmation of LLM-resolved intents. The rules are exact; the LLM is not (a misheard or
# hallucinated phrase is forced into some intent by `format: json`). Anything that moves the
# arm on its own or deletes data then waits for an explicit "conferma", like the gestures'
# arm-and-confirm. Structured intents (gestures) were already confirmed by the commander.
# ---------------------------------------------------------------------------
CONFIRM_INTENTS = ("teach_mode",)  # the declared skills say it themselves
# Spoken commands are the most error-prone input (misheard words), so even a rule match of
# these needs "conferma" when the goal comes from the voice node.
VOICE_CALLER = "voice"
VOICE_CONFIRM_INTENTS = ("execute_tasks", "clear_poses")
CONFIRM_WINDOW_S = 15.0
_CONFIRM_RE = re.compile(r"^\s*(confirm|confirmed|conferma|confermo)\s*[.!]*\s*$")


def is_confirmation(text: str) -> bool:
    return bool(_CONFIRM_RE.match(text.lower()))


def is_negated(text: str) -> bool:
    """A phrase the rules did not resolve but that negates: never let the LLM guess it."""
    t = text.lower()
    return _has_any(t, _NEGATION_WORDS) and not _has_any(t, _STOP_WORDS)


def needs_confirmation(intent_json) -> bool:
    return intent_json.get("intent") in CONFIRM_INTENTS


def confirmation_request(intent_json) -> str:
    return (f"Not done yet. I understood {_intent_and_fields(intent_json)}: reply "
            f"\"conferma\" within {CONFIRM_WINDOW_S:.0f} s to do it.")


def take_pending(text: str, pending, now: float):
    """
    Return the held intent if `text` confirms it in time, else None.

    pending is (intent_json, held_at) or None. Any message consumes it: only the very next
    one can confirm.
    """
    if pending is None or not is_confirmation(text):
        return None
    intent_json, held_at = pending
    return intent_json if now - held_at <= CONFIRM_WINDOW_S else None


def parse_structured_intent(text: str):
    """
    Return the intent dict if `text` is already a JSON intent, else None.

    Non-language front-ends (e.g. the hand gesture commander) send the
    resolved intent as a JSON object such as {"intent": "save_pose",
    "save_mode": 0}: it skips the rules and the LLM and goes straight to the
    dispatcher, which validates its fields like any other intent. Plain text
    is never treated as structured, so typed and spoken commands are
    unaffected.
    """
    s = text.strip()
    if not s.startswith("{"):
        return None
    try:
        data = json.loads(s)
    except ValueError:
        return None
    if isinstance(data, dict) and isinstance(data.get("intent"), str):
        return data
    return None


def parse_intent_rule_based(text: str):
    """
    Return the intent JSON for `text`, or None to let the LLM decide.

    A negated action returns {"intent": "none", "message": ...}: the caller
    must report the message and call no service (and must not ask the LLM,
    which is unreliable on exactly these phrases). system_status is read-only,
    so it is exempt from the negation check.
    """
    t = text.lower().strip()
    intent_json = _match_intent(t)
    if intent_json == {"intent": "stop"}:
        return intent_json
    # A bare execute/clear verb counts too ("don't execute" has no object): never ask the LLM.
    acts = (intent_json is not None and intent_json["intent"] != "system_status") \
        or _has_any(t, _EXEC_WORDS + _CLEAR_WORDS)
    if acts and _has_any(t, _NEGATION_WORDS):
        return {"intent": "none", "message": _NEGATION_MESSAGE}
    return intent_json


def _match_intent(t: str):

    is_save    = _has_any(t, _SAVE_WORDS)
    is_gripper = _has_any(t, _GRIPPER_WORDS)
    is_open    = _has_any(t, _OPEN_WORDS)
    is_close   = _has_any(t, _CLOSE_WORDS)

    if _has_any(t, _RELOCK_WORDS) and _has_any(t, _MARKER_WORDS):
        return {"intent": "relock_marker"}

    if _has_any(t, _TEACH_WORDS):
        enable, disable = _has_any(t, _ENABLE_WORDS), _has_any(t, _DISABLE_WORDS)
        if enable == disable:
            return None  # no direction, or both: let the LLM decide
        return {"intent": "teach_mode", "enable": enable}

    if _has_any(t, _STOP_WORDS):
        return {"intent": "stop"}

    names_target = _has_any(t, _SEQUENCE_WORDS) or len(t.split()) == 1
    is_exec = _has_any(t, _EXEC_WORDS) and names_target
    if is_exec and is_save:
        return None  # "save this pose and run it": two actions, let the LLM decide

    if all(_has_any(t, w) for w in (_DELETE_WORDS, _POINT_WORDS, _SINGLE_POSE_WORDS)):
        return {"intent": "none", "message": _SINGLE_POSE_MESSAGE}

    if _has_any(t, _CLEAR_WORDS) and names_target:
        return {"intent": "clear_poses"}

    if is_exec:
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
        if _has_any(t, _MARKER_WORDS):
            number = _MARKER_NUMBER.search(t)
            save_mode = 1
            reference_frame = f"aruco_marker_{number.group(1)}" if number else "aruco_marker"
        elif _has_any(t, _CAMERA_WORDS):
            # No camera-relative mode: refuse explicitly instead of saving w.r.t. the base.
            return {"intent": "none", "message": _CAMERA_MESSAGE}
        elif _looks_like_typo_of(t, _MARKER_ROOTS) or _looks_like_typo_of(t, _CAMERA_ROOTS):
            return None  # probabile typo su marker/camera: lascia decidere a Ollama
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
# execute_tasks, which can take up to 10 minutes).
# ---------------------------------------------------------------------------
_SAVE_MODE_NAMES = {0: "absolute (base frame)", 1: "marker-relative"}


def _intent_and_fields(json_data) -> str:
    fields = ", ".join(f"{k}={v}" for k, v in json_data.items() if k != "intent")
    return f"'{json_data.get('intent')}'" + (f" ({fields})" if fields else "")


def describe_intent(json_data) -> str:
    intent = json_data.get("intent")
    if intent == "save_pose":
        mode = json_data.get("save_mode", 0)
        mode_name = _SAVE_MODE_NAMES.get(mode, f"mode {mode}")
        frame = json_data.get("reference_frame") or ""
        if mode == 1 and frame.startswith("aruco_marker_"):
            mode_name += f", marker {frame.rsplit('_', 1)[1]}"
        return f"💾 Saving current arm position ({mode_name})..."
    if intent == "save_gripper":
        cmd = json_data.get("command", "?")
        return f"💾 Saving gripper action to sequence: {cmd}..."
    if intent == "clear_poses":
        return "🗑️  Clearing all saved poses..."
    if intent == "execute_tasks":
        return "▶️  Executing saved task sequence (this can take a while)..."
    if intent == "stop":
        return "🛑 Stopping the running sequence..."
    if intent == "system_status":
        return "📡 Checking connected systems (arm / gripper / camera)..."
    if intent == "relock_marker":
        return "🎯 Re-locking the marker pose (look at the marker)..."
    if intent == "teach_mode":
        if json_data.get("enable") is True:
            return "🖐️  Enabling teach mode (the arm can be guided by hand)..."
        return "🔒 Disabling teach mode (trajectory controller back on)..."
    return f"⚙️  Processing intent {_intent_and_fields(json_data)}..."
