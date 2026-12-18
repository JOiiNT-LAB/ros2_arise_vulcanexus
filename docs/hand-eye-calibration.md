# Hand-eye calibration

The camera is mounted on the arm (eye-in-hand). Every marker-relative pose goes
through the transform **flange → camera**, so an error there moves every taught pose
by the same amount. This page ties together the three packages involved.

| Step | Tool | Package |
|---|---|---|
| Solve the calibration (automatic or manual) | `auto_calibrator`, `hand_eye_calibration_node` | [`handeye_ros2`](../ros2_ws/src/vision/handeye_ros2/README.md) |
| Record a test capture, score calibrations | `capture_hand_eye`, `evaluate_hand_eye` | [`generic_arm_controller`](../ros2_ws/src/generic_arm_controller/README.md#hand-eye-tools) |
| Install the result for a robot | `install_hand_eye` | [`generic_arm_controller`](../ros2_ws/src/generic_arm_controller/README.md#hand-eye-tools) |

- [Where the calibration lives](#where-the-calibration-lives)
- [Workflow](#workflow)
- [Acceptance criterion](#acceptance-criterion)
- [Current status](#current-status)

## Where the calibration lives

| File | Role |
|---|---|
| `ros2_ws/src/generic_arm_controller/generic_arm_controller/calibration_results/hand_eye_transform_<robot>.yaml` | **the one in use**, tracked in git, published as a static TF by `robot_vision_ik_traj_setup.launch.py`. Missing file → the launch aborts with `FileNotFoundError` |
| `ros2_ws/calibration_results/hand_eye_calibration_ws_results.yaml` | latest result written by the calibration node (not in use until installed) |
| `ros2_ws/calibration_results/captures/*.json` | test captures for `evaluate_hand_eye` |
| `ros2_ws/calibration_results/history/` | backups made by `install_hand_eye` |

Files present today: `hand_eye_transform_ur10e.yaml` (`tool0` → `camera_color_optical_frame`)
and `hand_eye_transform_fr3_real.yaml` (`panda_link8` → `camera_link`).

**The FR3 simulation uses the real robot's file.** `robot:=fr3` has no file of its own: its
profile sets `hand_eye_tf_from_urdf: true` and the simulated camera is placed in the robot
model by reading `hand_eye_transform_fr3_real.yaml`. Install for `fr3_real` and both follow;
`install_hand_eye` refuses `--robot fr3`. In simulation the camera is exactly where the file
says, so only the real robot can tell whether a calibration is good.

## Workflow

Everything runs in the container, with the control stack and the camera up for the robot
being calibrated (e.g. `robot:=fr3_real enable_realsense:=true`) and the marker fixed in the scene.

### 1. Solve

**Automatic** (recommended): jog the arm to a safe pose with the camera roughly towards the
marker, 30-60 cm away, then

```bash
# look first: planned poses on /hand_eye_auto_calibrator/planned_poses (PoseArray, RViz)
ros2 launch hand_eye_calibration_ros2 hand_eye.launch.py robot:=fr3_real start:=true dry_run:=true
# then run it (1-2 min), and follow it
ros2 launch hand_eye_calibration_ros2 hand_eye.launch.py robot:=fr3_real start:=true
ros2 topic echo /hand_eye_auto_calibrator/status
```

If the marker is not in view the arm looks around for it, then moves the camera around it
(every pose within 15 cm / 50° of the start pose), captures, solves and ends with **PASS/FAIL**
on the marker spread, the result file and the install command. It goes back to the start pose
and never installs. Stop: `ros2 service call /auto_calibrate_stop std_srvs/srv/Trigger`. It
checks no collisions: start from a pose with free space around, emergency stop at hand.

**Manual**: you move the arm, the node captures.

```bash
ros2 launch hand_eye_calibration_ros2 hand_eye.launch.py robot:=fr3_real mode:=manual
# for each pose: move the arm, let it settle, marker in view, then
ros2 service call /calibration_take_pose std_srvs/srv/Trigger
# at least 3 poses, more and with real rotation between them is better; then
ros2 service call /calibrate std_srvs/srv/Trigger
```

Each service answers with what happened. A capture is refused while the arm moves or with a
stale marker detection; `/calibrate` refuses when the rotations are almost all about one axis
(turning only joint 7 leaves the camera offset along it unmeasurable: tilt the wrist too).
Captures are kept across `/calibrate` calls; `/calibration_reset` drops them. Parameters and
details: [`handeye_ros2` README](../ros2_ws/src/vision/handeye_ros2/README.md).

### 2. Check it (recommended)

Record the fixed marker while the arm moves around it (by hand or through
`/target_cartesian_pose`, marker always in view), then score calibrations on that capture
without installing them:

```bash
ros2 run generic_arm_controller capture_hand_eye --robot fr3_real            # ~40 s, writes captures/<robot>_<date>.json
ros2 run generic_arm_controller evaluate_hand_eye --capture <capture.json> --robot fr3_real \
  ros2_ws/calibration_results/hand_eye_calibration_ws_results.yaml [--fit --write-fit best.yaml]
```

`--robot` adds the calibration in use to the comparison; `--fit` also computes the best
calibration the capture data can support.

### 3. Install

```bash
ros2 run generic_arm_controller install_hand_eye --robot fr3_real --dry-run   # show the change only
ros2 run generic_arm_controller install_hand_eye --robot fr3_real             # [--from file.yaml]
```

It checks the frames, refuses changes larger than 100 mm / 20° unless `--force`, backs up the
old file and writes the tracked source file through the `--symlink-install` chain: no rebuild
needed. Relaunch the stack, then commit the new `hand_eye_transform_<robot>.yaml`.

## Acceptance criterion

The marker is fixed, so with a good calibration its position in the base frame stays still
while the arm moves. `evaluate_hand_eye` measures that spread on each axis and exits with
code 1 when the first calibration listed exceeds `--max-spread-mm` (default **5 mm** over a
~250 mm arm motion).

## Current status

`fr3_real` (capture of 2026-08-31, `ros2_ws/calibration_results/captures/`): the file in use is
the best estimate those data support (RMS 7.3 mm) but the marker still moves by
**23 / 14.5 / 19.4 mm** on x / y / z, well above the 5 mm target. Expect errors of that order
on camera- and marker-relative poses until a new calibration passes the criterion.

`ur10e`: `hand_eye_transform_ur10e.yaml` predates the `camera_root_frame` convention and
publishes `tool0` → `camera_color_optical_frame`. With the real RealSense driver running, that
frame also gets the parent `camera_color_frame` from the driver's own TF tree: two parents for
one frame, and whichever arrives last wins, so the marker may become unreachable from the base.
In the UR10e simulation there is no conflict (the model has only `tool0` → `camera_link`).
Before using the real UR10e with the camera, recalibrate it so the result is published against
`camera_link`.

If a calibration comes out systematically wrong, check that the arm pose fed to the
calibration node agrees with the TF tree: with the arm still, `ros2 topic echo /fk_pose --once`
must match `ros2 run tf2_ros tf2_echo <base_frame> <end_effector_frame>` (e.g. `panda_link0`
`panda_link8`). Also check that both inputs are alive: `ros2 topic hz /fk_pose` and
`ros2 topic hz /aruco_single/pose`.
