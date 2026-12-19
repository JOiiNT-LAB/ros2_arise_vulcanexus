# Gesture control

Teach and replay a task with free-hand gestures in front of a camera: no keyboard, no wearable.
A gesture saves the pose, closes or opens the gripper, switches hand-guiding on the real FR3,
or replays the sequence.

This page covers how it fits the stack, the gestures, the safety rules and the teaching
workflow. Nodes, topics, parameters and the mapping file format are in the
[`arise_hand_gestures` README](../ros2_ws/src/arise_hand_gestures/README.md).

## How it works

```
webcam ─► v4l2_camera ─► hand_gesture_detector ─► /humans/bodies/operator/gesture (hri_msgs/Gesture)
                         (MediaPipe)                      │
                                                          ▼
                     gesture_commander  (debounce, gesture → intents, arm and confirm)
                          │  JSON intent, meta.caller = gesture_commander
                          ▼
                 action /skill/llm_app ─► ServiceDispatcher ─► arise_arm_controller services
```

- The detector only reports what it sees, in the ros4hri format (`hri_msgs/Gesture`), so any
  ros4hri-aware component can use it.
- The commander is a client of the same `llm_app` skill as the chat and the voice node. Its
  requests skip the language part (they are already intents) but go through the same
  dispatcher, service checks and IK safety limits. That is why gesture control needs
  `llm_app` running (in simulation `enable_llm:=true`, the default).
- Gestures and typed or spoken commands can be mixed freely.

## Start it

```bash
# simulation (gestures from the laptop webcam drive the simulated arm)
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_gestures:=true
# real robot, one terminal each: control stack, llm_app, gestures
ros2 launch arise_arm_controller robot_vision_ik_traj_setup.launch.py robot:=fr3_real
ros2 launch arise_llm_app llm_app.launch.py
ros2 launch arise_hand_gestures hand_gestures.launch.py
# tuning: nothing is sent, the hand skeleton is published for rqt_image_view
ros2 launch arise_hand_gestures hand_gestures.launch.py dry_run:=true publish_debug_image:=true
```

By default this starts a `v4l2_camera` on `/dev/video0`. To use another camera (e.g. the
RealSense), launch `hand_gestures.launch.py` yourself with `start_camera:=false image_topic:=...`.

Watch what the commander is doing: `ros2 topic echo /gesture_commander/state` shows `armed: ...`
with the seconds left to confirm, `busy: ...`, and the outcome of the last command. Its log
shows the same.

## Gestures

Default mapping (`arise_hand_gestures/config/gesture_mapping.yaml`, editable):

| Gesture | Effect | Confirm |
|---|---|---|
| 👍 thumb up | save the current pose (relative to the robot base) | no |
| ✊ closed fist | close the gripper and record that step | no |
| ✌️ victory | open the gripper and record that step | no |
| ☝️ pointing up | **arm** "run the saved sequence" | yes |
| 👎 thumb down | **arm** "toggle teach mode" (real FR3 only) | yes |
| 🤟 "I love you" | **confirm** the armed command, within 3 s | – |
| ✋ open palm | cancel the armed command | – |

A gesture fires when it is held still for about 0.6 s, then not again until the hand changes
or leaves the image. One command runs at a time: gestures made while it runs are ignored.

The confirm window is shorter than it looks: no gesture fires during the first second after
arming (`cooldown_s`) and 🤟 must then be held 0.6 s, so switch to 🤟 as soon as `armed: ...`
appears. If it keeps expiring, raise `confirm_window_s` in the mapping file (restart the launch,
no rebuild).

To save marker-relative poses instead, set `save_mode: 1` and `reference_frame: aruco_marker` on
the thumb-up intent. Clearing the saved poses and re-locking the marker are deliberately not
mapped: use the chat or the voice for those.

## Safety

- **Gestures are not a safety function.** A gesture cannot stop a sequence that is running
  (there is no stop gesture; from another terminal, type `stop` in the chat or call `/stop_sequence`). Keep the robot's emergency stop at hand, as with any other
  command source.
