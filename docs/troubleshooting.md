# Troubleshooting

Symptom → cause → fix. Package-specific problems are also in the package READMEs
([`generic_arm_controller`](../ros2_ws/src/arise_arm_controller/README.md#troubleshooting),
[`llm_app`](../ros2_ws/src/arise_llm_app/arise_llm_app/README.md), [`arise_handeye`](../ros2_ws/src/vision/arise_handeye/README.md)).

- [Container and build](#container-and-build)
- [Launch and nodes](#launch-and-nodes)
- [Gazebo and RViz](#gazebo-and-rviz)
- [Motion and gripper](#motion-and-gripper)
- [Vision](#vision)
- [Real robots](#real-robots)

## Container and build

### A Python node crashes on `import pinocchio`
Segfault or undefined-symbol error in `fk_node` / `ik_trajectory_node`. **Cause**: robotpkg's
`/opt/openrobots` is in `PYTHONPATH` or `LD_LIBRARY_PATH` and shadows the pip `pin` package.
**Fix** (in the shell that launches):
```bash
export PYTHONPATH=$(echo $PYTHONPATH | tr ':' '\n' | grep -v openrobots | paste -sd:)
export LD_LIBRARY_PATH=$(echo $LD_LIBRARY_PATH | tr ':' '\n' | grep -v openrobots | paste -sd:)
```
and remove it from wherever it was made permanent. It belongs only in the full-build command,
see [installation.md](installation.md#full-build-first-time-or-after-touching-c-packages).

### `import cv2` / `cv_bridge` / `matplotlib` fails with "compiled using NumPy 1.x"
The apt `python3-opencv`, `cv_bridge` and `python3-matplotlib` are built for NumPy 1.x, and the
container has NumPy 2.x (needed by `pin`). The image installs pip `opencv-contrib-python` and
`matplotlib`, which shadow the apt ones; `cv_bridge` has no pip replacement, so new Python code
should decode `sensor_msgs/Image` itself (see `arise_hand_gestures/image_conversion.py`). Never
downgrade NumPy to fix it: that breaks Pinocchio.

### Full build fails on `libfranka` / `franka_gazebo_hardware`
Pinocchio C++ not found: the `/opt/openrobots` exports are missing from that build command
([installation.md](installation.md#full-build-first-time-or-after-touching-c-packages)).
`cannot find a tag in git` on `libfranka`: the container does not see the repo's `.git`, where the
submodules' git data live. `docker-compose.yml` mounts it read-only at `/home/rosuser/.git`; on an
older container, `docker compose up -d` to recreate it.

### Container won't start
`docker compose logs -f`. On a machine without an NVIDIA GPU, remove `runtime: nvidia` from
`docker-compose.yml`. If the image is broken: `docker compose build --no-cache`.

### FastDDS shared-memory errors / `Signal -6`
`ipc: host` and the `/dev/shm` mount in `docker-compose.yml` handle this. If it persists after
an old container: `docker compose down && docker compose up -d`.

## Launch and nodes

### Duplicate node-name warnings, services answered by the wrong node, odd behaviour after a relaunch
Orphaned nodes from a previous launch (terminal closed instead of `Ctrl+C`) still run and serve
the same services. Check `ros2 node list` after every stop; `docker restart ros2_humble_vulcanexus_v2`
is the clean reset.

### Launch aborts with `FileNotFoundError: Calibration file not found`
There is no `hand_eye_transform_<robot>.yaml` for that `robot:=`. Install one
([hand-eye-calibration.md](hand-eye-calibration.md#3-install)) or, if the camera is part of the
robot model, set `hand_eye_tf_from_urdf: true` in the profile.

### `llm_app` can't reach the services / Ollama
`llm_app` starts 3 s after the control nodes; on a slow machine the services may not be up yet.
Ollama is started by the entrypoint: check `/tmp/ollama.log` and `ollama list` (needs `gemma4:12b`, or the model in `LLM_APP_MODEL`).
More in the [`llm_app` README](../ros2_ws/src/arise_llm_app/arise_llm_app/README.md).

## Gazebo and RViz

### Nothing on screen
On the host: `xhost +local:docker`. In the container: `echo $DISPLAY` must be set.

### The Gazebo window opens but stays empty
`IGN_IP`/`GZ_IP` must be `127.0.0.1` (set in `docker-compose.yml`; a container created before
that change doesn't have them: re-create it or `export IGN_IP=127.0.0.1 GZ_IP=127.0.0.1`). Don't
run two simulations at once.

### Camera topics exist but never publish
The world lacks the `Sensors` plugin. Use `arm_gz_bringup/worlds/empty_camera.sdf` or add the
plugin to your world.

### FR3 sim: `gravity_compensation_example_controller` fails to activate
Expected and harmless (it needs a force/torque interface the sim doesn't have).
`joint_state_broadcaster` and `joint_trajectory_controller` are what matter.

### FR3 sim: controllers active but the arm doesn't move
`gz_ros2_control` accepts a `position` command interface for the FR3 without moving it.
`fr3_controllers_gz.yaml` must use `effort` + PID gains; don't switch it back to `position`.

## Motion and gripper

### The arm doesn't move after publishing on `/target_cartesian_pose`
Read the `ik_trajectory_node` log (also on `/ik_action_result_reason`). Typical causes:
- `frame_id` is not the profile's `base_frame` (`base_link`, `fr3_link0`, `panda_link0`): the IK
  never transforms poses, it refuses them;
- a joint would travel more than `max_joint_step_rad`: approach through an intermediate pose;
- the pose is unreachable and the IK doesn't converge;
- no action server: `ros2 action list` must show the profile's `action_server_name`.

### `/execute_saved_tasks` returns `success: false`
The sequence stopped at a failed step; the response message says which one and why, and the
following steps were not executed. For marker-relative waypoints, also check the marker was
seen (see Vision).

### Real FR3 gripper fails with "out of range"
The gripper has not been homed since the bring-up started:
`ros2 action send_goal /panda_gripper/homing franka_msgs/action/Homing "{}"`.

## Vision

### Marker-relative save or replay fails
- The marker must be in view, farther than 0.20 m from the camera, and detected within the
  last 0.5 s (`marker_min_reliable_distance_m`, `marker_max_tf_age_s`).
- Check the detector: `ros2 topic echo /aruco_single/pose`. Right `marker_id`/`marker_size`?
  Right image topic? (UR10e sim: [override the topics](robots-and-simulation.md#ur10e-ur10elaunchpy).)
- The object was moved after the lock: `ros2 service call /relock_marker std_srvs/srv/Trigger "{}"`.

### Marker-relative poses are off by 1–3 cm on the real FR3
Known limit of the current hand-eye calibration, see
[hand-eye-calibration.md](hand-eye-calibration.md#current-status).

### Hand gestures: nothing happens
Check the chain one step at a time ([gesture-control.md](gesture-control.md)):
`ros2 topic hz /gesture_camera/image_raw` (camera: `/dev/video0` exists in the container?),
`ros2 topic echo /humans/bodies/operator/gesture` while showing a gesture (detector; with
`publish_debug_image:=true` look at `/hand_gesture_detector/debug_image`), then
`ros2 topic echo /gesture_commander/state` (commander). `FAILED: ... skill not available` means
`llm_app` is not running (`enable_llm:=true` in simulation, `ros2 launch arise_llm_app llm_app.launch.py`
on a real robot). A gesture is ignored while a command runs, and the
risky ones only arm: confirm with 🤟 within 3 s. `FileNotFoundError: Gesture model not found`:
the image predates the gesture support, rebuild it.

### RealSense not found
`lsusb | grep RealSense` on the host, and `ros2 run realsense2_camera list_devices` (or the
driver log) in the container. The container already mounts `/dev`; a camera plugged in after the
container started may need a `docker restart`.

## Real robots

### Real FR3: no `/joint_states`, arm nodes missing
DDS discovery: same `ROS_DOMAIN_ID` (30) and `RMW_IMPLEMENTATION` on both machines, same LAN.
If only `panda_gripper` is visible, the problem is on the RT PC side.

### Real FR3: can't move the arm by hand
`joint_trajectory_controller` locks hand-guiding: turn teach mode on
(`/set_teach_mode`, the chat or the 👎 + 🤟 gesture) while teaching, see
[real-hardware.md](real-hardware.md#checklist-in-order). `/execute_saved_tasks` refuses to run
until teach mode is off again.

### Franka FCI timeouts (driver on this machine)
The host kernel must be PREEMPT_RT (`uname -a`), the container settings alone are not enough,
and the robot must be reached on its dedicated network (`172.16.0.3`).

### UR10e: no connection
`ping 192.168.56.100`; the External Control program must be running on the pendant with host IP
`192.168.56.1`; check the controller name matches the profile
([real-hardware.md](real-hardware.md#ur10e)).
