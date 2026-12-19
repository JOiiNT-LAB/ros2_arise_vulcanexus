<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ARISE_logo-dark_mode.png">
  <source media="(prefers-color-scheme: light)" srcset="images/ARISE_logo-light_mode.png">
  <img alt="ARISE logo" src="images/ARISE_logo-light_mode.png" width="300">
</picture>

# ROS2 Arise Vulcanexus - Multi-Robot Manipulation Platform

## About ARISE

ARISE aims towards making industrial HRI more accessible and cost-effective, in particular in healthcare, intra-logistics and manufacturing sectors. These modules hope to present an integration between FIWARE Orion Context Broker and eProsima Vulcanexus to enable context-aware robotic and industrial applications, alongside ROS4HRI as an open-source ROS standard and a set of ROS packages to facilitate the development of Human-Robot Interaction (HRI) capabilities on robots.

---

**ARISE v2** (branch `arise-v2`): a ROS 2 Jazzy workspace (eProsima Vulcanexus, Gazebo Harmonic,
in Docker) that drives several robotic arms
through **one robot-agnostic control stack**: Cartesian motion through Pinocchio IK, teaching
and replaying pose sequences (relative to the robot base or to an ArUco marker), grippers, RealSense +
ArUco vision, and a natural-language interface on a local LLM. ARISE v1 (ROS 2 Humble) is branch
`main`, tag `v1.0.0`; the two can live side by side ([how](docs/installation.md#v1-and-v2-on-the-same-machine)).

**One launch argument, `robot:=<name>`, selects everything**: simulation or real hardware,
kinematics, frames, gripper. Moving from one arm to another, or from Gazebo to the real robot,
does not touch the code.

## Supported robots

| `robot:=` | Robot | Runs on | Gripper |
|---|---|---|---|
| `fr3` (default) | Franka Research 3 | Gazebo Harmonic, with the real robot's eye-in-hand camera | Franka Hand |
| `fr3_real` | Franka Research 3, physical | driver on a separate real-time PC; this machine runs only the control stack | Franka Hand |

The UR10e (`robot:=ur10e`), QB SoftHand Industry, OnRobot RG2 and Robotiq code is kept, but their
packages are not installed in v2 yet: in v2 only the FR3 is tested. Adding an arm
takes one launch file and one YAML profile ([how](docs/robots-and-simulation.md#adding-a-new-robot)).

## Quick start

Requirements: Linux with Docker, Docker Compose and an X server (details in
[docs/installation.md](docs/installation.md)). **All ROS commands run inside the container.**

```bash
# on the host
git clone -b arise-v2 https://github.com/JOiiNT-LAB/ros2_arise_vulcanexus.git ros2_arise_v2
cd ros2_arise_v2
git submodule update --init --recursive
docker compose --profile jazzy build ros2_jazzy
xhost +local:docker
docker compose --profile jazzy up -d ros2_jazzy
docker exec -it ros2_jazzy_vulcanexus_v3 bash
```

```bash
# in the container, first build (options in ros2_ws/colcon_defaults.yaml, see docs/installation.md)
cd ~/ros2_ws
colcon build
source install_jazzy/setup.bash

# start a simulated arm with the full control stack
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 rviz:=true
```

In a second terminal (`docker exec -it ros2_jazzy_vulcanexus_v3 bash`):

```bash
# move: the pose must be stamped with the robot's base frame, other frames are refused
#   ur10e → base_link    fr3 → fr3_link0    fr3_real → panda_link0
ros2 topic pub --once /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'fr3_link0'}, pose: {position: {x: 0.3, y: 0.0, z: 0.5}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}"

# gripper
ros2 service call /gripper/command arise_arm_interfaces/srv/GripperCommand "{command: 'close'}"

# teach the current pose, then replay everything taught so far
ros2 service call /save_pose arise_arm_interfaces/srv/SavePose "{save_mode: 0, task_name: 'p1', reference_frame: ''}"
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"

# or talk to it
ros2 run arise_llm_app chatlive
```

`ros2 run arise_arm_controller validate_pipeline --base-frame fr3_link0 --pose1 0.3,0.0,0.5 --pose2 0.3,0.0,0.3`
checks the whole move → save → replay chain and prints PASS/FAIL
([tutorial](docs/validation-tutorial.md)). When you stop a launch, check `ros2 node list` is
empty before the next one.

## How it fits together

```
bringup.launch.py robot:=<r>
├── arm_gz_bringup/launch/<r>.launch.py            Gazebo + ros2_control      (sim only)
├── arise_arm_controller  robot_vision_ik_traj_setup.launch.py robot:=<r>   (sim and real)
│     reads config/robots/<r>.yaml + calibration_results/hand_eye_transform_<r>.yaml
│     /target_cartesian_pose → ik_trajectory_node (IK + safety checks) → FollowJointTrajectory
│     /save_pose, /execute_saved_tasks → task saving / executor nodes
│     /gripper/command → gripper_node        aruco_single → TF aruco_marker
└── llm_app, arise_hand_gestures: chat / voice / gestures → intent → the services above
      (on a real robot they are launched on their own)
```

Details: [docs/architecture.md](docs/architecture.md).

## Documentation

| I want to… | Read |
|---|---|
| install, build, understand the container | [docs/installation.md](docs/installation.md) |
| understand the design and the data flow | [docs/architecture.md](docs/architecture.md) |
| launch options, robot profiles, simulation details, add a robot | [docs/robots-and-simulation.md](docs/robots-and-simulation.md) |
| run the real UR10e or FR3 | [docs/real-hardware.md](docs/real-hardware.md) |
| calibrate the camera (hand-eye) | [docs/hand-eye-calibration.md](docs/hand-eye-calibration.md) |
| check everything works, step by step | [docs/validation-tutorial.md](docs/validation-tutorial.md) |
| what was checked for v2 on Jazzy, against v1 | [docs/validation-v2-jazzy.md](docs/validation-v2-jazzy.md) |
| fix a problem | [docs/troubleshooting.md](docs/troubleshooting.md) |
| change code, work with submodules, run tests | [docs/contributing.md](docs/contributing.md) |
| topics, services, parameters of the control stack | [`arise_arm_controller`](ros2_ws/src/arise_arm_controller/README.md) |
| the service definitions | [`arise_arm_interfaces`](ros2_ws/src/arise_arm_controller/arise_arm_interfaces/README.md) |
| control the arm with hand gestures (webcam), teach by hand on the FR3 | [docs/gesture-control.md](docs/gesture-control.md) |
| demos in simulation (cube in Gazebo, electrical cabinet in Isaac Sim): the camera finds the object, teach and replay | [docs/demo-pick-sim.md](docs/demo-pick-sim.md) |
| show ARISE interoperability: Sunrise (Jazzy, unmodified) drives the arm | [demos/sunrise_interop](demos/sunrise_interop/README.md) |
| the natural-language interface | [`arise_llm_app`](ros2_ws/src/arise_llm_app/README.md) |
| the gesture nodes and their mapping file | [`arise_hand_gestures`](ros2_ws/src/arise_hand_gestures/README.md) |
| find objects without markers (SAM 3) | [`arise_object_locator`](ros2_ws/src/arise_object_locator/README.md) |
| camera, chat and STOP in one web page (`enable_web:=true`) | [`arise_operator_web`](ros2_ws/src/arise_operator_web/README.md) |
| the calibration node | [`arise_handeye`](ros2_ws/src/vision/arise_handeye/README.md) |
| why the real FR3 has its own URDF package | [`franka_description_panda_legacy`](ros2_ws/src/robots/franka/franka_description_panda_legacy/README.md) |

## Modules

ARISE is a set of independent modules, one repository each, that talk only through ROS 2 interfaces (topics,
services, actions); this repository integrates them (bringup, simulation, container). Every module builds and starts
on its own, and says what is missing when a module it uses is not running. In this branch (`arise-v2`) each submodule
follows its own `arise-v2` branch; `main` is ARISE v1 (tag `v1.0.0`).

| Module (repository) | What it does | Interface it offers | Starts on its own with |
|---|---|---|---|
| [`arise_arm_controller`](https://github.com/JOiiNT-LAB/arise_arm_controller) | robot-agnostic IK, gripper, teach and replay, geometric pick | `arise_arm_interfaces` services, `/target_cartesian_pose`, `/sequence_state` | `ros2 launch arise_arm_controller robot_vision_ik_traj_setup.launch.py robot:=<robot>` |
| [`arise_llm_app`](https://github.com/JOiiNT-LAB/arise_llm_app) | chat and voice (EN/IT) turned into calls to the skills a robot declares | action `/skill/llm_app` (`arise_llm_app_msgs`) | `ros2 launch arise_llm_app llm_app.launch.py` |
| [`arise_object_locator`](https://github.com/JOiiNT-LAB/arise_object_locator) | finds an object from its description (SAM 3, own container) | service `/locate_object` (`arise_object_locator_msgs`) | `ros2 launch arise_object_locator arise_object_locator.launch.py` |
| [`arise_operator_web`](https://github.com/JOiiNT-LAB/arise_operator_web) | one web page: camera, chat, sequence, STOP | http://127.0.0.1:8080 | `ros2 launch arise_operator_web arise_operator_web.launch.py` |
| [`arise_hand_gestures`](https://github.com/JOiiNT-LAB/arise_hand_gestures) | hand gestures (webcam, or Sunrise) turned into skill commands | client of `/skill/llm_app` | `ros2 launch arise_hand_gestures hand_gestures.launch.py` |
| [`arise_handeye`](https://github.com/JOiiNT-LAB/arise_handeye) (private) | eye-in-hand camera calibration | `/calibration_take_pose`, `/calibrate` | `ros2 run arise_handeye hand_eye_calibration_node` |

## Repository layout

```
├── Dockerfile.jazzy, entrypoint_jazzy.sh          v2 container (see docs/installation.md)
├── Dockerfile, entrypoint.sh                       v1 container (Humble), kept for reference
├── docker-compose.yml                              both: service ros2_jazzy (v2), ros2_humble (v1)
├── docs/                                           project documentation
└── ros2_ws/
    ├── colcon_defaults.yaml         build folders *_jazzy, franka_ros2 packages skipped
    ├── src/
    │   ├── arm_gz_bringup/          per-robot Gazebo bringup + bringup.launch.py
    │   ├── arise_arm_controller/    robot-agnostic control stack                     (submodule)
    │   ├── arise_llm_app/           natural-language interface + arise_llm_app_msgs  (submodule)
    │   ├── arise_object_locator/    objects without markers (SAM 3)                  (submodule)
    │   ├── arise_operator_web/      operator web page                                (submodule)
    │   ├── arise_hand_gestures/     gesture control                                  (submodule)
    │   ├── task_result/             taught sequences (runtime JSON, not a package)
    │   ├── robots/  grippers/  vision/  hri/   drivers and descriptions, mostly third-party
    ├── calibration_results/         hand-eye results, test captures, backups
    └── aruco_gazebo/                ArUco models for Gazebo
```

Code ownership (the URL in `.gitmodules` is the reference):

| | Packages |
|---|---|
| In this repo | `arm_gz_bringup`, `robots/franka/franka_description_panda_legacy` |
| Own submodules (JOiiNT-LAB) | `arise_arm_controller` (packages `arise_arm_controller`, `arise_arm_interfaces`), `arise_llm_app` (packages `arise_llm_app`, `arise_llm_app_msgs`), `arise_object_locator` (with `arise_object_locator_msgs`), `arise_operator_web`, `arise_hand_gestures`, `vision/arise_handeye` |
| Upstream submodules, don't modify | Franka: `franka_description` (2.9.0), `franka_ros2` (v3.6.2) · HRI: `std_skills` (no Jazzy binary) |
| From apt (`ros-jazzy-*`, see `Dockerfile.jazzy`) | UR, OnRobot, Robotiq, RealSense, `aruco_ros`, `hri_msgs`, ros2_control, `gz_ros2_control`, Pinocchio; `libfranka` 0.20.5 from Franka's `.deb` |

The v1 submodules dropped in v2 (`aruco_ros` fork, QB SoftHand, `hri_rviz`, UR and gripper
drivers) are still on `main`.
How to change a submodule: [docs/contributing.md](docs/contributing.md#working-with-submodules).

## Licenses

This project integrates components from multiple sources, each under its own license:
ROS 2 Jazzy (Apache 2.0), Vulcanexus (eProsima), UR drivers (BSD/Apache 2.0),
Franka `franka_ros2`/`libfranka` (Apache 2.0), QB Robotics (proprietary), Robotiq (BSD-2-Clause),
PAL Robotics (Apache 2.0), ros4hri (Apache 2.0).

## Authors and support

Developed by **JOiiNT-LAB**. Main maintainer: **Leandro Pits**.
For problems: [docs/troubleshooting.md](docs/troubleshooting.md), then the package READMEs, then a
GitHub issue or the JOiiNT-LAB team.

---

<img alt="Co-funded by the European Union" src="images/EN_Co_fundedbytheEU_RGB_Monochrome.png" width="250">

Funded by the European Union. Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union or HADEA. Neither the European Union nor the granting authority can be held responsible for them.
