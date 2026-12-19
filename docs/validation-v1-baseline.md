# ARISE v1 baseline (reference numbers for v2)

Measured on 2026-12-19 on `main` (main repo `01e66b5`), in the Humble image `ros2_arise:v2`, Gazebo
Fortress, FR3 simulated. Every v2 step must reach the same numbers (± simulation noise).

| Submodule | Commit on `main` |
|---|---|
| generic_arm_controller | `828a5e4` |
| llm_app | `2d658f6` |
| arise_object_locator | `c9dc91c` |
| arise_operator_web | `1a4502b` |
| handeye_ros2 | `6442080` |

## How it was run

- Tests: `colcon test --packages-select <package> --pytest-args -p no:anyio`, then `colcon test-result`.
- Simulations: `ROS_DOMAIN_ID=77 ROS_LOCALHOST_ONLY=1` (domain 30 is the real FR3). **Each demo on a freshly
  restarted simulation** (`docker restart ros2_humble_vulcanexus_v2`, then the bringup): after `pick_test` the cube
  stays in the hand, and a teach and replay demo started on the same simulation gives 0/5 because the cube is not in
  view when the poses are saved.
- Object locator: SAM 3 in the `arise_sam3_server` container (`docker compose --profile vision up -d`).

## Results

| Check | Command | Result |
|---|---|---|
| Unit and launch tests | `colcon test` (packages below) | all functional tests pass; 19 style checks fail |
| Locator accuracy, SAM 3 | `ros2 run arm_gz_bringup check_locator` (world `pick_demo_objects.sdf`, `enable_object_locator:=true`) | 20/20 within 5 mm and 3°, max error 1.0 mm, 0.20 s per call |
| Geometric pick | `pick_test.py 10` (same world) | 10/10 lifted (11.9-12.8 cm), drift in the descent 14-16 mm, 13 s each |
| Teach and replay, SAM 3 | `demo.py "al cubo rosso"`, every command through `/skill/llm_app` | 5/5, cube 7-13 mm from the zone centre |
| Teach and replay, ArUco | `demo.py "al marker"`, world `pick_demo.sdf`, `marker_id:=26 marker_size:=0.05`, a subscriber on `/aruco_single/pose` | 5/5, cube 6-20 mm from the zone centre |
| UR10e bringup | `bringup.launch.py robot:=ur10e` | **not measured**: the UR10e demo is out of date and must be updated first |
| Hand-eye calibration in Gazebo | `calib_test.py` (8 poses tilted up to 15-30° around marker 26, world `pick_demo.sdf`), node with `robot_pose_topic:=/fk_pose ee_frame_id:=fr3_link8` | 8/8 poses captured, solved; vs the model (`fr3_link8` → `camera_link`): translation (49.2, -71.3, 22.5) mm against (45.4, -59.4, 18.7), about 13 mm off, rotation about 2° off. The small tilts limit the accuracy: the number is a reference to compare v2 with, not a quality figure (measured 2026-12-19 with the v1 package rebuilt on its own) |
| Sunrise interop | `demos/sunrise_interop` (Jazzy container) + `sunrise_commander`, domain 77 on both sides | `push` from the Sunrise container closes the gripper and records it; `circle` returns the system status (arm, gripper, camera OK) |

The ArUco replay was 5-10 mm on 2026-12-18; on this run the first replay ended at 20 mm (just under the 2 cm
threshold of the script) and the other four at 6-11 mm. Repeat it before comparing.

### Tests per package

| Package | Tests | Failed | Skipped | What fails |
|---|---|---|---|---|
| arise_object_locator | 24 | 0 | 0 | |
| arise_object_locator_msgs | 0 | 0 | 0 | |
| arise_operator_web | 14 | 0 | 0 | |
| arm_gz_bringup | 23 | 13 | 0 | flake8 (lines > 99) and pep257 in `scripts/goto_cube.py`, `launch/fr3.launch.py` |
| generic_arm_controller | 142 | 1 | 1 | pep257 |
| generic_arm_interfaces | 312 | 0 | 90 | |
| hand_eye_calibration_ros2 | 6 | 2 | 1 | flake8, pep257 |
| hand_gestures | 74 | 0 | 1 | |
| llm_app | 270 | 3 | 0 | flake8, pep257, copyright |
| llm_app_skill_msgs | 2 | 0 | 0 | |

All failures are style linters, none is a functional test. They are left as they are on `main`.

## Notes for the runs

- `arise_object_locator_msgs` failed to build with `--symlink-install` ("existing path cannot be removed: Is a
  directory") because it had been built without it: removing `build/` and `install/` of that package fixed it.
- The calibration node always writes `ros2_ws/calibration_results/hand_eye_calibration_ws_results.yaml`, which is
  tracked: `git checkout --` it after the test.
- The last step of `demo.py` (save relative to the green bottle) always fails: it is not part of the 5 replays.
