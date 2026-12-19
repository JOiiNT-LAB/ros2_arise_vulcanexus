# vision

## Overview
Groups the vision-related packages of the workspace. Only the first-party package `arise_handeye` is documented here: it solves the hand-eye (end-effector -> camera) calibration from captured arm and ArUco marker poses. The other directories under `vision/` (`realsense-ros`, `aruco_ros`) are vendored upstream code and out of scope for this contract.

## Subdirectories & Boundaries
- arise_handeye: [./arise_handeye/README.md](./arise_handeye/README.md) - ament_python package `hand_eye_calibration_ros2` with the `hand_eye_calibration_node` console script (services `/calibration_take_pose`, `/calibrate`; writes calibration YAML, optionally publishes `/tf_static`). Its node, parameters and invariants are in [./arise_handeye/hand_eye_calibration_ros2/README.md](./arise_handeye/hand_eye_calibration_ros2/README.md).
