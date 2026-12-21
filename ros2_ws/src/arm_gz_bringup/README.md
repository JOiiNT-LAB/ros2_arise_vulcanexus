# arm_gz_bringup Blueprint

## System Overview
ROS 2 `ament_cmake` package that brings up a robot arm (FR3 or UR10e) in Gazebo Sim, or the FR3 against Isaac Sim, together with the `arise_arm_controller` control stack. It ships launch files, a controller config per robot, an FR3 xacro with an eye-in-hand camera and fake-grasp plugin, a UR camera/gripper xacro, worlds (`empty_camera.sdf`, `pick_demo.sdf`), a `grasp_cube` model with an ArUco texture, an RViz config, and two helper executables [CMakeLists.txt:install]. The package is `arm_gz_bringup` version 0.0.0 [package.xml].

Non-code resources installed to `share/arm_gz_bringup`: `urdf/`, `config/` (`fr3_controllers_gz.yaml`, `ur_controllers_gz.yaml`), `worlds/`, `rviz/`, `models/` [CMakeLists.txt:install(DIRECTORY)].

## Subdirectories & System Boundaries
- launch: [./launch/README.md](./launch/README.md) - `bringup.launch.py` (entry point, `robot:=`), `fr3.launch.py`, `fr3_camera.launch.py`, `ur10e.launch.py`.
- scripts: [./scripts/README.md](./scripts/README.md) - `sim_grasp` (finger mirror, fake grasp) and `goto_cube` (move the arm to an object / move an object).

## Global Invariants
- Executables are installed to `lib/arm_gz_bringup` as `sim_grasp` and `goto_cube` (renamed, no `.py`) [CMakeLists.txt:install(PROGRAMS)].
- Runtime dependencies declared: `rclpy`, `geometry_msgs`, `sensor_msgs`, `std_msgs`, `tf2_msgs`, `tf2_ros`, `ros_gz_bridge` [package.xml]. Launch files additionally use `ros_gz_sim`, `franka_description`, `franka_gazebo_bringup`, `ur_simulation_gz`, `arise_arm_controller`, `xacro`, `controller_manager` (`fr3.launch.py:128`), `robot_state_publisher` (`fr3.launch.py:70`), `rviz2` (`fr3.launch.py:214`) and `ament_index_python`, which are not declared in `package.xml`.
- `package.xml` license is Apache-2.0 (the repository's `LICENSE`); the maintainer email is a placeholder [package.xml].
- The world frame of `pick_demo.sdf` equals `fr3_link0`; model poses travel on `/sim/model_poses` [scripts/goto_cube.py:BASE_FRAME].
- Adding a robot `X` needs `launch/X.launch.py` and `arise_arm_controller/config/robots/X.yaml` [launch/bringup.launch.py].

## Global Side Effects
- Launches Gazebo Harmonic (`gz sim`), ros2_control controller spawners, `ros_gz_bridge` bridges, optional RViz and terminator [launch/fr3.launch.py, launch/bringup.launch.py].
- Publishes arm targets on `/target_cartesian_pose` and attach/detach commands on `/fr3/grasp/{attach,detach}` [scripts/].
- May teleport objects via `/sim/set_model_poses` (Isaac) or `gz service set_pose` (Gazebo) [scripts/goto_cube.py:move_cube].

## System Verification
- Not run here. `colcon test --packages-select arm_gz_bringup` (ament lint via `ament_lint_auto` [CMakeLists.txt:BUILD_TESTING]).
