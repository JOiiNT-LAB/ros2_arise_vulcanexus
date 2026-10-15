<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ARISE_logo-dark_mode.png">
  <source media="(prefers-color-scheme: light)" srcset="images/ARISE_logo-light_mode.png">
  <img alt="ARISE logo" src="images/ARISE_logo-light_mode.png" width="300">
</picture>

# ROS2 Arise Vulcanexus - Multi-Robot Manipulation Platform

## 🌍 About ARISE

ARISE aims towards making industrial HRI more accessible and cost-effective, in particular in healthcare, intra-logistics and manufacturing sectors. These modules hope to present an integration between FIWARE Orion Context Broker and eProsima Vulcanexus to enable context-aware robotic and industrial applications, alongside ROS4HRI as an open-source ROS standard and a set of ROS packages to facilitate the development of Human-Robot Interaction (HRI) capabilities on robots.

---

A comprehensive development environment for programming and controlling **multiple robotic arms** — currently **Universal Robots UR10e** and **Franka Research 3 (FR3)** — through a single, shared control stack. Robots can be equipped with **QB Softhand Industry**, **OnRobot**, or **Robotiq** grippers, and integrate artificial vision via **RealSense + ArUco** and human-robot interaction (HRI) systems, all drivable through natural language via an **LLM interface**.

Based on **ROS2 Humble** with **Vulcanexus** (eProsima) and containerized with **Docker** to ensure reproducibility and environment isolation.

