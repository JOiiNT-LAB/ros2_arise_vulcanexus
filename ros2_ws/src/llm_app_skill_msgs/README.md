# llm_app_skill_msgs

## Overview

Action definition for the `llm_app` skill: the ROS 2 interface through which front-ends (typed or spoken commands, `hand_gestures`) send arm and gripper commands to the skill, following the `std_skills` skill standard. This package holds the interface only; the skill implementation lives elsewhere in the workspace.

## Interface

- `llm_app_skill_msgs/action/LlmApp` [`action/LlmApp.action`]:
  - Goal: `std_skills/Meta meta`, `string skill_data`. `skill_data` is either a natural-language command or a JSON intent such as `{"intent": "save_pose", "save_mode": 0}` dispatched as is.
  - Result: `std_skills/Result result`, `string value`.
  - Feedback: `std_skills/Feedback feedback`.
- The skill manifest (description, `skill_data` documentation) is declared in `package.xml`.
- Used by [`hand_gestures`](../hand_gestures/README.md) (`gesture_commander` is an action client on `/skill/llm_app`).

## Invariants

- `meta`, `result` and `feedback` are reserved by the skill standard and must always be present [`action/LlmApp.action`].
- Dependencies are `std_skills` and `action_msgs`; the generator is run with `DEPENDENCIES action_msgs std_skills` [`CMakeLists.txt`, `package.xml`].
- The manifest in `package.xml` must be updated when the action fields change.
- The result's `error_code` is `ROS_EOTHER` when a command failed, per the manifest description in `package.xml`.

## Side Effects

- None at runtime: the package only generates interface code at build time.

## Verification

- Run: `colcon build --packages-select llm_app_skill_msgs` (`colcon test --packages-select llm_app_skill_msgs` runs the `ament_lint_auto` linters).
