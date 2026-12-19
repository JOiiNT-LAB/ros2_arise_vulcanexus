# Robots and simulation

- [Robot profiles](#robot-profiles)
- [Launching a simulation](#launching-a-simulation)
- [Simulation details per robot](#simulation-details-per-robot)
- [Adding a new robot](#adding-a-new-robot)

## Robot profiles

| | `ur10e` | `fr3` | `fr3_real` |
|---|---|---|---|
| Runs on | Gazebo (or real UR10e) | Gazebo | real FR3, driver on a separate RT PC |
| Entry point | `bringup.launch.py` | `bringup.launch.py` | `robot_vision_ik_traj_setup.launch.py` |
| URDF package | `ur_description` | `franka_description` | `franka_description_panda_legacy` |
| `base_frame` | `base_link` | `fr3_link0` | `panda_link0` |
| `end_effector_frame` | `tool0` | `fr3_link8` (flange) | `panda_link8` (flange) |
| Gripper (`default_gripper_type`) | `robotiq` | `franka_hand` | `franka_hand` (native Move/Grasp actions) |
| Hand-eye TF | `hand_eye_transform_ur10e.yaml` | from the robot model (`hand_eye_tf_from_urdf: true`) | `hand_eye_transform_fr3_real.yaml` |

All profiles use `/joint_trajectory_controller/follow_joint_trajectory`,
`trajectory_duration: 3.0`, `max_joint_speed: 1.0` rad/s and `max_joint_step_rad: 3.14`.
The full list of profile fields and which node reads them is in the
[`arise_arm_controller` README](../ros2_ws/src/arise_arm_controller/README.md#robot-profile-reference).

**FR3: poses are taken at the flange**, not at the fingertips (`panda_hand_tcp` is never
published in the real robot's TF), so a pose is about 10 cm above the fingertip. Sim and real
use the same convention on purpose, so taught poses mean the same thing in both.

## Launching a simulation

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 rviz:=true
```

| Argument | Default | Effect |
|---|---|---|
| `robot` | `ur10e` | selects `arm_gz_bringup/launch/<robot>.launch.py` and `config/robots/<robot>.yaml` |
| `enable_realsense` | `false` | start the RealSense driver (real camera only) |
| `enable_qb` | `false` | start the QB SoftHand Industry driver |
| `enable_llm` | `true` | start `llm_app`, 3 s after the control nodes (simulation only: on a real robot [launch it yourself](real-hardware.md)) |
| `enable_gestures` | `false` | hand gesture control from the webcam `/dev/video0` ([gesture-control.md](gesture-control.md)); needs `enable_llm` |
| `open_chat` | `false` | also open `ros2 run arise_llm_app chatlive` in a `terminator` window after 8 s (needs X11) |
| `rviz` | `false` | RViz with robot, TF and camera image (only `fr3.launch.py` uses it) |
| `marker_id` | `26` | ArUco marker id |
| `marker_size` | `0.15` | ArUco marker side, metres |
| `aruco_image_topic` | `/camera/camera/color/image_raw` | image topic for `aruco_ros` |
| `aruco_camera_info_topic` | `/camera/camera/color/camera_info` | camera-info topic for `aruco_ros` |

The last four are declared by the control-stack launch file and reach it from the command line.
`--show-args` also lists the RealSense driver's own arguments, which pass through the same way.

Before relaunching, make sure the previous run is really gone (`ros2 node list` empty, or
`docker restart ros2_jazzy_vulcanexus_v3`): orphaned nodes keep serving the same services and
fight the new ones.

## Simulation details per robot

### Common
- Both robots use `arm_gz_bringup/worlds/empty_camera.sdf`: the default `empty.sdf` has no
  `Sensors` plugin, so the cameras would never publish. A custom world must include it.
- The Gazebo GUI stays empty unless `IGN_IP`/`GZ_IP=127.0.0.1` (set by `docker-compose.yml`).
- Don't run two simulations at once in the same container.

### UR10e (`ur10e.launch.py`)
- Wraps `ur_simulation_gz`'s `ur_sim_control.launch.py` with
  `arm_gz_bringup/urdf/ur_camera_gripper_gz.urdf.xacro` (arm + camera + gripper) and spawns
  the gripper controller.
- The camera is bridged to `/camera_sensor/realsense_camera/{image_raw,camera_info}`, **not**
  the real RealSense names, so ArUco needs the topics overridden:
  ```bash
  ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e \
    marker_id:=0 marker_size:=0.1778 \
    aruco_image_topic:=/camera_sensor/realsense_camera/image_raw \
    aruco_camera_info_topic:=/camera_sensor/realsense_camera/camera_info
  ```

### FR3 (`fr3.launch.py`)
- The robot model is `arm_gz_bringup/urdf/fr3_camera.gazebo.xacro`: FR3 + Franka Hand + the
  eye-in-hand camera, **placed with the real robot's hand-eye calibration**
  (`hand_eye_transform_fr3_real.yaml`). Recalibrate the real robot and the sim follows. The other
  side of this: in simulation the camera sits exactly where the file says, so the simulation
  cannot reveal a calibration error.
- The camera is bridged to the real RealSense topic names (`/camera/camera/color/...`), so the
  defaults work unchanged.
- `panda_link0` is published as an alias of `fr3_link0`, so absolute poses saved on the real
  robot (`source_frame: panda_link0`) replay in simulation.
- The FR3 sim runs on **sim time**: `fr3.launch.py` bridges `/clock` and the `fr3` profile sets
  `use_sim_time`. The camera images carry Gazebo's clock, and `marker_lock.py` rejects
  detections older than `marker_max_tf_age_s` against the node clock.
- Pick demo (`world:=pick_demo.sdf`): table + cube with an ArUco marker, fake grasp
  (`DetachableJoint` + `sim_grasp`), `goto_cube` to teach poses, marker-relative teach and
  replay. See [demo-pick-sim.md](demo-pick-sim.md).
- The second finger (`fr3_finger_joint2`, a URDF mimic) is driven by a Gazebo
  `JointPositionController` that `sim_grasp` keeps equal to joint1 (added for Fortress, which
  ignored mimic joints; kept on Harmonic).
- Controllers (v2, Gazebo Harmonic): **`position`** command interface
  (`arm_gz_bringup/config/fr3_controllers_gz.yaml`, `gazebo_effort: false`), because Franka's effort
  plugin fails on the apt ros2_control (gravity model). `config/gz_ros_control.yaml` raises
  `position_proportional_gain` to 1.0 so the fingers close before the arm lifts
  ([details](validation-v2-jazzy.md#what-changed-to-get-here)). `fr3.launch.py` spawns
  `joint_trajectory_controller` itself.
- `fr3_camera.launch.py` is a shortcut for `fr3.launch.py rviz:=true` (Gazebo only, no control stack).

## Adding a new robot

1. **Description**: a package with the URDF/xacro of the arm (a submodule under
   `robots/<vendor>/`, or a local package).
2. **Simulation**: `arm_gz_bringup/launch/<robot>.launch.py` that starts Gazebo with
   `empty_camera.sdf`, spawns the robot, its `joint_state_broadcaster` and a
   `joint_trajectory_controller`, and bridges the camera. Start from `ur10e.launch.py` or
   `fr3.launch.py`, and expect driver-specific quirks like the FR3 ones above.
3. **Profile**: `arise_arm_controller/config/robots/<robot>.yaml`, copied from the closest
   existing one. Check `base_frame`, `end_effector_frame`, `joint_names` and
   `action_server_name` against the live robot (`ros2 run tf2_ros tf2_echo <base> <ee>`,
   `ros2 action list`), and set `max_joint_speed`/`max_joint_step_rad` for the arm.
4. **Hand-eye**: a `hand_eye_transform_<robot>.yaml`, or `hand_eye_tf_from_urdf: true` if the
   camera is in the robot model. Without one of the two the launch aborts.
5. Rebuild `arm_gz_bringup` and `arise_arm_controller`, then
   `ros2 launch arm_gz_bringup bringup.launch.py robot:=<robot>`.
6. Run the [validation tutorial](validation-tutorial.md) with poses reachable by the new arm.

No node code changes are needed. If you find you need one, the profile is missing a field: add
the field (with a default that keeps the existing robots unchanged) rather than a robot branch.
