# Installation and build

This is **ARISE v2**: ROS 2 Jazzy (Vulcanexus), Gazebo Harmonic, Ubuntu 24.04, branch `arise-v2`.
ARISE v1 (ROS 2 Humble, Gazebo Fortress) is branch `main`, tag `v1.0.0`.

Everything ROS-related runs **inside the Docker container** `ros2_jazzy_vulcanexus_v3`
(compose service `ros2_jazzy`, image `ros2_arise:v3`, built from `Dockerfile.jazzy`).
Never build or run ROS on the host: the host's `ros2_ws/` is bind-mounted into the container
at `/home/rosuser/ros2_ws`, so you edit files on the host and build/run them in the container.

- [Prerequisites](#prerequisites)
- [First setup](#first-setup)
- [Building the workspace](#building-the-workspace)
- [What the container does for you](#what-the-container-does-for-you)
- [Day-to-day container commands](#day-to-day-container-commands)

## Prerequisites

| | |
|---|---|
| OS | Linux (the image is Ubuntu 24.04; the host only needs Docker) |
| Software | Docker 20.10+, Docker Compose 2.0+, NVIDIA Container Toolkit (`docker-compose.yml` sets `runtime: nvidia`; remove that line on a machine without an NVIDIA GPU) |
| Hardware | 4+ cores, 16 GB RAM recommended (Gazebo + Whisper + the local LLM are heavy) |
| Display | X11; run `xhost +local:docker` on the host once per session, before RViz/Gazebo |
| Real robots | see [real-hardware.md](real-hardware.md): the real FR3 is driven by its own real-time PC, this machine needs no RT kernel |

## First setup

```bash
git clone -b arise-v2 https://github.com/JOiiNT-LAB/ros2_arise_vulcanexus.git ros2_arise_v2
cd ros2_arise_v2
git submodule update --init --recursive

docker compose build          # image ros2_arise:v3, takes a while
xhost +local:docker
docker compose up -d          # container ros2_jazzy_vulcanexus_v3
docker exec -it ros2_jazzy_vulcanexus_v3 bash
```

The first container start downloads the `gemma4:12b` model for the LLM interface (several GB,
stored in the `ollama_models` Docker volume, so only once per checkout folder).

Third-party packages released for Jazzy (UR, OnRobot, Robotiq, RealSense, ArUco, ros2_control,
`gz_ros2_control`, Pinocchio, ...) come from apt, not from submodules. Only our modules,
`franka_ros2`, `franka_description` and `std_skills` are built from the workspace. UR, QB
SoftHand, OnRobot and Robotiq are not installed in v2 yet; their code in this repository and in
the modules is kept for later.

## ARISE v1

ARISE v1 is branch `main`, frozen at tag `v1.0.0`; keep it in its own checkout (by convention
`ros2_arise_vulcanexus`, this one `ros2_arise_v2`). Don't run the v1 and v2 containers together:
both use the host network, `ROS_DOMAIN_ID=30` and Ollama's port 11434, so their nodes would see
each other. For a simulation next to anything else, use its own domain (`ROS_DOMAIN_ID=77`;
**30 is also the real FR3's**).

## Building the workspace

Inside the container, from `~/ros2_ws`. The image does not build the workspace: the bind mount
would hide it.

`ros2_ws/colcon_defaults.yaml` (set through `COLCON_DEFAULTS_FILE`) sends the build to
`build_jazzy/` and `install_jazzy/`, turns on `--symlink-install`, and skips the `franka_ros2`
parts ARISE does not use (`franka_bringup` included: the real-robot bring-up runs on the RT PC).
So a plain `colcon build` is enough:

```bash
cd ~/ros2_ws
colcon build
source install_jazzy/setup.bash
```

Pinocchio is the apt `ros-jazzy-pinocchio`, used by both the C++ and the Python nodes.

The in-house packages are Python: with `--symlink-install` most edits need no rebuild at all,
only new files, new entry points or changed `setup.py`/`package.xml` do.

```bash
colcon build --packages-select arise_arm_controller arise_llm_app arise_hand_gestures
colcon build --packages-up-to <pkg>               # a package and its dependencies
colcon build --event-handlers console_direct+     # full compiler output
rosdep install --from-paths src --ignore-src -r -y   # missing system dependencies
```

Wipe `build_jazzy/ install_jazzy/ log_jazzy/` only when a build is really stuck.

## What the container does for you

`docker-compose.yml` and `entrypoint_jazzy.sh` are the source of truth; this is what they set and why.

| Setting | Why |
|---|---|
| `network_mode: host`, `ipc: host`, `/dev/shm` mount | DDS discovery with other machines (real FR3) and FastDDS shared memory without crashes |
| `privileged: true`, `/dev:/dev` mount | USB devices (RealSense, grippers) are visible without extra `--device` flags |
| `ROS_DOMAIN_ID=30`, `RMW_IMPLEMENTATION=rmw_fastrtps_cpp` | must match any other machine in the ROS graph, e.g. the real FR3's RT PC |
| `GZ_IP=127.0.0.1` | without it the Gazebo GUI cannot find its server under host networking and stays empty |
| `COLCON_DEFAULTS_FILE`, `COLCON_LOG_PATH` | the `_jazzy` build folders and package skips above |
| `OGRE_RTT_MODE`, `MESA_GL*_OVERRIDE` | rendering for RViz/Gazebo in the container |
| PulseAudio socket mounts | microphone for the voice interface |
| `ollama_models` volume | LLM model cache, survives container re-creation and stays out of git |
| `entrypoint_jazzy.sh` | starts `ollama serve` (log in `/tmp/ollama.log`), pulls `gemma4:12b` (or `LLM_APP_MODEL`) if missing, sources ROS, `sunrise_msgs` and `install_jazzy` |

## Day-to-day container commands

```bash
docker compose up -d                                   # start
docker compose stop                                    # stop
docker restart ros2_jazzy_vulcanexus_v3                # clean slate: kills every ROS node
docker exec -it ros2_jazzy_vulcanexus_v3 bash          # shell
docker logs -f ros2_jazzy_vulcanexus_v3                # entrypoint/Ollama output

# one-shot command from the host
docker exec ros2_jazzy_vulcanexus_v3 bash -c \
  "source /opt/ros/jazzy/setup.bash && source ~/ros2_ws/install_jazzy/setup.bash && ros2 node list"
```

A container created from an older `docker-compose.yml` keeps its old environment: after pulling
changes to that file, run the `up -d` command again so the container is re-created.
