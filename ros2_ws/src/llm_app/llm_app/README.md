# llm_app (Python package)

## Overview
Source of the `llm_app` ROS 2 skill: a lifecycle node serving the `/skill/llm_app` action
(`llm_app_skill_msgs/action/LlmApp`) that turns a sentence (or an already structured intent) into a
call to one of the `generic_arm_controller` services. The NL logic (`intent_classifier`,
`ollama_client`) is ROS-free; the ROS wiring lives in `skill_impl`, `service_dispatch` and
`system_status`. `chatlive` and `Voice_command_node` are action clients (typed / spoken front-ends).
Package-level usage, command examples and troubleshooting are in [`../README.md`](../README.md).

## Interface
- Console scripts (`../setup.py`): `start_skill` → `start_skill.py:main`, `chatlive` →
  `chatlive.py:main`, `Voice_command_node` → `Voice_command_node.py:main`, `audio_diagnostic` →
  `audio_diagnostic.py:main`.
- `[skill_impl.py:LlmAppSkillImpl]` lifecycle node `skill_llm_app` (renamed to `llm_app` by launch/llm_app.launch.py); action server `/skill/llm_app`;
  `run_skill(skill_data, goal_handle=None) -> str`; publishes `/diagnostics` every 1 s;
  parameters `joint_states_topic` (default `/joint_states`) and `camera_image_topic` (default
  `/camera/camera/color/image_raw`).
- `[intent_classifier.py]` `parse_structured_intent`, `parse_intent_rule_based`, `describe_intent`,
  `is_confirmation`, `is_negated`, `needs_confirmation`, `confirmation_request`, `take_pending`;
  constants `CONFIRM_INTENTS = ("clear_poses", "teach_mode")`,
  `CONFIRM_WINDOW_S = 15.0`.
- `[ollama_client.py]` `ask_ollama(text, logger=None)`, `preload_model`, `unload_model`;
  `OLLAMA_MODEL` (env `LLM_APP_MODEL`, default `mistral`), `OLLAMA_URL` (from env `OLLAMA_HOST`,
  default `localhost:11434`),
  `KEEP_ALIVE = -1`, `PRELOAD_TIMEOUT_S = 180`.
- `[service_dispatch.py:ServiceDispatcher]` `dispatch(json_data) -> str`, one branch per intent:
  `clear_poses`, `save_gripper`, `relock_marker`,
  `teach_mode`, `stop`, `system_status`, plus the declared skills, with their `timeout_s`.
- `[skills.py]` `load_skills(logger)`: the services declared as skills in the installed packages'
  `package.xml`; `read_fields`, `prompt_rules`. The `gripper`, `save_pose` and `execute_tasks` intents come from here, see
  [Adding a robot skill](../README.md#adding-a-robot-skill).
- `[system_status.py:SystemStatusChecker]` `check() -> str`; `STALE_AFTER_SEC = 5.0`.
- `[chatlive.py]` `LlmChatClient`, `check_ollama`, `run_health_check`, `main`.
- `[Voice_command_node.py:VoiceCommandNode]` parameters `whisper_model`, `rms_threshold`,
  `silence_sec`, `min_speech_sec`, `calibrate_sec`, `noise_factor`, `rms_floor`, `language`,
  `device_index`, `sample_rate`.

## Invariants
- Every failure string returned by `run_skill`/`dispatch` starts with `Error`, or equals
  `"No valid JSON obtained from the model"`; `on_request_exec` maps exactly those to
  `std_skills Result.error_code = ROS_EOTHER` [skill_impl.py:_is_failure, on_request_exec].
- Resolution order in `run_skill`: pending confirmation → structured JSON intent → rules → Ollama
  [skill_impl.py:run_skill]. Plain text is never parsed as JSON unless it starts with `{` and
  holds a string `"intent"` [intent_classifier.py:parse_structured_intent].
- An intent is held for confirmation if the LLM resolved it and it is in `CONFIRM_INTENTS` or a skill not declared `confirm: false`, or if it
  came from the voice node and is in `VOICE_CONFIRM_INTENTS`. It is held per `meta.caller`; the
  held intent is consumed by the very next message, valid for 15 s
  [skill_impl.py:run_skill, intent_classifier.py:take_pending].
- A negated phrase the rules do not resolve is refused, never sent to the LLM; `system_status` is
  exempt from negation [intent_classifier.py:parse_intent_rule_based, is_negated].
- Marker-relative saves use `reference_frame = "aruco_marker"`, or `"aruco_marker_<N>"` when the
  phrase names a marker number [intent_classifier.py:_MARKER_NUMBER, _match_intent]. Camera-relative
  saves are refused with `{"intent": "none"}` [intent_classifier.py:_CAMERA_MESSAGE].
- `save_pose` is checked against its declaration: `save_mode` must be `0` or `1`, a marker frame is
  needed with 1 and refused with 0 [skills.py:read_fields]. Gripper `position` must be in `[0, 1]` and a
  `move` without a position is an error [service_dispatch.py:dispatch, _gripper_fields].
- `/clear_saved_poses` blocks
  `on_configure()` until available, and it fails after 60 s; `/relock_marker`, `/set_teach_mode`,
  `/stop_sequence` and `/save_gripper_action` do not [skill_impl.py:on_configure]. A goal is rejected unless the node is `active`
  [skill_impl.py:on_request_goal].
- `Voice_command_node` forwards a lone confirmation word even though it has fewer than 2 words
  [Voice_command_node.py:_is_valid_command].

## Side Effects
- Calls `generic_arm_controller` services, which move the arm/gripper and mutate the saved
  sequence: `/save_pose`, `/save_gripper_action`, `/gripper/command`, `/clear_saved_poses`,
  `/execute_saved_tasks`, `/relock_marker`, `/set_teach_mode`, `/stop_sequence`
  [service_dispatch.py:dispatch].
- HTTP POST to Ollama (`OLLAMA_URL`, 60 s timeout); preloads the model in a thread on
  configure and unloads it in `destroy_node()` [ollama_client.py, skill_impl.py:on_configure,
  destroy_node].
- Subscribes to `joint_states_topic` and reads publisher counts on `camera_image_topic`
  [system_status.py:SystemStatusChecker].
- `chatlive` and `Voice_command_node` send action goals to `/skill/llm_app`; the voice node records
  from the microphone and loads a Whisper model [chatlive.py:send_prompt,
  Voice_command_node.py:__init__]. `chatlive` also queries Ollama `/api/version` and `/api/tags`.

## Verification
- Run (not run here): `colcon test --packages-select llm_app`
  (tests in [`../test`](../test): intent classifier, service dispatch, Ollama client, flake8,
  pep257, copyright).
