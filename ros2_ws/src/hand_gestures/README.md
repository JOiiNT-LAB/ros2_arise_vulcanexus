# hand_gestures

Free-hand gesture control of the arm: a camera sees the operator's hand, MediaPipe recognizes
the gesture, and each gesture sends one or more commands (save pose, gripper, run the sequence,
teach mode) to the `llm_app` skill, which dispatches them to `generic_arm_controller` exactly
like typed or spoken commands.

How it fits the whole stack, the safety rules and the teaching workflow are in
[docs/gesture-control.md](../../../docs/gesture-control.md). This file covers the package.

## Run

```bash
ros2 launch hand_gestures hand_gestures.launch.py dry_run:=true publish_debug_image:=true  # tuning, nothing sent
ros2 launch hand_gestures hand_gestures.launch.py                                         # webcam /dev/video0
ros2 launch hand_gestures hand_gestures.launch.py start_camera:=false \
  image_topic:=/camera/camera/color/image_raw                                             # any rgb8/bgr8 image
```

It is also started by `enable_gestures:=true` in `arm_gz_bringup/bringup.launch.py` and
`generic_arm_controller/robot_vision_ik_traj_setup.launch.py`. Commands need the `llm_app` skill
(`enable_llm:=true`, the default); with `dry_run:=true` they are only logged.

| Argument | Default | Effect |
|---|---|---|
| `start_camera` | `true` | start `v4l2_camera` on `video_device` (640x480, rgb8, namespace `gesture_camera`) |
| `video_device` | `/dev/video0` | webcam device |
| `image_topic` | `/gesture_camera/image_raw` | image the detector reads (`rgb8` or `bgr8`) |
| `params_file` | `config/hand_gestures.yaml` | parameters of both nodes |
| `mapping_file` | `config/gesture_mapping.yaml` | gesture -> intents |
| `dry_run` | `false` | log the intents instead of sending them |
| `publish_debug_image` | `false` | publish `/hand_gesture_detector/debug_image` (hand skeleton + gesture) |

## Nodes

### `hand_gesture_detector`

MediaPipe Tasks Gesture Recognizer (canned model, one hand, VIDEO mode) on `image_topic`. It
reports what it sees on every processed frame, in the ros4hri format; it sends no commands.

| Topic | Type | Content |
|---|---|---|
| `/humans/bodies/<body_id>/gesture` | `hri_msgs/Gesture` | gesture and handedness, only on frames with a hand |
| `/humans/bodies/tracked` | `hri_msgs/IdsList` | `[body_id]` when a hand is visible, else empty |
| `~/debug_image` | `sensor_msgs/Image` | optional |

| Parameter | Default | Meaning |
|---|---|---|
| `model_path` | `/opt/mediapipe/gesture_recognizer.task` | model, downloaded into the image by the Dockerfile |
| `max_rate_hz` | `15.0` | frames processed per second at most (about 20 ms each on a laptop CPU) |
| `min_score` | `0.7` | weaker classifications are published as `OTHER` |
| `min_hand_confidence` | `0.5` | MediaPipe hand detection/presence/tracking thresholds |
| `body_id` | `operator` | ros4hri id in the topic names |
| `image_is_mirrored` | `false` | MediaPipe labels hands as in a selfie image; this fixes the handedness |

Recognized gestures (MediaPipe category -> `hri_msgs/Gesture` constant): `Closed_Fist` ->
`CLOSED_FIST`, `Open_Palm` -> `OPEN_PALM`, `Pointing_Up` -> `POINTING_UP`, `Thumb_Down` ->
`THUMB_DOWN`, `Thumb_Up` -> `THUMB_UP`, `Victory` -> `VICTORY`, `ILoveYou` -> `LOVE`.

The image is decoded without `cv_bridge`: the system `cv_bridge` and `cv2` are built for
NumPy 1.x and fail to import next to NumPy 2.x. `mediapipe`, `opencv-contrib-python` and a pip
`matplotlib` (MediaPipe imports it at start-up; the apt one is NumPy 1.x as well) come from pip.

### `gesture_commander`

Subscribes to `gesture_topic` and `/teach_mode`, sends goals to the `/skill/llm_app` action and
publishes `~/state` (`std_msgs/String`, latched): `idle`, `armed: ... (N s)`, `busy: ...`, or the
last outcome (`done: ...`, `FAILED: ...`, `Cancelled: ...`, `Not confirmed in time: ...`).