- Anything that moves the arm on its own or deletes data (`execute_tasks`, `clear_poses`,
  `teach_mode`) must be armed and then confirmed with a second, different gesture. The
  commander refuses to start with a mapping that breaks this rule.
- The open palm, the hand shape most often shown by accident, only cancels.
- Gesture commands pass the same checks as any other command: base frame, NaN, maximum joint
  step and speed in the IK, and the `llm_app` field validation.
- Teach mode is refused while a sequence runs, and a sequence is refused while teach mode is
  on.

## Trying it in simulation

The simulated arm can't be guided by hand, so move it between saves by publishing a flange pose
(`fr3_link8`) in the base frame, keeping the current orientation (read it from `/fk_pose`):

```bash
ros2 topic pub --once /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'fr3_link0'}, pose: {position: {x: 0.45, y: 0.2, z: 0.4}, orientation: {x: 0.9239, y: -0.3827, z: 0.0, w: 0.0}}}"
```

Then 👍 to save it, ✊ / ✌️ for the gripper, and ☝️ then 🤟 to replay. The sequence is the whole
`ros2_ws/src/task_result/robot_poses_ws.json`, including poses saved earlier on the real robot;
marker-relative ones fail in Gazebo (outside `world:=pick_demo.sdf`) and stop the replay there.
Clear the sequence first, or edit the file by hand: the saving node reads it again at every save,
so hand edits are kept.

## Teaching by demonstration on the real FR3

With the three launches for the real robot running ([Start it](#start-it)) and the camera seeing the operator:

1. 👎 then 🤟: teach mode ON. `joint_trajectory_controller` is deactivated and the arm can be
   guided by hand.
2. Guide the arm to a waypoint, then 👍 to save the pose. Repeat for each waypoint.
3. ✊ / ✌️ where the gripper must close / open. It moves now and the step is recorded.
4. 👎 then 🤟: teach mode OFF. The controller is active again and holds the current position.
5. ☝️ then 🤟: replay the sequence.

The same switch is available as a service and from the chat ("enable teach mode", "disattiva la
guida manuale"):

```bash
ros2 service call /set_teach_mode std_srvs/srv/SetBool "{data: true}"
```

It uses the same `SwitchController` request as
`ros2 control set_controller_state joint_trajectory_controller inactive`, so it works whenever
that command does from this machine (see [real-hardware.md](real-hardware.md)). In simulation
and on the UR10e there is no teach mode: the request is refused.

## Relation to Sunrise (ARISE)

This feature brings the interaction of
[Tactigon-Sunrise](https://github.com/TactigonTeam/Tactigon-Sunrise), the ARISE FSTP experiment
by Next Industries, to this stack: teaching and replaying a robot task with gestures, through
the ARISE middleware (Vulcanexus/ROS 2, ros4hri messages, std_skills skills).

The interaction design is reused; the code is not:

- Sunrise's gestures come from the Tactigon Skin wearable; here they come from a camera, with
  no device to wear.
- Sunrise's camera node only detects a fingertip pointing at an ArUco marker, not gestures.
  It also relies on `cv_bridge` and the legacy MediaPipe API, which do not work next to the
  NumPy 2.x this container needs.
- Sunrise's mission controller (teach / repeat) duplicates the task saving and executor
  nodes here, which already record and replay sequences.

Sunrise itself can drive the arm through the middleware, unmodified, in its own Jazzy
container: see the interoperability demo in
[demos/sunrise_interop](../demos/sunrise_interop/README.md), which uses Sunrise's mock instead
of the wearable.

To add the Tactigon wearable itself later:

- `tactigon-gear` 5.4+ needs Python 3.12: the v2 Jazzy container has it (not tried yet); the v1
  Humble container (Python 3.10) cannot run it.
- The 5.3.x releases that accept Python 3.10 pin scikit-learn and pandas builds for NumPy 1.x,
  which would break Pinocchio in v1. They also have no voice support.
- The route is the demo's: in the Sunrise Jazzy container, run the wearable driver
  (`sunrise_tactigon`, which needs `tactigon-gear` and BLE access) instead of the mock. The
  robot side does not change.
