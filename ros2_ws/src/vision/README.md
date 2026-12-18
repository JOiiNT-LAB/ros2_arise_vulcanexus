# vision

## Overview
Groups the vision-related packages of the workspace. Only the first-party package `handeye_ros2` is documented here: it solves the hand-eye (end-effector -> camera) calibration from captured arm and ArUco marker poses. The other directories under `vision/` (`realsense-ros`, `aruco_ros`) are vendored upstream code and out of scope for this contract.

## Subdirectories & Boundaries
- handeye_ros2: [./handeye_ros2/README.md](./handeye_ros2/README.md) - ament_python package `hand_eye_calibration_ros2`: `auto_calibrator` (finds the marker and moves the arm around it by itself, service `/auto_calibrate`) and the manual `hand_eye_calibration_node` (services `/calibration_take_pose`, `/calibrate`, `/calibration_reset`, all `std_srvs/Trigger`); both write the calibration YAML, launch file `hand_eye.launch.py`.