1. **Debounce** (`gesture_filter.py`): a gesture fires when held for `hold_time_s`, then not
   again until released (another gesture or no hand for `release_time_s`; shorter interruptions
   are ignored). At least `cooldown_s` between two events. No gesture message for
   `stale_after_s` counts as no hand.
2. **Mapping** (`command_mapping.py`): the gesture's intents are sent in order, each as a JSON
   goal (`{"intent": "save_pose", ...}`, `meta.caller = "gesture_commander"`); the sequence stops
   at the first failure (the skill's `error_code` is not `ROS_ENOERR`).
3. **Arm and confirm**: a gesture with `confirm: true` only arms its command, which runs if
   `confirm_gesture` follows within `confirm_window_s`. `cancel_gesture`, any other gesture or
   the timeout drop it.
4. **One command at a time**: gestures shown while a command runs are ignored. After
   `busy_timeout_s` without an answer the command is abandoned.

`teach_mode` intents may say `enable: toggle`: the commander sends the opposite of the state
latched on `/teach_mode`.

| Parameter | Default | Meaning |
|---|---|---|
| `gesture_topic` | `/humans/bodies/operator/gesture` | must match the detector's `body_id`; empty = no camera gestures |
| `sunrise_gesture_topic`, `sunrise_speech_topic` | empty (off) | Sunrise's `sunrise_msgs/Gesture` / `Transcription` (e.g. `/human/body/person1/gesture`): translated by `sunrise_events.py` to `sunrise:<gesture>`, `sunrise:touch:<touch>`, `sunrise:voice:<words>`; no debounce (already discrete), same mapping and arm-and-confirm. Needs `sunrise_msgs` sourced |
| `mapping_file` | package `config/gesture_mapping.yaml` | see below |
| `skill_action` | `/skill/llm_app` | |
| `hold_time_s`, `release_time_s`, `cooldown_s` | `0.6`, `0.3`, `1.0` | debounce |
| `stale_after_s` | `0.3` | |
| `busy_timeout_s` | `660.0` | longer than `llm_app`'s `execute_tasks` timeout (600 s) |
| `dry_run` | `false` | |

## Mapping file

```yaml
confirm_gesture: LOVE        # defaults
cancel_gesture: OPEN_PALM
confirm_window_s: 3.0
gestures:
  THUMB_UP:
    description: save the current pose (robot base)    # optional, used in logs and ~/state
    intents:
      - {intent: save_pose, save_mode: 0, task_name: gesture_pose, reference_frame: ""}
  POINTING_UP:
    confirm: true
    intents:
      - {intent: execute_tasks}
```

Intents are the `llm_app` ones (`save_pose`, `save_gripper`, `gripper`, `clear_poses`,
`execute_tasks`, `relock_marker`, `system_status`, `teach_mode`) with the same fields; see the
`llm_app` README. The file is validated at start-up, and the node refuses to start if:

- a key, gesture command or intent is unknown, or a list of intents is empty;
- `execute_tasks`, `clear_poses` or `teach_mode` is mapped without `confirm: true`;
- the confirm or cancel gesture also runs a command;
- `teach_mode` has no `enable: true | false | toggle`.

Gesture names are free strings, so other sources can reuse the commander with their own names.
`launch/sunrise_commander.launch.py` starts a second commander, `sunrise_commander`, that
subscribes directly to what Sunrise (ARISE FSTP experiment) publishes and maps it with
`config/sunrise_mapping.yaml`: see the interoperability demo in
[demos/sunrise_interop](../../../demos/sunrise_interop/README.md). `sunrise_msgs` is built from
the Sunrise repository in the image (`/opt/sunrise_ws`); without it the package still works,
only the Sunrise input is unavailable.

## Structure and tests

```
hand_gestures/
├── launch/hand_gestures.launch.py, sunrise_commander.launch.py
├── config/hand_gestures.yaml, gesture_mapping.yaml, sunrise_mapping.yaml
├── hand_gestures/
│   ├── detector_node.py, image_conversion.py, gesture_labels.py
│   └── commander_node.py, gesture_filter.py, command_mapping.py, sunrise_events.py
└── test/  test_image_conversion.py, test_gesture_labels.py, test_gesture_filter.py,
           test_command_mapping.py, test_sunrise_events.py + ament linters
```

```bash
colcon test --packages-select hand_gestures && colcon test-result --verbose
python3 -m pytest -p no:anyio src/hand_gestures/test/
```

The pure modules need no ROS; `test_gesture_labels` also checks the constants against
`hri_msgs` when it is installed.
