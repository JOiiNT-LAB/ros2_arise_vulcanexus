# scripts

## Overview
Two ROS 2 Python executables installed by the package for the FR3 pick demo: `sim_grasp` (second finger mirror and fake grasp in Gazebo) and `goto_cube` (CLI that stands in for the operator guiding the arm by hand, in Gazebo or Isaac Sim).

## Interface
- `sim_grasp.py` (installed as `ros2 run arm_gz_bringup sim_grasp`) [CMakeLists.txt:install(PROGRAMS)]:
  - `SimGrasp(Node)` node `sim_grasp` [sim_grasp.py:SimGrasp].
  - Parameters: `finger_joint` (`fr3_finger_joint1`), `closed_below_m` (0.035), `max_distance_m` (0.04), `base_frame` (`fr3_link0`), `tcp_frame` (`fr3_hand_tcp`), `model_poses_topic` (`/sim/model_poses`), `cube_model` (`grasp_cube`) [sim_grasp.py:SimGrasp.__init__].
  - Subscribes: `/joint_states` (JointState), `model_poses_topic` (TFMessage); TF lookup `base_frame` -> `tcp_frame`.
  - Publishes: `/fr3/grasp/attach` and `/fr3/grasp/detach` (Empty), `/fr3/finger_joint2/cmd_pos` (Float64).
- `goto_cube.py` (installed as `ros2 run arm_gz_bringup goto_cube`) [CMakeLists.txt:install(PROGRAMS)]:
  - `flange_target(cube_pos, cube_q, height, dx, dy, table, zone, module)` returns the flange position and quaternion that put the TCP `height` above the object [goto_cube.py:flange_target].
  - `GotoCube(Node)` node `goto_cube` [goto_cube.py:GotoCube]; `move_cube(x, y, yaw_deg, name)` teleports an object [goto_cube.py:move_cube].
  - CLI flags: `--height`, `--dx`, `--dy`, `--table`, `--zone`, `--object`, `--to`, `--move-cube X Y`, `--yaw`, `--timeout`; unknown args go to rclpy [goto_cube.py:main].
  - Subscribes: `/sim/model_poses` (TFMessage), `/ik_action_result` (Bool), `/ik_action_result_reason` (String). Publishes: `/target_cartesian_pose` (PoseStamped, frame `fr3_link0`), `/sim/set_model_poses` (TFMessage, with `--move-cube`).
  - Exit code 0 on "Arrived" or a successful move, 1 on missing pose, timeout, refusal or failed move [goto_cube.py:main].

## Invariants
- `/sim/model_poses` transforms are keyed by `child_frame_id` = model name, in the world frame, which equals `fr3_link0` [goto_cube.py:BASE_FRAME, sim_grasp.py:base_frame].
- `TCP_OFFSET_M = 0.1034`: the flange target is always that far above the requested TCP position; the hand points down (`DOWN_Q`) [goto_cube.py:TCP_OFFSET_M, DOWN_Q].
- Yaw is reduced modulo 90 deg for the cube and 180 deg for any other object (module), then a module is rotated a further 90 deg [goto_cube.py:flange_target].
- Any `--object` other than `grasp_cube` is treated as a DIN module (`module=True`) [goto_cube.py:main].
- `--move-cube` on `grasp_cube` pins z to `TABLE_CUBE_Z` (0.231); on other objects it keeps the z read from `/sim/model_poses` [goto_cube.py:_move_cube_isaac].
- The Gazebo `set_pose` fallback exists only for `grasp_cube` in world `pick_demo` [goto_cube.py:move_cube].
- `sim_grasp` attaches only on the open-to-closed transition (`fr3_finger_joint1 < closed_below_m`) with TCP within `max_distance_m` of the cube, and detaches only when reopening while attached [sim_grasp.py:SimGrasp._on_joints].
- `sim_grasp` stays idle for grasping until a `grasp_cube` pose arrives; it then sends detach 4 times at 0.5 s intervals to undo the plugin's attach at simulation start [sim_grasp.py:SimGrasp._startup_detach].
- `sim_grasp` does not wait on TF (`Time()` with no timeout) so it does not block its single thread [sim_grasp.py:SimGrasp._tcp_distance].

## Side Effects
- `sim_grasp` mirrors `fr3_finger_joint1` to `/fr3/finger_joint2/cmd_pos` on every `/joint_states` message that contains `finger_joint` in its joint names [sim_grasp.py:SimGrasp._on_joints].
- `sim_grasp` publishes attach/detach commands that fix or release the cube on the hand in Gazebo [sim_grasp.py:SimGrasp].
- `goto_cube` publishes a Cartesian target that the IK stack executes, moving the arm [goto_cube.py:main].
- `goto_cube --move-cube` publishes `/sim/set_model_poses` (Isaac Sim), sleeping 0.5 s before shutdown, or else runs `ign service /world/pick_demo/set_pose` as a subprocess [goto_cube.py:_move_cube_isaac, move_cube].
- Prints status to stdout and calls `sys.exit` on failure paths [goto_cube.py:main].

## Verification
- Not run here. Lint through ament: `colcon test --packages-select arm_gz_bringup` (`ament_lint_auto` [package.xml:test_depend]).
