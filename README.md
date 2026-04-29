
































# ROS2 Arise Vulcanexus - UR10e Collaborative Robot Platform

A comprehensive development environment for programming and controlling a collaborative **UR10e** robot equipped with **QB Softhand** and **OnRobot** grippers, integrated with artificial vision via **RealSense** and human-robot interaction systems.

Based on **ROS2 Humble** with **Vulcanexus** (eProsima) and containerized with **Docker** to ensure reproducibility and environment isolation.

---

## 🎯 Key Features

- **Industrial Robot**: UR10e with ROS2 control
- **Grasping**: QB Softhand Industry + OnRobot Gripper
- **Vision**: RealSense D435 with ArUco support
- **Manipulation**: MoveIt2 for motion planning
- **Simulation**: Gazebo for virtual environment testing
- **HRI**: Human-Robot Interaction support
- **Docker**: Containerized environment with NVIDIA GPU support
- **Real-Time**: Configuration for real-time operations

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
docker exec -it ros2_humble_vulcanexus bash
```

---

## 📦 ROS2 Workspace Compilation

Once inside the container:

```bash
# Setup ROS2 environment
source /opt/ros/humble/setup.bash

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
docker exec -it ros2_humble_vulcanexus bash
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
    ros2_humble_vulcanexus
```

#### With NVIDIA GPU Support
The docker-compose configuration includes NVIDIA runtime. Ensure it's installed:
```bash
docker run --runtime=nvidia --gpus all nvidia/cuda:11.0-base nvidia-smi
```

---

## 📁 Project Structure

```
ros2_arise_vulcanexus/
├── README.md                          # This file
├── Dockerfile                         # Docker image configuration
├── docker-compose.yml                 # Docker orchestration
├── entrypoint.sh                      # Container startup script
├── robot_calibration.yaml             # Robot calibration
├── test.urdf                          # Test URDF
├── view_robot.rviz                    # RViz configuration
│
└── ros2_ws/                           # ROS2 Workspace
    ├── src/                           # Package source code
    │   ├── ur_msgs/                   # UR messages (submodule)
    │   ├── ur10e_ros2/                # UR10e control (submodule)
    │   ├── ur_onrobot/                # UR + OnRobot integration (submodule)
    │   ├── qb_softhand_ros2/          # QB Softhand driver (submodule)
    │   ├── onrobot_description/       # OnRobot URDF (submodule)
    │   ├── onrobot_driver/            # OnRobot driver (submodule)
    │   ├── handeye_ros2/              # Hand-Eye calibration (submodule)
    │   ├── aruco_ros/                 # ArUco vision (submodule)
    │   ├── hri_actions_msgs/          # HRI actions (submodule)
    │   ├── hri_msgs/                  # HRI messages (submodule)
    │   ├── hri_rviz/                  # HRI visualization (submodule)
    │   ├── human_description/         # Human body URDF (submodule)
    │   ├── launch_pal/                # PAL launch utilities (submodule)
    │   ├── std_skills/                # Standard HRI skills (submodule)
    │   ├── Universal_Robots_ROS2_Gazebo_Simulation/ # UR Gazebo (submodule)
    │   ├── llm_app/                   # LLM application
    │   ├── llm_app_skill_msgs/        # LLM skill messages
    │   ├── hand_eye_calibration_ros2/ # Hand-camera calibration
    │   ├── voice_command_interpreter/ # Voice command interpretation
    │   └── ...                        # Additional packages
    │
    ├── build/                         # Build artifacts (generated)
    ├── install/                       # Installed packages (generated)
    ├── log/                           # Build logs (generated)
    └── setup.bash                     # Setup script (generated)
