# Architecture

How the pieces fit together. For the interface of each node (topics, services, parameters)
see the package READMEs linked below; this page explains the design and the data flow.

- [One argument selects the robot](#one-argument-selects-the-robot)
- [Launch tree](#launch-tree)
- [Motion pipeline](#motion-pipeline)
- [Teaching and replaying tasks](#teaching-and-replaying-tasks)
- [Camera and hand-eye TF](#camera-and-hand-eye-tf)
- [Natural-language layer](#natural-language-layer)
- [Package dependencies](#package-dependencies)

## One argument selects the robot

The workspace drives several arms with **one robot-agnostic control stack**. `robot:=<name>`
selects two files that share the same name:

| File | Owns |
|---|---|
| `arm_gz_bringup/launch/<robot>.launch.py` | the simulated robot: Gazebo world, robot model, `ros2_control` controllers, camera bridge |
| `generic_arm_controller/config/robots/<robot>.yaml` | the **profile**: URDF/xacro to load, base and end-effector frames, joint names, trajectory action server, IK tuning, safety limits, gripper type, marker-lock parameters |

The same profile YAML is passed to every control node; each node reads only the parameters it
declares. No node has per-robot branches: adding a robot means adding these two files
(see [robots-and-simulation.md](robots-and-simulation.md#adding-a-new-robot)).

Real robots have a profile but no Gazebo launch file: their driver runs separately and only the
control stack is started (see [real-hardware.md](real-hardware.md)).

## Launch tree

```
arm_gz_bringup/bringup.launch.py robot:=<r>              (simulation entry point)
├── arm_gz_bringup/<r>.launch.py                         Gazebo + ros2_control + camera bridge
├── [enable_llm]       llm_app                           (3 s later; on a real robot launched on its own)
├── [enable_gestures]  arise_hand_gestures                     (same): v4l2_camera, hand_gesture_detector, gesture_commander
└── generic_arm_controller/robot_vision_ik_traj_setup.launch.py robot:=<r>
    │                                                    (real-hardware entry point: launched directly)
    ├── static TF: hand_eye_transform_<r>.yaml           (skipped if the profile has hand_eye_tf_from_urdf)
    ├── fk_node, ik_trajectory_node, gripper_node
    ├── task_saving_node_complete, task_executor_node_complete
    ├── aruco_ros 'single' → TF aruco_marker
    ├── [enable_realsense] realsense2_camera rs_launch.py
    └── [enable_qb]        qb_softhand_industry_driver
```

## Motion pipeline

```
/target_cartesian_pose (PoseStamped, frame = profile base_frame)
        │
        ▼
ik_trajectory_node ── Pinocchio IK on the URDF/xacro named in the profile
        │   refuses (no goal sent) → /ik_action_result = false + /ik_action_result_reason:
        │     · frame_id ≠ base_frame          · NaN/inf in the pose
        │     · a joint would move more than max_joint_step_rad
        │   stretches the 2-point trajectory so no joint exceeds max_joint_speed
        ▼
FollowJointTrajectory goal on action_server_name ──► joint_trajectory_controller (sim or real)

/joint_states ──► fk_node ──► /fk_pose (end-effector pose in base_frame)
```

`ik_trajectory_node` does no TF lookup: the target is always read as coordinates in
`base_frame`. That is why a pose stamped in another frame is refused instead of being silently
misread. The safety logic is pure Python in `generic_arm_controller/ik_safety.py` and is unit-tested.

## Teaching and replaying tasks

`task_saving_node_complete` records the current end-effector pose (from TF) on `/save_pose`,
and gripper actions on `/save_gripper_action`, appending them in order to
`ros2_ws/src/task_result/robot_poses_ws.json`. `task_executor_node_complete` replays the list on
`/execute_saved_tasks` by publishing each waypoint on `/target_cartesian_pose` and waiting for
`/ik_action_result`.

Two save modes decide what a waypoint is relative to:

| `save_mode` | Stored relative to | Use when |
|---|---|---|
| 0 | the robot base | fixed positions (home, drop-off) |
| 1 | the ArUco marker (`reference_frame: aruco_marker`) | pick a marked object wherever it is |

There is no camera-relative mode: the camera is mounted on the arm, so the end effector is
always at the same offset from it and such a pose would carry no information.

For mode 1 the marker pose relative to the base is measured **once per sequence** and reused
for every waypoint (`marker_lock.py`, `marker_lock_mode: once`): the marker may leave the camera
view during the approach. Detections that are too close to the camera or too old are discarded.
Details and parameters: [`generic_arm_controller` README](../ros2_ws/src/arise_arm_controller/README.md).

## Camera and hand-eye TF

The camera is mounted on the arm (eye-in-hand). The transform flange → camera comes from a
hand-eye calibration, stored per robot in
`generic_arm_controller/calibration_results/hand_eye_transform_<robot>.yaml` and published as a
static TF at launch. **If that file is missing for the selected robot the launch aborts**
(`FileNotFoundError`), unless the profile sets `hand_eye_tf_from_urdf: true`: the FR3
simulation, where the camera is part of the robot model and placed by the real robot's file.
Full workflow: [hand-eye-calibration.md](hand-eye-calibration.md).

## Natural-language layer

```
chatlive (typed)  ─┐
Voice_command_node ┼─► action /skill/llm_app ─► skill_impl (lifecycle skill, launch_pal/std_skills)
  (Whisper STT)    │          │
gesture_commander ─┘          ├─ JSON intent (gestures): used as is
  (arise_hand_gestures)             ├─ intent_classifier: deterministic EN/IT keywords
                              ├─ fallback: ollama_client → local Gemma 4 12B (Ollama)
                              └─ service_dispatch: JSON intent → controller service
```

The commands are the skills the robot's packages declare: for this stack save pose, save gripper
action, gripper, execute tasks, clear poses, re-lock marker, teach mode and stop, in the `package.xml` of
`generic_arm_interfaces`. Only `system_status` is built into `llm_app`. There is **no** "go to x, y, z" intent: Cartesian
moves only go through `/target_cartesian_pose`. Details:
[`llm_app` README](../ros2_ws/src/arise_llm_app/arise_llm_app/README.md); how another robot connects:
[the contract](../ros2_ws/src/arise_llm_app/README.md#the-contract).

Hand gestures ([gesture-control.md](gesture-control.md)) are another front-end of the same skill:
`hand_gesture_detector` publishes ros4hri `hri_msgs/Gesture` from a camera, and
`gesture_commander` turns gesture events into JSON intents, with arm-and-confirm for the ones
that move the arm.

## Package dependencies

```
generic_arm_interfaces  (srv: SavePose, GripperCommand + the skill declarations)
   ▲                ┊
   │ server         ┊ read at run time, like those of any other robot
generic_arm_controller   llm_app ◄── arise_hand_gestures   (action /skill/llm_app, arise_llm_app_msgs)
   ▲                        ▲              ▲
   └────────────────────────┴──────────────┴── arm_gz_bringup starts all three (simulation)
```

`generic_arm_controller` and `llm_app` do not depend on each other: each builds and starts alone.
`llm_app` depends on no robot package; it finds the skills of the installed ones.
