# launch

## Overview
Launch files that bring up one arm in simulation. `bringup.launch.py` is the single entry point: it selects a robot with `robot:=` and includes both the simulator launch of this package (`<robot>.launch.py`) and the control stack from `generic_arm_controller`.

## Interface
- `bringup.launch.py`: `generate_launch_description()` [bringup.launch.py:generate_launch_description].
  - Arguments: `robot` (default `ur10e`), `enable_realsense` (false), `enable_qb` (false), `enable_llm` (true), `enable_gestures` (false), `open_chat` (false), `rviz` (false), `world` (`empty_camera.sdf`), `simulator` (`gazebo`; `isaac` for fr3).
  - Includes `launch/<robot>.launch.py` with `rviz`, `world`, `simulator`, and `generic_arm_controller/launch/robot_vision_ik_traj_setup.launch.py` with `robot`, `enable_realsense` and `enable_qb`. Then, after 3 s, `arise_llm_app/launch/llm_app.launch.py` (`enable_llm`) and `arise_hand_gestures/launch/hand_gestures.launch.py` (`enable_gestures`). Note that `rviz`, `world` and `simulator` are fr3-only: `ur10e.launch.py` declares none of them and hardcodes `worlds/empty_camera.sdf` via `world_file` [bringup.launch.py:50-69, ur10e.launch.py:13,20].
  - With `open_chat:=true`, runs `terminator -x bash -c "... ros2 run arise_llm_app chatlive"` after an 8 s `TimerAction`.
- `fr3.launch.py`: `generate_launch_description()` [fr3.launch.py:generate_launch_description].
  - Arguments: `gz_gui` (true), `rviz` (false), `world` (`empty_camera.sdf`), `simulator` (`gazebo` | `isaac`).
  - Helpers: `_world_file` (name in `worlds/` or full path), `_gazebo` (runs `ign gazebo <world> -r [-s] --force-version 6`), `_robot_state_publisher` (processes `urdf/fr3_camera.gazebo.xacro`).
  - Starts: Gazebo, `robot_state_publisher`, `ros_gz_sim create`, controller spawners (`joint_state_broadcaster`, `joint_trajectory_controller`, `franka_gripper`), `camera_bridge`, `sim_bridge`, `sim_grasp`, `panda_link0_alias`, optional `rviz2`.
- `fr3_camera.launch.py`: includes `fr3.launch.py` with `rviz:=true` [fr3_camera.launch.py:generate_launch_description].
- `ur10e.launch.py`: argument `ur_type` (`ur10e`); includes `ur_simulation_gz/launch/ur_sim_control.launch.py` with `arm_gz_bringup` description/config and `worlds/empty_camera.sdf`; spawns `robotiq_gripper_controller` after 8 s and a camera bridge [ur10e.launch.py:generate_launch_description].
- Scripts: see [../scripts/README.md](../scripts/README.md).

## Invariants
- `robot:=X` requires both `launch/X.launch.py` here and `generic_arm_controller/config/robots/X.yaml` [bringup.launch.py:generate_launch_description].
- Gazebo-only actions (`gazebo`, `spawn`, spawner chain, `camera_bridge`, `sim_bridge`, `sim_grasp`) run only when `simulator` equals `gazebo`; with `isaac` Isaac Sim provides them [fr3.launch.py:gazebo_only].
- FR3 nodes use `use_sim_time: True`, and `/clock` is bridged from Gazebo [fr3.launch.py:sim_bridge, sim_grasp].
- Camera images are remapped to `/camera/camera/color/image_raw` and `/camera/camera/color/camera_info`; the UR10e ones to `/camera_sensor/realsense_camera/*` [fr3.launch.py:camera_bridge, ur10e.launch.py:camera_bridge].
- `/sim/model_poses` comes from `/world/pick_demo/dynamic_pose/info`; only `pick_demo.sdf` publishes it [fr3.launch.py:sim_bridge].
- Gazebo is started directly (no shell) so SIGINT stops it; no `pkill` is used [fr3.launch.py:_gazebo].
- `fr3_link0` is aliased as `panda_link0` by a static transform [fr3.launch.py:base_alias].
- The world must load the Sensors system (`empty_camera.sdf` or `pick_demo.sdf`), or the camera never renders [ur10e.launch.py, fr3.launch.py:world_arg].
- Gazebo GUI needs `IGN_IP=127.0.0.1` in the container [fr3.launch.py:generate_launch_description docstring].

## Side Effects
- Spawns Gazebo, controller spawners, bridges and nodes; may open RViz (`rviz:=true`) and a terminator window (`open_chat:=true`; needs X11) [fr3.launch.py, bringup.launch.py].
- Sets `os.environ['GZ_SIM_RESOURCE_PATH']` at launch-description generation time [fr3.launch.py:generate_launch_description].
- Passes `GZ_SIM_*`/`IGN_GAZEBO_*` plugin and resource paths to Gazebo, built from `ros_gz_sim`'s `GazeboRosPaths` (loads its `gz_sim.launch.py` module) [fr3.launch.py:_gazebo].

## Verification
- Not run here. Lint through ament: `colcon test --packages-select arm_gz_bringup`.
- Manual: `ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_llm:=false`.