The whole point of this repository is to let you go from **one robot to another** (or from **simulation to real hardware**) by changing a single launch argument, instead of maintaining a separate stack per robot. See [Multi-Robot Usage Guide](#-multi-robot-usage-guide) below — that is the core of this README.

---

## 🎯 Key Features

- **Multi-Robot Ready**: same control stack for **UR10e** and **Franka FR3**, selected with one `robot:=` argument — see [Multi-Robot Usage Guide](#-multi-robot-usage-guide)
- **Generic Arm Control**: robot-agnostic IK/FK, trajectory execution and task system (`generic_arm_controller`), driven by per-robot YAML profiles
- **Gazebo Bringup per Robot**: `arm_gz_bringup` provides one Gazebo simulation entry point per robot (camera, controllers, world)
- **Grasping**: QB Softhand Industry, OnRobot Gripper, Robotiq (RG2/RG6/2F)
- **Vision**: RealSense D435 with ArUco marker detection for dynamic picking
- **Simulation**: Gazebo (Ignition/GZ) for virtual environment testing, real robot drivers for hardware
- **Task System**: save/replay Cartesian pose sequences (absolute, camera-relative, ArUco-relative)
- **LLM Interface**: control the robot with natural-language commands (`llm_app`)
- **HRI**: Human-Robot Interaction support (ros4hri stack) — `llm_app` itself is built as a PAL Robotics skill (RPK, lifecycle-managed) on top of this stack (`std_skills`/`launch_pal`), see [LLM Natural-Language Interface](#llm-natural-language-interface) below
- **Docker**: Containerized environment with NVIDIA GPU support and real-time tuning (needed for Franka FCI)

---

## 🤖 Supported Robots

| Robot | Profile key | Description package | Real hardware | Status |
|-------|-------------|---------------------|----------------|--------|
| Universal Robots UR10e | `robot:=ur10e` | `ur_description` | `ur_robot_driver` (`ur_control.launch.py`) — submodule not checked out by default | ✅ Sim + Real |
| Franka Research 3 (FR3) | `robot:=fr3` | `franka_description` | `franka_ros2`/`libfranka` (needs FCI + PREEMPT_RT) | ✅ Sim, ⚠️ Real (RT kernel required) |

Adding a new arm only requires a new profile + launch file pair — no changes to the control logic. See [Adding a New Robot](#adding-a-new-robot) below.

---

## 📋 Prerequisites

### Operating System
- Linux (Ubuntu 22.04 recommended - Humble default)
- macOS or Windows with WSL2 (limited support)

### Required Software
- **Docker** 20.10+
- **Docker Compose** 2.0+
- **NVIDIA Docker Runtime** (optional, for GPU)

### Recommended Hardware
- Multi-core CPU (4+ cores)
- RAM: 8GB minimum, 16GB recommended
- NVIDIA GPU (optional for acceleration)

### Real Hardware — Franka FR3 (FCI)
Real Franka control needs more than the container: `libfranka`'s real-time control loop times out over UDP without it.
- The **host** kernel must be **PREEMPT_RT** patched (`cap_add: SYS_NICE, IPC_LOCK` and `ulimits: rtprio` in `docker-compose.yml` are necessary but not sufficient on their own).
- The robot is reached on its **dedicated FCI network** (default `franka_bringup` robot IP: `172.16.0.3`).

### Graphical Dependencies (Linux)
```bash
# For X11 visualization (RViz, Gazebo)
xhost +local:docker
```

---

## 🚀 Quick Start Installation

### 1. Clone the Repository
```bash
git clone https://github.com/JOiiNT-LAB/ros2_arise_vulcanexus.git
cd ros2_arise_vulcanexus
```

### 2. Initialize Submodules
```bash
git submodule update --init --recursive
```

### 3. Build Docker Image
```bash
docker compose build
```

### 4. Start the Container
```bash
xhost +local:docker
docker compose up -d
```

### 5. Access the Container
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
```

---

## 📦 ROS2 Workspace Compilation

Once inside the container:

```bash
# Setup ROS2 environment
source /opt/ros/humble/setup.bash
cd ~/ros2_ws

# Clean previous builds (if needed)
rm -rf build/ install/ log/

# Compile with colcon
colcon build --symlink-install

# Source compiled packages
source install/setup.bash
```

### Common Build Options
```bash
# Selective build (specific package)
colcon build --packages-select <package_name>

# Parallel build (faster)
colcon build --parallel-workers <number>

# Detailed output
colcon build --event-handlers console_direct+

# Skip packages
colcon build --packages-ignore <package_name>
```

---

## 🐳 Docker Compose Configuration

The container is built from image `ros2_arise:v2`, container name `ros2_humble_vulcanexus_v2`, running with `privileged: true`, `network_mode: host`, `ipc: host` (avoids FastDDS shared-memory crashes) and `pid: host`. It also carries real-time tuning (`ulimits.rtprio`, `cap_add: SYS_NICE, IPC_LOCK`, `seccomp:unconfined`) required for **Franka FCI** control — these are host-side prerequisites too, see [Real Hardware — Franka FR3](#real-hardware--franka-fr3-fci) above.

`entrypoint.sh` also prepares the LLM/audio side on every container start: it starts `ollama serve` in the background (log in `/tmp/ollama.log`), pulls the `mistral` model if not already present, wires PulseAudio for the microphone, and exports the Gazebo/Ignition resource paths (including `ros2_ws/aruco_gazebo` for the ArUco models). No manual Ollama setup is needed for the [LLM interface](#llm-natural-language-interface).

### Start
```bash
docker compose up -d
```

### Stop
```bash
docker compose down
```

### Shell Access
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
```

### View Logs
```bash
docker compose logs -f
```

### Rebuild Image
```bash
docker compose build --no-cache
```

### Special Configurations

#### For RealSense USB Camera
```bash
docker run -it --rm --network host \
    --env="DISPLAY=$DISPLAY" \
    --volume="/tmp/.X11-unix:/tmp/.X11-unix:rw" \
    --privileged \
    --device=/dev/bus/usb \
    ros2_arise:v2
```

#### With NVIDIA GPU Support
The docker-compose configuration includes NVIDIA runtime. Ensure it's installed:
```bash
docker run --runtime=nvidia --gpus all nvidia/cuda:11.0-base nvidia-smi
```

---

## 📁 Project Structure

Vendor/third-party packages are grouped by category so they're visually separable from the project's own code — everything under `robots/`, `grippers/`, `vision/`, `hri/` is a submodule pulled from an external repository; everything flat at `ros2_ws/src/` top level is developed in-house.

```
ros2_arise_vulcanexus/
├── README.md                          # This file
├── Dockerfile                         # Docker image configuration
├── docker-compose.yml                 # Docker orchestration (RT-tuned for Franka FCI)
├── entrypoint.sh                      # Container startup script
│
└── ros2_ws/                           # ROS2 Workspace
    ├── src/                           # Package source code
    │   │
    │   ├── arm_gz_bringup/            # ── project-owned ── Per-robot Gazebo bringup (ur10e, fr3, ...)
    │   ├── generic_arm_controller/    # Robot-agnostic IK/FK/gripper/task control (submodule, JOiiNT-LAB's own)
    │   ├── generic_arm_interfaces/    # Shared srv definitions (GripperCommand, SavePose) - submodule, robot-agnostic
    │   ├── llm_app/                   # LLM natural-language application
    │   ├── llm_app_skill_msgs/        # LLM skill messages
    │   ├── task_result/               # Saved task/pose JSON files (generated at runtime, not a ROS package)
    │   │
    │   ├── robots/                    # ── vendor: arm descriptions/drivers/sim ──
    │   │   ├── ur/                    #   ur_msgs, ur_robot_driver*, Universal_Robots_ROS2_Description,
    │   │   │                          #   Universal_Robots_ROS2_GZ_Simulation
    │   │   └── franka/                #   franka_description, franka_ros2, libfranka,
    │   │                              #   franka_description_panda_legacy (local pkg, not a submodule:
    │   │                              #   panda_* URDF/meshes + RViz bridge for the real FR3 driven by a
    │   │                              #   separate RT PC)
    │   │
    │   ├── grippers/                  # ── vendor: gripper descriptions/drivers ──
    │   │   ├── onrobot/               #   onrobot_description, onrobot_driver
    │   │   ├── qb_softhand/           #   qb_softhand_ros2, softhand_industry*
    │   │   └── robotiq/               #   ros2_robotiq_gripper, serial (needed by robotiq_driver)
    │   │
    │   ├── vision/                    # ── vendor: cameras/markers/calibration ──
    │   │                              #   aruco_ros, handeye_ros2, realsense-ros (pinned to 4.58.2)
    │   │
    │   └── hri/                       # ── vendor: ROS4HRI + PAL launch utilities ──
    │                                  #   hri_msgs, hri_rviz, std_skills, launch_pal,
    │                                  #   hri_actions_msgs*, human_description*
    │
    ├── aruco_gazebo/                  # ArUco marker models for Gazebo (on GAZEBO_MODEL_PATH via entrypoint.sh)
    ├── calibration_results/           # Hand-eye calibration output
    ├── build/                         # Build artifacts (generated)
    ├── install/                       # Installed packages (generated)
    ├── log/                           # Build logs (generated)
    └── setup.bash                     # Setup script (generated)
```
`*` = declared in `.gitmodules` but not currently checked out (`git submodule update --init --recursive` to pull them).

### Submodule Descriptions

| Package | Location | Description | Repository |
|---------|----------|-------------|------------|
| `ur_msgs` | `robots/ur/` | UR message definitions | ros-industrial |
| `ur_robot_driver`* | `robots/ur/` | UR real-hardware driver | UniversalRobots |
| `Universal_Robots_ROS2_Description` | `robots/ur/` | UR URDF/xacro descriptions | UniversalRobots |
| `Universal_Robots_ROS2_GZ_Simulation` | `robots/ur/` | UR Gazebo (GZ/Ignition) simulation | UniversalRobots |
| `franka_description` | `robots/franka/` | Franka FR3/Panda URDF/xacro | frankarobotics |
| `franka_ros2` | `robots/franka/` | Franka real-hardware driver + Gazebo bringup | frankarobotics |
| `libfranka` | `robots/franka/` | Franka low-level real-time control (FCI) | frankarobotics |
| `onrobot_description` | `grippers/onrobot/` | OnRobot URDF and models | tonydle |
| `onrobot_driver` | `grippers/onrobot/` | OnRobot control driver | tonydle |
| `qb_softhand_ros2` | `grippers/qb_softhand/` | QB Softhand gripper driver | JOiiNT-LAB |
| `softhand_industry`* | `grippers/qb_softhand/` | QB Softhand Industry variant | JOiiNT-LAB |
| `ros2_robotiq_gripper` | `grippers/robotiq/` | Robotiq gripper description/driver | PickNikRobotics |
| `serial` | `grippers/robotiq/` | Serial library required by `robotiq_driver` (missing from upstream `.repos`) | tylerjw |
| `aruco_ros` | `vision/` | ArUco marker detection | LeoPits (fork of pal-robotics) |
| `handeye_ros2` | `vision/` | Hand-eye camera calibration (`hand_eye_calibration_ros2`) | JOiiNT-LAB |
| `realsense-ros` | `vision/` | RealSense ROS2 wrapper, pinned to tag 4.58.2 to match the apt `librealsense2` SDK | IntelRealSense |
| `hri_msgs`, `hri_rviz` | `hri/` | Human-Robot Interaction modules | ros4hri |
| `hri_actions_msgs`* | `hri/` | HRI actions | ros4hri |
| `human_description`* | `hri/` | Human body URDF | ros4hri |
| `std_skills` | `hri/` | Robotics standard skills | ros4hri |
| `launch_pal` | `hri/` | PAL launch utilities (skill lifecycle, used by `llm_app`) | pal-robotics |
| `generic_arm_controller` | top level | Robot-agnostic IK/FK/gripper/task control (project-owned) | JOiiNT-LAB |
| `generic_arm_interfaces` | top level | Shared srv definitions (`SavePose`, `GripperCommand`) used by both `generic_arm_controller` and `llm_app` (project-owned) | JOiiNT-LAB |

`*` = declared in `.gitmodules` but not currently checked out.

Not submodules (plain in-repo packages): `arm_gz_bringup`, `llm_app`, `llm_app_skill_msgs` and `robots/franka/franka_description_panda_legacy`.

---

## 🧭 Multi-Robot Usage Guide

This is the pattern the whole workspace is built around: **one command, `robot:=` selects everything** — the Gazebo world/controllers *and* the IK/FK/gripper/task logic, kept in two matching per-robot files:

```
arm_gz_bringup/launch/<robot>.launch.py                  → Gazebo sim + ros2_control for that robot
generic_arm_controller/config/robots/<robot>.yaml        → kinematics/topics profile for that robot
```

`arm_gz_bringup/launch/bringup.launch.py` is the orchestrator that includes both, given the same `robot:=` name.

### Launch any robot in simulation

```bash
# UR10e (default)
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e

# Franka Research 3 — includes the real robot's eye-in-hand camera (placed with the real
# hand-eye calibration); add rviz:=true to open RViz with robot, TF and camera image
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 rviz:=true
```

Optional flags (same for every robot):

| Argument | Default | Effect |
|----------|---------|--------|
| `robot` | `ur10e` | Selects `arm_gz_bringup/launch/<robot>.launch.py` + `generic_arm_controller/config/robots/<robot>.yaml` |
| `enable_realsense` | `false` | Starts the RealSense RGB-D driver |
| `enable_qb` | `false` | Starts the QB Softhand Industry driver |
| `enable_llm` | `true` | Starts the LLM natural-language interface (`llm_app`), delayed 3s after control nodes |
| `open_chat` | `false` | Also opens `ros2 run llm_app chatlive` automatically in a new `terminator` window (8s delay). Requires X11/DISPLAY, same as RViz/Gazebo (`xhost +local:docker`) — only useful with `enable_llm:=true` |
| `rviz` | `false` | Opens RViz with the robot, TF and camera image. Only the FR3 launch uses it; other robots ignore it |
| `marker_id` | `26` | ArUco marker id to detect (`aruco_single` node, started always) |
| `marker_size` | `0.15` | ArUco marker side in meters |
| `aruco_image_topic` | `/camera/camera/color/image_raw` | Image topic for `aruco_ros` — defaults match the real RealSense driver, and so does the FR3 simulation; only the UR10e Gazebo camera needs `/camera_sensor/realsense_camera/image_raw` |
| `aruco_camera_info_topic` | `/camera/camera/color/camera_info` | `camera_info` topic for `aruco_ros` (Gazebo: `/camera_sensor/realsense_camera/camera_info`) |

Example — Franka with vision enabled, LLM interface off:
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_realsense:=true enable_llm:=false
```

Example — UR10e with the chat window opened automatically, no second terminal needed:
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e open_chat:=true
```

Once running, the **same** commands (Cartesian pose publishing, pose saving, task execution, gripper control — see [Usage](#-usage) below) work identically regardless of which robot you launched, because `generic_arm_controller` only reads the fields declared in each robot's YAML profile (`base_frame`, `end_effector_frame`, `joint_names`, `action_server_name`, ...).

### Robot profile comparison

| Field | UR10e (`ur10e.yaml`) | Franka FR3 (`fr3.yaml`) |
|-------|----------------------|--------------------------|
| `urdf_package` | `ur_description` | `franka_description` |
| `base_frame` | `base_link` | `fr3_link0` |
| `end_effector_frame` | `tool0` | `fr3_link8` (the flange, like `panda_link8` on the real robot, so saved poses mean the same in sim and real) |
| `default_gripper_type` | `robotiq` | `franka_hand` |
| `action_server_name` | `/joint_trajectory_controller/follow_joint_trajectory` | `/joint_trajectory_controller/follow_joint_trajectory` |

### Adding a New Robot

To bring up a new arm through the same stack:

1. **Description**: make sure a `<robot>_description` package with URDF/xacro exists (submodule or local package).
2. **Gazebo bringup**: add `arm_gz_bringup/launch/<robot>.launch.py` that starts the sim + `ros2_control` controllers for that robot (see `ur10e.launch.py` / `fr3.launch.py` as references — note each existing driver bakes in its own quirks, e.g. Franka's example controller needing a runtime-spawned `joint_trajectory_controller`).
3. **Control profile**: add `generic_arm_controller/config/robots/<robot>.yaml` with the same keys as `ur10e.yaml`/`fr3.yaml` (`base_frame`, `end_effector_frame`, `joint_names`, `action_server_name`, IK tuning, ...).
4. Launch it: `ros2 launch arm_gz_bringup bringup.launch.py robot:=<robot>`.

No changes to `generic_arm_controller`'s nodes (`ik_trajectory_node`, `fk_node`, `gripper_node`, `task_executor_node_complete`) are needed — they are robot-agnostic and only consume the YAML profile.

### Real Hardware per Robot

`ur_robot_driver` is declared in `.gitmodules` but **not checked out** in this workspace — pull it before using the UR real-hardware command below:
```bash
git submodule update --init ros2_ws/src/robots/ur/ur_robot_driver
```

```bash
# UR10e — real robot (also usable with use_fake_hardware:=true for a virtual test without Gazebo)
ros2 launch ur_robot_driver ur_control.launch.py \
  ur_type:=ur10e robot_ip:=192.168.56.100 \
  launch_rviz:=true initial_joint_controller:=scaled_joint_trajectory_controller
# UR+ Panel: External Control URCap → set PC IP to 192.168.56.1
```

```bash
# Franka FR3 — real robot via FCI, driver on THIS PC (requires PREEMPT_RT host kernel, see Prerequisites)
ros2 launch franka_bringup franka.launch.py robot_type:=fr3 robot_ip:=172.16.0.3 load_gripper:=true
```

**Franka FR3 — real robot, driver on a separate real-time PC (no local PREEMPT_RT
needed):** if a dedicated PC already runs the `franka_ros2`/`libfranka`
bring-up against the physical robot (pinned to an older version for firmware
compatibility, `panda_*` joint/link naming), this machine only needs to run
`generic_arm_controller`'s control stack, pointed at the matching profile —
no Gazebo, no local RT kernel:
```bash
ros2 launch generic_arm_controller robot_vision_ik_traj_setup.launch.py robot:=fr3_real
```
Requires `ROS_DOMAIN_ID`/`RMW_IMPLEMENTATION` to match the real-time PC (see
[Network Parameters](#network-parameters)) and both machines reachable over a
shared LAN. See `generic_arm_controller/config/robots/fr3_real.yaml` and
`ros2_ws/src/robots/franka/franka_description_panda_legacy/README.md` for why
a separate profile/URDF package is needed for this robot.

**Operational checklist, in order:**
1. On the real-time PC: bring-up already running (`run_real.sh`), with
   `ROS_DOMAIN_ID`/`RMW_IMPLEMENTATION` matching this machine.
2. From here, sanity-check the network before touching anything:
   ```bash
   ros2 node list        # should show controller_manager, joint_state_broadcaster,
                          # joint_trajectory_controller, robot_state_publisher, panda_gripper
   ros2 topic echo /joint_states --once
   ```
   If arm-side nodes are missing, `panda_gripper` is usually still up — that's
   the real-time PC's arm-control side being unstable, not this machine.
3. **Home the gripper once per bring-up start** (a fresh `franka_gripper` node
   doesn't know its travel range yet — gripper commands fail with "out of
   range" until this runs once):
   ```bash
   ros2 action send_goal /panda_gripper/homing franka_msgs/action/Homing "{}"
   ```
4. Launch the control stack:
   ```bash
   ros2 launch generic_arm_controller robot_vision_ik_traj_setup.launch.py robot:=fr3_real enable_llm:=true
   ```
5. Optional 3D visualization (the real robot's own `/robot_description`
   references mesh files this machine doesn't have — see
   `franka_description_panda_legacy/README.md`):
   ```bash
   ros2 launch franka_description_panda_legacy rviz_bridge.launch.py
   ```
6. **After `Ctrl+C`, verify everything actually died** (`ros2 node list`)
   before relaunching. If the launch terminal is closed/killed instead of a
   clean `Ctrl+C`, child nodes can be orphaned and keep running indefinitely,
   invisible until a second copy of the same node shows up later and starts
   fighting the new one over the same services/topics — the telltale sign is
   `ros2 node list` warning about nodes sharing an exact name.
7. Teaching poses by hand isn't possible while `joint_trajectory_controller`
   is active (Execution mode/FCI locks out manual guiding, expected Franka
   behavior) — either jog via `/target_cartesian_pose` instead, or toggle just
   that one controller when you need hand-guiding (gripper/state stay live):
   ```bash
   ros2 control set_controller_state joint_trajectory_controller inactive   # hand-guide + save poses now
   ros2 control set_controller_state joint_trajectory_controller active     # back to normal before replaying
   ```

---

## 🎮 Usage

These commands work the same regardless of which robot was launched via `bringup.launch.py` (see [Multi-Robot Usage Guide](#-multi-robot-usage-guide)).

### RViz Visualization
```bash
source install/setup.bash
rviz2
```

### Cartesian Movement
```bash
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {stamp: {sec: 0, nanosec: 0}, frame_id: 'base_link'}, \
    pose: {position: {x: 0.5, y: 0.2, z: 0.4}, \
    orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
```

### Task System — Save & Replay Poses

Three save modes, so poses can be absolute, camera-relative, or ArUco-marker-relative:

```bash
# Mode 0: absolute (world/base frame) — fixed predefined positions
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'home_pose', reference_frame: ''}"

# Mode 1: camera-relative — for objects at variable positions in a fixed camera's FOV
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 1, task_name: 'pre_grasp_from_camera', reference_frame: ''}"

# Mode 2: ArUco-relative — dynamic picking of a labeled object, wherever it is
# (reference_frame must be 'aruco_marker' — the marker_frame published by the
#  aruco_ros node started by the stack, see Vision below)
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 2, task_name: 'pick_aruco_dynamic', reference_frame: 'aruco_marker'}"

# Record a gripper action in the same sequence, at this point in the order
ros2 service call /save_gripper_action generic_arm_interfaces/srv/GripperCommand \
  "{command: 'close'}"

# Execute all saved tasks in order
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"

# Clear all saved poses
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"
```

Saved poses/backups are written under `ros2_ws/src/task_result/` (`robot_poses_ws.json` + timestamped backups).

**Marker lock (mode 2):** the marker pose relative to the base is measured **once** per sequence and then reused for every waypoint (`marker_lock_mode: "once"` in the robot profile), so the marker can leave the camera's FOV during the approach without failing anything. If the object is physically moved mid-teaching, re-acquire the lock:
```bash
ros2 service call /relock_marker std_srvs/srv/Trigger "{}"
```
Detections closer than `marker_min_reliable_distance_m` (0.20m) or older than `marker_max_tf_age_s` (0.5s) are discarded, and `marker_lock_samples` (5) detections are averaged per lock — see `marker_lock.py` and the marker section of each `<robot>.yaml`.

### Vision — ArUco Detection

ArUco detection is **already started** by `bringup.launch.py` (via `generic_arm_controller`'s `robot_vision_ik_traj_setup.launch.py`) — the `aruco_single` node publishes the marker frame as `aruco_marker` against `camera_color_optical_frame`. Only the marker/topic parameters usually need overriding:

```bash
# real RealSense (defaults: marker_id 26, marker_size 0.15m, /camera/camera/color/* topics)
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e enable_realsense:=true

# UR10e Gazebo camera instead (that sim publishes different topics — see ur10e.launch.py's gz bridge;
# the FR3 sim already uses the real topic names, nothing to override)
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e \
  marker_id:=0 marker_size:=0.1778 \
  aruco_image_topic:=/camera_sensor/realsense_camera/image_raw \
  aruco_camera_info_topic:=/camera_sensor/realsense_camera/camera_info
```

### Hand-Eye Calibration

Standalone package (`hand_eye_calibration_ros2`), run as a node plus two service calls — no launch file:
```bash
# 1. start the calibration node, pointed at this stack's FK topic
ros2 run hand_eye_calibration_ros2 hand_eye_calibration_node --ros-args \
  -p robot_pose_topic:=/fk_pose -p ee_frame_id:=tool0

# 2. capture at least 3 spatially varied poses (marker visible each time)
ros2 service call /calibration_take_pose std_srvs/srv/Empty {}

# 3. solve and publish the result as a static TF
ros2 service call /calibrate std_srvs/srv/Empty {}
```
For the full workflow, node parameters (`camera_root_frame` and why it matters) and requirements, see [`vision/handeye_ros2`'s own README](ros2_ws/src/vision/handeye_ros2/README.md).

Once you have a result, check it and install it with the tools of `generic_arm_controller` (run inside the container):
```bash
# 4. (optional) record the fixed marker while the arm moves, and score the calibrations:
#    the marker must stay still in the base frame; exit code 1 above --max-spread-mm (default 5)
ros2 run generic_arm_controller capture_hand_eye  --robot fr3_real
ros2 run generic_arm_controller evaluate_hand_eye --capture <capture.json> --robot fr3_real \
  ros2_ws/calibration_results/hand_eye_calibration_ws_results.yaml

# 5. install it: checks the file, shows the change vs the one in use, keeps a backup
ros2 run generic_arm_controller install_hand_eye --robot fr3_real --dry-run   # preview only
ros2 run generic_arm_controller install_hand_eye --robot fr3_real
```
Then relaunch (`robot:=fr3_real` for the real robot, `robot:=fr3` for the simulation): both read the same calibration. See [Hand-Eye Calibration](#hand-eye-calibration-1) under Configuration for where the files live.

### Gripper Control (generic — works for whichever gripper is configured)
```bash
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'open'}"
```

### QB Softhand Industry (direct control)
```bash
# Launch the gripper driver
ros2 launch qb_softhand_industry_driver softhand_industry_communication_handler.launch.py

# Activate motors
ros2 service call /qb_softhand_industry_communication_handler/activate_motors \
  qb_softhand_industry_srvs/srv/Trigger "{}"

# Close hand (position 0-3500, 3000 ≈ fully closed)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 3000}"

# Open hand (position 0)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 0}"
```
Documentation: https://index.ros.org/r/qb_softhand_industry/

### LLM Natural-Language Interface

Started automatically by `bringup.launch.py` (unless `enable_llm:=false`), or standalone:
```bash
ros2 run llm_app chatlive
```
Example commands: `"Save current position"`, `"Save position relative to camera/marker"`, `"Close gripper"` / `"Open gripper"`, `"Execute tasks"`, `"Clear poses"`, `"Is everything connected?"`, `"Re-lock the marker"`. There is no "go to [x, y, z]" intent — direct Cartesian moves go through the `/target_cartesian_pose` topic (see [Usage](#-usage) below), not the chat.

Common phrasings (EN/IT) are resolved instantly by a keyword-based classifier (`intent_classifier.py`), without waiting on Ollama; anything it doesn't recognize falls back to the local LLM (Mistral, served by the Ollama instance the container's entrypoint already started).

Spoken commands are possible too, through the same pipeline (Whisper STT):
```bash
ros2 run llm_app Voice_command_node
```

For the full picture — architecture, all 7 intents, JSON schemas, live feedback/health checks, voice control, troubleshooting — see [`llm_app`'s own README](ros2_ws/src/llm_app/README.md).

---

## 🔧 Configuration

### Robot Profile (per robot, drives IK/FK/gripper/task)
Edit `ros2_ws/src/generic_arm_controller/config/robots/<robot>.yaml`, e.g. `ur10e.yaml`:
```yaml
/**:
  ros__parameters:
    urdf_package: "ur_description"
    base_frame: "base_link"
    end_effector_frame: "tool0"
    default_gripper_type: "robotiq"
    ik_tolerance: 0.001
```

### Hand-Eye Calibration
The stack reads a **per-robot** calibration file, `ros2_ws/src/generic_arm_controller/calibration_results/hand_eye_transform_<robot>.yaml` (currently `..._ur10e.yaml` and `..._fr3_real.yaml`), and publishes it as a `static_transform_publisher`. ⚠️ If the file for the selected `robot:=` is missing, `robot_vision_ik_traj_setup.launch.py` raises `FileNotFoundError` and the whole bring-up aborts — except for profiles with `hand_eye_tf_from_urdf: true` (the FR3 simulation, see below), whose camera TF comes from the robot model.

The calibration node writes its result elsewhere (`ros2_ws/calibration_results/hand_eye_calibration_ws_results.yaml` + a copy in its own package share), so after a new calibration install it under the per-robot name with the provided tool (it checks the file, shows the difference from the one in use and keeps a backup in `ros2_ws/calibration_results/history/`; no rebuild is needed on a `--symlink-install` build):
```bash
ros2 run generic_arm_controller install_hand_eye --robot ur10e --dry-run   # preview
ros2 run generic_arm_controller install_hand_eye --robot ur10e
```

**Real FR3 and simulation share one file.** `robot:=fr3` (simulation) has no calibration file of its own: the camera is part of the simulated robot model (`arm_gz_bringup/urdf/fr3_camera.gazebo.xacro`) and is placed by reading `hand_eye_transform_fr3_real.yaml`, the file of the real robot. So install the calibration with `--robot fr3_real` and both follow. In simulation the camera sits exactly where the file says, so only the real robot can tell you whether a calibration is good.

### Network Parameters
In `docker-compose.yml`:
```yaml
environment:
  - RMW_IMPLEMENTATION=rmw_fastrtps_cpp
  - ROS_DOMAIN_ID=30
```
Both must match on any other machine this container needs to discover over
the network — e.g. the dedicated real-time PC driving the physical Franka
(see `fr3_real.yaml` below), which is not reachable via this container alone.

### NVIDIA GPU
If available, docker-compose will automatically use:
```yaml
runtime: nvidia
environment:
  - NVIDIA_VISIBLE_DEVICES=all
  - NVIDIA_DRIVER_CAPABILITIES=all
```

---

## 🐛 Troubleshooting

### Container won't start
```bash
docker compose logs -f
docker compose build --no-cache
docker compose up
```

### FastDDS shared memory error
```bash
# Automatic solution in docker-compose (ipc: host)
# If problem persists:
docker compose down
docker system prune -a
docker compose build --no-cache
```

### RViz/Gazebo not displaying
```bash
xhost +local:docker
# Inside container:
echo $DISPLAY  # Verify it's set
```

### Build fails
```bash
rm -rf build/ install/ log/
colcon build --event-handlers console_direct+
rosdep install --from-paths src --ignore-src -r -y
```

### RealSense issue
```bash
lsusb | grep RealSense
# In container, mount the device:
docker run ... --device=/dev/bus/usb ...
```

### UR robot connection
```bash
ping 192.168.56.100  # Robot IP
sudo iptables -L      # Check firewall
```

### Franka FCI timeout / real-time errors
- Check the **host** kernel is PREEMPT_RT (`uname -a` should show `PREEMPT_RT`), not just the container's `ulimits`/`cap_add`.
- Confirm the robot is reachable on its dedicated network (default `172.16.0.3`), not through `network_mode: host` NAT/other interfaces.
- In Gazebo, the default `gravity_compensation_example_controller` from `franka_gazebo_bringup` fails to activate (missing F/T state interface) — this is expected/harmless; `joint_state_broadcaster` still activates, and `arm_gz_bringup/launch/fr3.launch.py` spawns `joint_trajectory_controller` at runtime to compensate.

### Gazebo camera topic empty
The default `gz-sim` world (`empty.sdf`) does not load the `Sensors` plugin, so cameras defined in xacro never publish — `arm_gz_bringup` uses its own `worlds/empty_camera.sdf` for this reason. If you build a custom world, make sure the `Sensors` plugin is included.

---

## 📚 Module Documentation

- **UR Driver**: [Universal Robots ROS2 Driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver)
- **UR GZ Simulation**: [Universal_Robots_ROS2_GZ_Simulation](https://github.com/UniversalRobots/Universal_Robots_ROS2_GZ_Simulation)
- **Franka**: [franka_ros2](https://github.com/frankarobotics/franka_ros2), [libfranka](https://github.com/frankarobotics/libfranka)
- **QB Softhand**: [QB Industry Index](https://index.ros.org/r/qb_softhand_industry/)
- **OnRobot**: [tonydle/UR_OnRobot_ROS2](https://github.com/tonydle/UR_OnRobot_ROS2)
- **Robotiq**: [PickNikRobotics/ros2_robotiq_gripper](https://github.com/PickNikRobotics/ros2_robotiq_gripper)
- **ArUco**: [PAL Robotics ArUco ROS](https://github.com/pal-robotics/aruco_ros)
- **HRI**: [ROS4HRI Organization](https://github.com/ros4hri)
- **Gazebo**: [Gazebo Documentation](https://gazebosim.org/)
- **RealSense**: [Intel RealSense ROS2 Wrapper](https://github.com/IntelRealSense/realsense-ros)

---

## 🤝 Contributing

To add a new **vendor** module (an external robot/gripper/sensor driver or description), place it under the matching category — `robots/<vendor>/`, `grippers/<vendor>/`, `vision/`, or `hri/` (add a new category folder if none fits):

```bash
git submodule add <repository-url> ros2_ws/src/<category>/<vendor>/<module-name>
git add .gitmodules ros2_ws/src/<category>/<vendor>/<module-name>
git commit -m "Add <module-name> submodule"
```

Project-owned code (robot-agnostic control logic, the LLM app, bringup orchestration — things you develop, not a third-party driver) stays flat at `ros2_ws/src/<module-name>`, matching `generic_arm_controller`, `arm_gz_bringup`, `llm_app`, etc.

Update existing submodules:
```bash
git submodule update --remote --merge
```

To add a new robot to the multi-robot stack, see [Adding a New Robot](#adding-a-new-robot).

---

## 📝 Licenses

This project integrates components from multiple sources:
- **ROS2 Humble**: Apache 2.0
- **Vulcanexus**: eProsima License
- **UR Drivers**: BSD/Apache 2.0
- **Franka (franka_ros2, libfranka)**: Apache 2.0
- **QB Robotics**: Proprietary
- **Robotiq**: BSD-2-Clause
- **PAL Robotics**: Apache 2.0
- **ros4hri**: Apache 2.0

---

## 👥 Authors

Project developed by **JOiiNT-LAB**

Main Maintainer: **Leandro Pits**

---

## 📞 Support

For issues and questions:
1. Check this README
2. Consult individual module documentation
3. Open an issue on GitHub
4. Contact the JOiiNT-LAB team

---

## 🧪 End-to-End Validation Tutorial (Move → Save → Execute)

A guided walkthrough to sanity-check the whole pipeline with dummy poses you send by hand, and to see how the pieces actually fit together: `/target_cartesian_pose` (motion) → `/save_pose` (task recording) → `/execute_saved_tasks` (replay). Use it as a smoke test after a fresh build, or as a tutorial to understand the script chain end to end.

### Automated version

The steps below can also be run by a single script that does the same move → confirm-arrival → save → replay → cleanup sequence and prints a PASS/FAIL summary (exit code 1 on any failure — usable as a CI/smoke test):
```bash
# after starting the stack (step 0 below), in a second terminal:
ros2 run generic_arm_controller validate_pipeline
```
Defaults match the UR10e poses used in the manual walkthrough. For any other robot, pass its base frame and two reachable poses (found by jogging `/target_cartesian_pose` by hand first, same as the manual version):
```bash
ros2 run generic_arm_controller validate_pipeline \
  --base-frame fr3_link0 --pose1 0.3,0.0,0.5 --pose2 0.3,0.0,0.3
```
Read on for the manual, step-by-step version — useful the first time, to actually see what each service call does.

### 0. Start the stack (simulation)
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e enable_llm:=false
```
(`enable_llm:=false` keeps this run focused on the raw services — [step 5](#5-optional--same-test-through-the-llm-chat) redoes it through the chat instead.)

Open a **second terminal** for everything below:
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
source install/setup.bash
```

### 1. Send a few dummy Cartesian poses and watch the arm move
One `--once` publish per pose. The profile's `trajectory_duration` is 3s, so wait ~4s and confirm in Gazebo/RViz that the arm actually reached it before sending the next one.

```bash
# Pose A - "home", arm up
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose B - lower, centered
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose C - off to the side
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.50, y: 0.30, z: 0.30}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
```
✅ **Check**: the arm visibly moves to each pose in Gazebo, and `ros2 topic echo /fk_pose --once` reports coordinates close to what you sent.

### 2. Teach a sequence: Pose A → close gripper → Pose B, saving each step
```bash
# Return to Pose A and save it as an absolute pose
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_home', reference_frame: ''}"

# Close the gripper now, and record that same action in the sequence
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"
ros2 service call /save_gripper_action generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"

# Move to Pose B and save it too
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_lower', reference_frame: ''}"
```
✅ **Check**: every `/save_pose`/`/save_gripper_action` call returns `success: true`, and `ros2_ws/src/task_result/robot_poses_ws.json` grows by one entry per call, in order.

### 3. Replay the taught sequence automatically
```bash
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"
```
✅ **Check**: the arm re-traces Pose A → gripper close → Pose B **on its own**, in the order you taught it, and the service returns `success: true`.

### 4. Reset before the next run
```bash
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"
```

### 5. Optional — same test through the LLM chat
Redo steps 1-3 with natural language instead of raw service calls, to validate that layer too:
```bash
ros2 run llm_app chatlive
```
```
Prompt >>> save current position
Prompt >>> close the gripper
Prompt >>> execute tasks
```

### What each step actually proves

| Step | Confirms |
|------|----------|
| 1 | `arm_gz_bringup` (Gazebo bringup for `robot:=`) + `ik_trajectory_node` IK/trajectory execution work |
| 2 | `/save_pose` + `/save_gripper_action` (`task_saving_node_complete`) persist correctly to `task_result/*.json` |
| 3 | `/execute_saved_tasks` (`task_executor_node_complete`) replays the saved sequence correctly |
| 5 | The LLM layer (`llm_app` → Ollama → same services) is wired correctly end to end |

The poses above are UR10e-specific (frame `base_link`/`tool0`). To run the same tutorial on `robot:=fr3`, first jog the arm by hand via `/target_cartesian_pose` and read `/fk_pose` back to find a few reachable coordinates for `fr3_link0`/`fr3_hand_tcp`, then repeat from step 2 with those.

---

**Last Updated**: September 2026
**ROS2 Distro**: Humble
**Docker Base**: eProsima Vulcanexus
**Supported Robots**: UR10e, Franka Research 3 (FR3)

---

<img alt="Co-funded by the European Union" src="images/EN_Co_fundedbytheEU_RGB_Monochrome.png" width="250">

Funded by the European Union. Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union or HADEA. Neither the European Union nor the granting authority can be held responsible for them.
