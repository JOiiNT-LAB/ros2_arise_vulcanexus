# ros2_ws/src Blueprint

## System Overview
First-party ROS 2 packages of the `ros2_arise_vulcanexus` workspace: a robot-agnostic arm control stack (`arise_arm_controller`) driven by a natural-language skill (`llm_app`), by hand gestures (`arise_hand_gestures`) or by the CLI; a simulation bringup for the FR3 and UR10e (`arm_gz_bringup`); and hand-eye calibration (`vision/arise_handeye`). Shared interfaces live in `arise_arm_interfaces` and `arise_llm_app_msgs`.

Only these packages are documented here. Out of scope (vendored or data, not documented or linked): `vision/realsense-ros`, `vision/aruco_ros`, `robots/`, `grippers/`, `hri/`, `task_result/`.

```mermaid
flowchart LR
    User[Typed / spoken text] --> chatlive[llm_app chatlive / Voice_command_node]
    chatlive -- "action /skill/llm_app (LlmApp)" --> skill[llm_app skill_impl]
    gestures[arise_hand_gestures gesture_commander] -- "action /skill/llm_app" --> skill
    skill -- "services /save_pose /gripper/command /execute_saved_tasks ..." --> gac[arise_arm_controller]
    gac -- "/target_cartesian_pose -> IK -> FollowJointTrajectory" --> sim[arm_gz_bringup: Gazebo / Isaac Sim, or real driver]
    goto[arm_gz_bringup goto_cube] -- "/target_cartesian_pose" --> gac
    hec[vision/arise_handeye] -. "calibration YAML (installed by install_hand_eye)" .-> gac
```

Every edge is taken from the child contracts: the action `/skill/llm_app` [arise_llm_app_msgs/README.md], the services called by `llm_app` [arise_llm_app/arise_llm_app/README.md], `gesture_commander` as an action client [arise_hand_gestures/README.md], `/target_cartesian_pose` published by `goto_cube` and by the executor [arm_gz_bringup/scripts/README.md, arise_arm_controller/arise_arm_controller/README.md], and the dashed edge, which is a manual step: the node's YAML is not read automatically [vision/arise_handeye/README.md].

## Subdirectories & System Boundaries
- arm_gz_bringup: [./arm_gz_bringup/README.md](./arm_gz_bringup/README.md) - simulation bringup (`bringup.launch.py robot:=`), worlds, URDF, `sim_grasp`, `goto_cube`. Children: [launch](./arm_gz_bringup/launch/README.md), [scripts](./arm_gz_bringup/scripts/README.md).
- arise_arm_controller: [./arise_arm_controller/README.md](./arise_arm_controller/README.md) - IK, FK, gripper service, task teaching/replay, hand-eye tools, one YAML profile per robot. Children: [Python package](./arise_arm_controller/arise_arm_controller/arise_arm_controller/README.md), [hand_eye](./arise_arm_controller/arise_arm_controller/arise_arm_controller/hand_eye/README.md), [launch](./arise_arm_controller/arise_arm_controller/launch/README.md).
- arise_arm_interfaces: [./arise_arm_controller/arise_arm_interfaces/README.md](./arise_arm_controller/arise_arm_interfaces/README.md) - in the `arise_arm_controller` submodule, the `GripperCommand` and `SavePose` services.
- arise_hand_gestures: [./arise_hand_gestures/README.md](./arise_hand_gestures/README.md) - `hand_gesture_detector` (MediaPipe) and `gesture_commander` (gestures to `llm_app` intents).
- arise_llm_app: [./arise_llm_app/README.md](./arise_llm_app/README.md) - git submodule; lifecycle skill `/skill/llm_app`, Ollama/rule intent classification, chat and voice clients. Children: [arise_llm_app](./arise_llm_app/arise_llm_app/arise_llm_app/README.md), [launch](./arise_llm_app/arise_llm_app/launch/README.md).
- arise_llm_app_msgs: [./arise_llm_app/arise_llm_app_msgs/README.md](./arise_llm_app/arise_llm_app_msgs/README.md) - the `LlmApp` action definition.
- arise_object_locator: [./arise_object_locator/README.md](./arise_object_locator/README.md) - git submodule; `/locate_object` finds an object from its description (SAM 3 in its own container), with `arise_object_locator_msgs`.
- arise_operator_web: [./arise_operator_web/README.md](./arise_operator_web/README.md) - git submodule; one web page (camera, chat, sequence, STOP) on http://127.0.0.1:8080.
- vision: [./vision/README.md](./vision/README.md) - groups [arise_handeye](./vision/arise_handeye/README.md) (hand-eye calibration node; node details in [arise_handeye](./vision/arise_handeye/arise_handeye/README.md)).

## Global Invariants
- Robot-specific data lives in `arise_arm_controller/config/robots/<robot>.yaml`; adding a robot `X` to the simulation needs that profile and `arm_gz_bringup/launch/X.launch.py` [arm_gz_bringup/launch/README.md].
- Commands from chat, voice and gestures are refused by `/gripper/command` while `/sequence_running` is true [arise_arm_controller/arise_arm_controller/README.md].
- The service and action contracts are shared: changing `GripperCommand`, `SavePose` or `LlmApp` breaks both server and clients [arise_arm_interfaces/README.md, arise_llm_app_msgs/README.md].
- Gripper `position` is a logical value in [0, 1] with `open` = 1.0 and `close` = 0.0 for every gripper type [arise_arm_controller/arise_arm_controller/gripper_manager.py:_resolve_position].
- Known documented defects: `arm_gz_bringup` and `arise_handeye` `package.xml` leave license/dependency gaps [arm_gz_bringup/README.md, vision/arise_handeye/README.md].

## Global Side Effects
- The taught sequence is stored in `~/ros2_ws/src/task_result/robot_poses_ws.json` (backups on clear) [arise_arm_controller/arise_arm_controller/README.md].
- Hand-eye results are written under `~/ros2_ws/calibration_results/` [vision/arise_handeye/arise_handeye/README.md, arise_arm_controller/arise_arm_controller/hand_eye/README.md].
- Simulation launches Gazebo/bridges and optionally RViz and terminator; `llm_app` talks to Ollama at `localhost:11434` [arm_gz_bringup/launch/README.md, arise_llm_app/arise_llm_app/arise_llm_app/README.md].
- Arm and gripper motion is commanded through `/target_cartesian_pose` and the gripper controllers [arise_arm_controller/arise_arm_controller/README.md].

## System Verification
- Not run here. `colcon test --packages-select arm_gz_bringup arise_arm_controller arise_arm_interfaces arise_hand_gestures arise_llm_app arise_llm_app_msgs arise_handeye`
