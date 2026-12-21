# ARISE v2 on Jazzy: validation against v1

Measured on 2026-12-19 on `arise-v2`, in the Jazzy image `arise_v2:jazzy` (Vulcanexus Jazzy 4.5.0,
Gazebo Harmonic, `franka_ros2` v3.6.2, `libfranka` 0.20.5), FR3 simulated. Same checks and scripts
as [the v1 baseline](validation-v1-baseline.md), with fewer repetitions (marked below).

| Submodule | Commit |
|---|---|
| arise_arm_controller | `3532082` |
| arise_llm_app | `584e730` |
| arise_object_locator | `c9dc91c` |
| arise_operator_web | `6199c0d` |
| arise_hand_gestures | `17f8a75` |
| arise_handeye | `f108d66` |

Run on `ROS_DOMAIN_ID=77` (never 30, the real FR3's), each demo on a freshly started simulation.

## What changed to get here

Only the simulation layer; the modules' logic is unchanged.

- `fr3.launch.py`: `gz sim`, `gz.msgs.*` bridges, controller types in the parameters file (the Jazzy
  spawner has no `--controller-type`).
- The simulated FR3 uses the **position** interface (`gazebo_effort: false`). Franka's effort plugin
  stops with `Failed to build the gravity compensation model: vector::reserve` on the apt
  ros2_control; Franka's own example stops the same way.
- `config/gz_ros_control.yaml`: `position_proportional_gain: 1.0`. With the default 0.1 the
  fingers close too slowly, the gripper action returns "stalled" before they move and the arm
  lifts without the cube (7-8 picks in 10). 3.0 also works but the wrist shakes.
- `grasp_cube` publishes its own pose (`PosePublisher`): Harmonic's world pose topic leaves the
  frame name empty.

## Results

| Check | v1 | v2 |
|---|---|---|
| Build | — | 25 packages, only Franka deprecation warnings |
| Unit and launch tests | functional tests pass, style checks fail | the same; Jazzy's flake8 also reports import order (`I100`) in 3 packages |
| Geometric pick | 10/10, lifted 11.9-12.8 cm, drift 14-16 mm | 10/10 (gain 3) and 5/5 (gain 1), lifted 12.7-12.8 cm, drift 4-7 mm |
| Locator accuracy, SAM 3 | 20/20, max error 1.0 mm, 0.20 s per call | 5/5, max error 0.7 mm, 0.69 s per call |
| Teach and replay, SAM 3 | 5/5, cube 7-13 mm from the zone centre | 1/1, 1 mm |
| Teach and replay, ArUco | 5/5, 6-20 mm | 1/1, 1 mm |
| Hand-eye calibration in Gazebo | 8/8 poses, 13 mm / 2° from the model | 8/8 poses, 14.6 mm / 1.0° from the model |
| Web chat | ok | ok ("apri la pinza" opens the gripper) |
| Sunrise interop | `push` closes and records, `circle` gives the status | the same (gestures published directly on the Sunrise topic) |
| Electrical cabinet in Isaac Sim (block 1: `ic60_1` → `slot_A1`) | 15/15 steps, clipped 0.3 mm and 6 mm from the slot (moved bench and panel) | teach 16/16 saves, clipped 1.7 mm; replay on a fresh Isaac 15/15, clipped 2.2 mm (bench and panel not moved). The first replay stopped at step 2: marker 31 detection 1.18 s old at the lock (max 0.5 s); the second went through |
| UR10e | not measured | not installed in v2 |

## Known differences

- The locator call is slower (0.69 s against 0.20 s); accuracy is the same.
- The position `GripperActionController` may still answer "stalled" before the fingers move;
  with gain 1.0 they close in time, so the pick is not affected.
- A finger driven to its 0.04 m limit stays stuck there and never closes again. The checks above
  opened to 7 cm (`pick_max_width_m`), but "apri la pinza" and the V gesture opened to 8 cm, so in
  the teach sequence every close stalled at 0.040 (found on 2026-12-21). `fr3.yaml` now opens the
  simulated hand to 7.8 cm (`franka_hand_open_width_m`): open/close 3/3.
- `LaunchConfigurationEquals` is deprecated in Jazzy (warning only).
- The calibration demo overwrites the tracked `calibration_results/hand_eye_calibration_ws_results.yaml`,
  as in v1: restore it with `git checkout --` afterwards.
- Isaac Sim keeps its bundled ROS 2 Humble; the Jazzy stack talks to it over DDS (trajectories, gripper,
  camera, markers, object poses). Isaac needs the GPU for itself: with the LLM (`gemma4:12b`, 9 GB) and SAM 3
  (5.6 GB) loaded it ran at 0.26 real time and its rendering froze, so no marker was seen. Free it first:
  `ollama stop gemma4:12b`, `docker stop arise_sam3_server`.
- Not yet run with v2: the real FR3.