```

### Submodule Descriptions

| Package | Description | Repository |
|---------|-------------|------------|
| `ur_msgs` | UR message definitions | ros-industrial |
| `ur10e_ros2` | UR10e controller | JOiiNT-LAB |
| `ur_onrobot` | UR + OnRobot integration | tonydle |
| `qb_softhand_ros2` | QB Softhand gripper driver | JOiiNT-LAB |
| `onrobot_description` | OnRobot URDF and models | tonydle |
| `onrobot_driver` | OnRobot control driver | tonydle |
| `handeye_ros2` | Hand-eye camera calibration | JOiiNT-LAB |
| `aruco_ros` | ArUco marker detection | pal-robotics |
| `hri_*` | Human-Robot Interaction modules | ros4hri |
| `human_description` | Human body URDF | ros4hri |
| `std_skills` | Robotics standard skills | ros4hri |
| `Universal_Robots_ROS2_Gazebo_Simulation` | UR Gazebo simulation | UniversalRobots |

---

## 🎮 Usage

### Launch Gazebo Simulation (UR10e)
```bash
source install/setup.bash
ros2 launch ur_simulation_gazebo ur10e_launch.py
```

### Control Real Robot
```bash
# Connect to real robot (configurable IP)
ros2 launch ur_robot_driver ur_control_launch.py ur_type:=ur10e robot_ip:=192.168.1.100
```

### RViz Visualization
```bash
source install/setup.bash
rviz2
# Load configuration: view_robot.rviz
```

### MoveIt2 Planning
```bash
ros2 launch ur_moveit_config ur_moveit.launch.py
```

### Vision - ArUco Detection
```bash
ros2 launch aruco_ros aruco_detection.launch.py
```

### Hand-Eye Calibration
```bash
ros2 launch hand_eye_calibration_ros2 calibrate.launch.py
```

### QB Softhand Control
```bash
# Launch the gripper driver
ros2 launch qb_softhand_industry_driver softhand_industry_communication_handler.launch.py

# Activate motors
ros2 service call /qb_softhand_industry_communication_handler/activate_motors \
  qb_softhand_industry_srvs/srv/Trigger "{}"

# Close hand (position 3000/3500)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 3000}"

# Open hand (position 0)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 0}"
```

Documentation: https://index.ros.org/r/qb_softhand_industry/

---

## 🔧 Configuration

### Robot Calibration
Edit the `robot_calibration.yaml` file:
```yaml
ur10e:
  tcp_offset: [0.0, 0.0, 0.15]  # TCP relative to flange
  gripper_offset: [0.0, 0.0, 0.05]
```

### Network Parameters
In `docker-compose.yml`:
```yaml
environment:
  - RMW_IMPLEMENTATION=rmw_fastrtps_cpp
  - ROS_DOMAIN_ID=0  # Change for multi-robot setup
```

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
# Check logs
docker compose logs -f

# Rebuild image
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
# Enable X11 forwarding
xhost +local:docker

# Inside container:
echo $DISPLAY  # Verify it's set
```

### Build fails
```bash
# Clean and rebuild
rm -rf build/ install/ log/
colcon build --event-handlers console_direct+

# Install missing dependencies
rosdep install --from-paths src --ignore-src -r -y
```

### RealSense issue
```bash
# Check USB device
lsusb | grep RealSense

# In container, mount the device:
docker run ... --device=/dev/bus/usb ...
```

### Robot connection
```bash
# Test ping to robot
ping 192.168.1.100  # Robot IP

# Check firewall
sudo iptables -L
```

---

## 📚 Module Documentation

- **UR10e**: [Universal Robots ROS2 Driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver)
- **QB Softhand**: [QB Industry Index](https://index.ros.org/r/qb_softhand_industry/)
- **OnRobot**: [tonydle/UR_OnRobot_ROS2](https://github.com/tonydle/UR_OnRobot_ROS2)
- **ArUco**: [PAL Robotics ArUco ROS](https://github.com/pal-robotics/aruco_ros)
- **HRI**: [ROS4HRI Organization](https://github.com/ros4hri)
- **MoveIt2**: [MoveIt2 Documentation](https://moveit.picknik.ai/)
- **Gazebo**: [Gazebo Documentation](https://gazebosim.org/)
- **RealSense**: [Intel RealSense ROS2 Wrapper](https://github.com/IntelRealSense/realsense-ros)

---

## 🤝 Contributing

To add new modules as submodules:

```bash
git submodule add <repository-url> ros2_ws/src/<module-name>
git add .gitmodules ros2_ws/src/<module-name>
git commit -m "Add <module-name> submodule"
```

Update existing submodules:
```bash
git submodule update --remote --merge
```

---

## 📝 Licenses

This project integrates components from multiple sources:
- **ROS2 Humble**: Apache 2.0
- **Vulcanexus**: eProsima License
- **UR Drivers**: BSD
- **QB Robotics**: Proprietary
- **PAL Robotics**: Apache 2.0
- **ros4hri**: Apache 2.0

---

## 👥 Authors

Project developed by **JOiiNT-LAB** - MIRO, DIBRIS, University of Genoa

Main Maintainer: **Leandro Pits**

---

## 📞 Support

For issues and questions:
1. Check this README
2. Consult individual module documentation
3. Open an issue on GitHub
4. Contact the JOiiNT-LAB team

---

**Last Updated**: April 2026  
**ROS2 Distro**: Humble  
**Docker Base**: eProsima Vulcanexus





