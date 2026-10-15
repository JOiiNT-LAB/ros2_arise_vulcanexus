# Hand-eye diagnostics (legacy, kept as they were)

One-off scripts written while diagnosing the hand-eye calibration of the real FR3
(2026-08-31). They are **not** part of any ROS package and were copied here unchanged so they
are not lost (they used to live only in `/tmp` of the container).

For the everyday workflow use the tools of `generic_arm_controller` instead, which replace the
two main ones (`eval_capture.py` / `eval_calibs.py`) and work for every robot profile:

```bash
ros2 run generic_arm_controller capture_hand_eye  --robot fr3_real     # record a capture
ros2 run generic_arm_controller evaluate_hand_eye --capture <file> --robot fr3_real [--fit]
ros2 run generic_arm_controller install_hand_eye  --robot fr3_real --dry-run
```

## What each script answers

| Script | Question it answers |
|---|---|
| `marker_drift.py` | Does the (fixed) marker stay put in the base frame while the arm is moved by hand? The simple acceptance test of a calibration: a good one keeps it still, a wrong one makes it slide with the point of view |
| `drift_capture.py` | Same drift measure, and it records the raw samples (`/tmp/handeye_samples.json`) so the camera-flange transform can be re-estimated offline |
| `calib_inputs.py` | Which of the two inputs of the calibration node (robot pose, marker pose) is silent |
| `fk_vs_tf.py` | Does the FK of `fk_node` (`/fk_pose`) match the TF of `robot_state_publisher`? If not, the calibration is fed inconsistent arm poses and comes out systematically wrong |
| `aruco_freshness.py` | Does `/aruco_single/pose` really update, or does it repeat the same value while the camera moves? |
| `aruco_when_hidden.py` | Does `aruco_single` keep publishing when the marker is covered, and with which values? |

## Caveats

- They hard-code the **real robot** frames (`panda_link0` / `panda_link8`) and write to fixed
  `/tmp` paths: edit them for another robot, and copy the output out of `/tmp` if you want to
  keep it (a recreated container starts with an empty `/tmp`).
- Run them inside the container with the control stack (and the ArUco node) running.
- Their docstrings are in Italian, as written.
