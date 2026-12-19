# Real hardware

On a real robot the vendor driver runs on its own, and this workspace starts **only the control
stack**, directly (no Gazebo):

```bash
ros2 launch generic_arm_controller robot_vision_ik_traj_setup.launch.py robot:=<profile> [enable_realsense:=true]
```

Language and gesture control are not part of it. Start them in other terminals when needed:

```bash
ros2 launch arise_llm_app llm_app.launch.py               # chat and voice
ros2 launch arise_hand_gestures hand_gestures.launch.py   # webcam gestures, needs llm_app
```

- [Network](#network)
- [Franka FR3 (`fr3_real`): driver on a separate RT PC](#franka-fr3-fr3_real-driver-on-a-separate-rt-pc)
- [UR10e](#ur10e)
- [Franka FR3 driven from this machine](#franka-fr3-driven-from-this-machine)
- [After every session](#after-every-session)

## Network

All machines in the ROS graph must share `ROS_DOMAIN_ID=30` and
`RMW_IMPLEMENTATION=rmw_fastrtps_cpp` (both set in `docker-compose.yml`) and be on the same LAN.

| Robot | Robot IP | This PC |
|---|---|---|
| UR10e | `192.168.56.100` | `192.168.56.1` |
| Franka FR3 (FCI) | `172.16.0.3` (franka_bringup default) | on the robot's dedicated FCI network |

## Franka FR3 (`fr3_real`): driver on a separate RT PC

This is the setup in use. A dedicated real-time PC runs the Franka bring-up
(`franka_ros2 v0.1.8` / `libfranka 0.13.0`, pinned for the Control Box firmware, started with
`run_real.sh`). That version uses the old `panda_*` joint/link names, which is why `fr3_real`
uses its own profile and the local URDF package `franka_description_panda_legacy` (see
[its README](../ros2_ws/src/robots/franka/franka_description_panda_legacy/README.md)).
This machine needs no PREEMPT_RT kernel.

Things to know before you start:
- Poses are at the flange `panda_link8`, about 10 cm above the fingertips.
- The camera TF comes from `hand_eye_transform_fr3_real.yaml`; its accuracy is limited, see
  [hand-eye-calibration.md](hand-eye-calibration.md#current-status).

### Checklist, in order

1. **RT PC**: bring-up running, same `ROS_DOMAIN_ID`/`RMW_IMPLEMENTATION` as here.
2. **Check the link from this machine** before starting anything:
   ```bash
   ros2 node list     # controller_manager, joint_state_broadcaster, joint_trajectory_controller,
                      # robot_state_publisher, panda_gripper
   ros2 topic echo /joint_states --once
   ```
   If the arm nodes are missing but `panda_gripper` is there, the problem is on the RT PC side.
3. **Home the gripper**, once per bring-up (until then every gripper command fails with "out of range"):
   ```bash
   ros2 action send_goal /panda_gripper/homing franka_msgs/action/Homing "{}"
   ```
4. **Start the control stack**:
   ```bash
   ros2 launch generic_arm_controller robot_vision_ik_traj_setup.launch.py robot:=fr3_real enable_realsense:=true
   ```
5. **Optional, chat, voice and gestures**: `ros2 launch arise_llm_app llm_app.launch.py`, see the top of
   this page.
6. **Optional, RViz**: the real `/robot_description` references meshes this machine doesn't
   have; this publishes a local copy on a separate topic and opens RViz on it:
   ```bash
   ros2 launch franka_description_panda_legacy rviz_bridge.launch.py
   ```
7. **Teaching by hand**: hand-guiding is locked while `joint_trajectory_controller` is active.
   Either jog through `/target_cartesian_pose`, or switch only that controller off
   (gripper and state stay live) with teach mode:
   ```bash
   ros2 service call /set_teach_mode std_srvs/srv/SetBool "{data: true}"    # hand-guide and save poses
   ros2 service call /set_teach_mode std_srvs/srv/SetBool "{data: false}"   # before replaying
   ```
   It refuses while a sequence runs, and replaying is refused while it is on. The same switch
   is available from the chat ("enable teach mode") and as a gesture
   ([gesture-control.md](gesture-control.md)). It sends the same request as
   `ros2 control set_controller_state joint_trajectory_controller inactive|active`, which still
   works; if that command fails from this machine, so does teach mode.

## UR10e

The driver submodule is not checked out by default:

```bash
git submodule update --init ros2_ws/src/robots/ur/ur_robot_driver
# then rebuild, see installation.md
```

On the teach pendant: install the **External Control** URCap and set the host IP to
`192.168.56.1`. Then:

```bash
ros2 launch ur_robot_driver ur_control.launch.py \
  ur_type:=ur10e robot_ip:=192.168.56.100 launch_rviz:=true \
  initial_joint_controller:=joint_trajectory_controller
# start the External Control program on the pendant, then:
ros2 launch generic_arm_controller robot_vision_ik_traj_setup.launch.py robot:=ur10e enable_realsense:=true
```

> The `ur10e` profile sends goals to `/joint_trajectory_controller/follow_joint_trajectory`.
> The driver's usual default, `scaled_joint_trajectory_controller`, exposes a different action
> server, so either start the driver with `initial_joint_controller:=joint_trajectory_controller`
> as above, or point `action_server_name` at the scaled controller.
> `use_fake_hardware:=true` runs the driver without a robot, for a dry run.

The real UR10e has not been tested yet with this control stack.

## Franka FR3 driven from this machine

Possible in principle (`franka_ros2`/`libfranka` are in the workspace) but **not set up**: it
needs a PREEMPT_RT host kernel (the container's `ulimits`/`cap_add` alone are not enough,
`libfranka` times out over UDP), a recent Control Box firmware for the `fr3_*` naming, and a
profile for it (`fr3.yaml` is the simulation one). The driver command would be:

```bash
ros2 launch franka_bringup franka.launch.py robot_type:=fr3 robot_ip:=172.16.0.3 load_gripper:=true
```

## After every session

After `Ctrl+C`, check that everything really stopped (`ros2 node list`). If the launch terminal
was closed instead of stopped, child nodes can survive and later fight a new launch over the
same services; the sign is a warning about several nodes with the same name.
`docker restart ros2_humble_vulcanexus_v2` gives a clean state.
