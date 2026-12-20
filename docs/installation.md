# Installation and build

Everything ROS-related runs **inside the Docker container** `arise_v1`.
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
| OS | Linux, Ubuntu 22.04 recommended (macOS / WSL2 are untested) |
| Software | Docker 20.10+, Docker Compose 2.0+, NVIDIA Container Toolkit (`docker-compose.yml` sets `runtime: nvidia`; remove that line on a machine without an NVIDIA GPU) |
| Hardware | 4+ cores, 16 GB RAM recommended (Gazebo + Whisper + the local LLM are heavy) |
| Display | X11; run `xhost +local:docker` on the host once per session, before RViz/Gazebo |
| Real robots | see [real-hardware.md](real-hardware.md): network setup, and a PREEMPT_RT host kernel only if the Franka driver runs on this machine |

## First setup

```bash
git clone https://github.com/JOiiNT-LAB/ros2_arise_vulcanexus.git
cd ros2_arise_vulcanexus
git submodule update --init --recursive

docker compose build          # image arise_v1:humble, takes a while (ROS deps, Ollama, Whisper, Pinocchio, MediaPipe)
xhost +local:docker
docker compose up -d          # container arise_v1
docker exec -it arise_v1 bash
```

The first container start also downloads the `gemma4:12b` model for the LLM interface (several GB,
stored in the `ollama_models` Docker volume, so only once).

Some submodules are declared in `.gitmodules` but deliberately not checked out:
`ur_robot_driver` (UR real hardware), `softhand_industry`, `hri_actions_msgs`,
`human_description`. Pull one only when you need it:

```bash
git submodule update --init ros2_ws/src/robots/ur/ur_robot_driver
```

`qb_softhand_ros2` (QB SoftHand Industry driver) is proprietary QB Robotics code in a private
repository: it is skipped by default (`update = none`) and the workspace builds and runs without it
(the QB gripper is then unavailable). With access to the repository:

```bash
git submodule update --init --checkout ros2_ws/src/grippers/qb_softhand/qb_softhand_ros2
```

## Building the workspace

Inside the container, from `~/ros2_ws`. The image does build part of the workspace, but the
bind mount hides that build, so the first build has to be done inside the running container.

### Full build (first time, or after touching C++ packages)

`libfranka` and `franka_gazebo_hardware` need the C++ Pinocchio from robotpkg in
`/opt/openrobots`. Export its paths **for this one command only**:

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
(
  export CMAKE_PREFIX_PATH=/opt/openrobots:$CMAKE_PREFIX_PATH
  export PKG_CONFIG_PATH=/opt/openrobots/lib/pkgconfig:$PKG_CONFIG_PATH
  export LD_LIBRARY_PATH=/opt/openrobots/lib:$LD_LIBRARY_PATH
  colcon build --symlink-install
)
source install/setup.bash
```

> **Never make `/opt/openrobots` global**: not in `.bashrc`, not in `/etc/ld.so.conf.d/`, not in
> the Dockerfile `ENV`, and not in `PYTHONPATH`/`LD_LIBRARY_PATH` at runtime.
> `generic_arm_controller` uses the pip package `pin` (Pinocchio for NumPy 2.x); robotpkg's
> `libpinocchio` shadows it and `import pinocchio` crashes (segfault or symbol mismatch), which
> takes down the IK/FK nodes of every robot. The subshell `( ... )` above keeps the exports from
> leaking into your shell. If it already happened, see
> [troubleshooting.md](troubleshooting.md#a-python-node-crashes-on-import-pinocchio).

### Quick build (day to day, Python packages)

The in-house packages are Python: with `--symlink-install` most edits need no rebuild at all,
only new files, new entry points or changed `setup.py`/`package.xml` do.

```bash
colcon build --symlink-install --packages-select generic_arm_controller llm_app hand_gestures
```

### Useful options

```bash
colcon build --packages-up-to <pkg>               # a package and its dependencies
colcon build --event-handlers console_direct+     # full compiler output
colcon build --packages-ignore <pkg>              # skip a package
rosdep install --from-paths src --ignore-src -r -y   # missing system dependencies
```

Wipe `build/ install/ log/` only when a build is really stuck (stale CMake cache, a package
that was moved): it forces the long C++ rebuild.

### Updating a copy from before 2026-12-17

`llm_app` became a submodule and `generic_arm_interfaces` moved into the `generic_arm_controller` repository. The old
build folders point to the old places, so after `git pull`, with your own changes in those packages committed and pushed:

```bash
# on the host: what git leaves in the three old folders (caches, the old interfaces) blocks the update
rm -rf ros2_ws/src/llm_app ros2_ws/src/llm_app_skill_msgs ros2_ws/src/generic_arm_interfaces
git submodule sync && git submodule update --init ros2_ws/src/llm_app ros2_ws/src/generic_arm_controller
# in the container
cd ~/ros2_ws
for p in generic_arm_controller generic_arm_interfaces llm_app llm_app_skill_msgs; do rm -rf build/$p install/$p; done
colcon build --symlink-install --packages-up-to arm_gz_bringup
source install/setup.bash
```

On a real robot, `llm_app` and the gestures are now [started on their own](real-hardware.md).

## What the container does for you

`docker-compose.yml` and `entrypoint.sh` are the source of truth; this is what they set and why.

| Setting | Why |
|---|---|
| `network_mode: host`, `ipc: host`, `/dev/shm` mount | DDS discovery with other machines (real FR3) and FastDDS shared memory without crashes |
| `privileged: true`, `/dev:/dev` mount | USB devices (RealSense, QB SoftHand, grippers) are visible without extra `--device` flags |
| `ulimits` (`memlock`, `rtprio`), `cap_add: SYS_NICE, IPC_LOCK` | real-time scheduling for a Franka driven by `libfranka` on this machine (necessary, not sufficient: the host also needs PREEMPT_RT) |
| `ROS_DOMAIN_ID=30`, `RMW_IMPLEMENTATION=rmw_fastrtps_cpp` | must match any other machine in the ROS graph, e.g. the real FR3's RT PC |
| `IGN_IP=127.0.0.1`, `GZ_IP=127.0.0.1` | without them the Gazebo GUI cannot find its server under host networking and stays empty |
| `OGRE_RTT_MODE`, `MESA_GL*_OVERRIDE` | rendering for RViz/Gazebo in the container |
| PulseAudio socket mounts | microphone for the voice interface |
| `ollama_models` volume | LLM model cache, survives container re-creation and stays out of git |
| `entrypoint.sh` | starts `ollama serve` (log in `/tmp/ollama.log`), pulls `gemma4:12b` (or `LLM_APP_MODEL`) if missing, sources ROS and the workspace |

## Day-to-day container commands

```bash
docker compose up -d                                   # start
docker compose down                                    # stop and remove the container
docker restart arise_v1               # clean slate: kills every ROS node
docker exec -it arise_v1 bash         # shell
docker compose logs -f                                 # entrypoint/Ollama output
docker compose build --no-cache                        # rebuild the image from scratch

# one-shot command from the host
docker exec arise_v1 bash -c \
  "source /opt/ros/humble/setup.bash && source ~/ros2_ws/install/setup.bash && ros2 node list"
```

A container created from an older `docker-compose.yml` keeps its old environment: after pulling
changes to that file, run `docker compose up -d` again so the container is re-created.
