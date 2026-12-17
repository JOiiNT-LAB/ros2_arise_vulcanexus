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

It is also started by `enable_gestures:=true` in `arm_gz_bringup/bringup.launch.py`
(simulation). Commands need the `llm_app` skill running
(`ros2 launch llm_app llm_app.launch.py`; in simulation `enable_llm:=true`, the default); with `dry_run:=true` they are only logged.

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
   goal (`{"intent": "save_pose", ...}`, `meta.caller` = the node name (`gesture_commander`, or `sunrise_commander` under `sunrise_commander.launch.py`)); the sequence stops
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
only the Sunrise input is unavailable. Launch arguments: `gesture_topic`, `speech_topic`, `mapping_file`, `dry_run`.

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

## Interface

- Executables (`setup.py:entry_points`): `hand_gesture_detector` (`detector_node.py:main`) and `gesture_commander` (`commander_node.py:main`).
- Launch files: `launch/hand_gestures.launch.py` (optional `v4l2_camera` + detector + commander) and `launch/sunrise_commander.launch.py` (a commander named `sunrise_commander`, Sunrise input only).
- Published: `/humans/bodies/<body_id>/gesture` (`hri_msgs/Gesture`), `/humans/bodies/tracked` (`hri_msgs/IdsList`), `~/debug_image` when `publish_debug_image` is set [`detector_node.py:HandGestureDetector`]; `~/state` (`std_msgs/String`, transient local) [`commander_node.py:GestureCommander`].
- Subscribed: `image_topic` (`sensor_msgs/Image`, `rgb8`/`bgr8`), `gesture_topic`, `/teach_mode` (`std_msgs/Bool`, transient local), optional `sunrise_gesture_topic` / `sunrise_speech_topic`.
- Action client: `skill_action` (default `/skill/llm_app`, type `llm_app_skill_msgs/action/LlmApp`) [`commander_node.py:GestureCommander._send_next`].
- Pure modules (no ROS): `gesture_filter.GestureFilter`, `command_mapping.{load_mapping, parse_mapping, resolve_intent, CommandMapper}`, `gesture_labels`, `image_conversion.image_to_rgb`, `sunrise_events.{gesture_event, speech_event}`.
- Config: `config/hand_gestures.yaml`, `gesture_mapping.yaml`, `demo_mapping.yaml`, `sunrise_mapping.yaml`.
- Depends on the [`llm_app_skill_msgs`](../llm_app/llm_app_skill_msgs/README.md) action definition.

## Invariants

- The mapping is validated at load: unknown keys or intents (`KNOWN_INTENTS`), empty intent lists, `execute_tasks` / `clear_poses` / `teach_mode` without `confirm: true` (`REQUIRES_CONFIRM`), a confirm or cancel gesture that also runs a command, equal confirm and cancel gestures, and `teach_mode` without `enable` of `true`, `false` or `toggle` all raise `ValueError` [`command_mapping.py:parse_mapping`]. Gesture names are not validated: a typo such as `THUMB_UPP` loads silently and never fires.
- A gesture fires once per deliberate hold: `hold_time_s`, release after `release_time_s`, and at least `cooldown_s` between events [`gesture_filter.py:GestureFilter.update`].
- Arming lasts until the next gesture or `confirm_window_s`; any gesture other than confirm drops what was armed [`command_mapping.py:CommandMapper.on_gesture`, `tick`].
- One command at a time: gestures arriving while busy are ignored; the sequence stops at the first intent whose `error_code` is not `ROS_ENOERR` [`commander_node.py:_handle_event`, `_on_result`].
- The detector only reports gestures, it never sends commands. Detections below `min_score` become `OTHER` [`gesture_labels.py:from_mediapipe`].
- Images are decoded without `cv_bridge`; only `rgb8` and `bgr8` are accepted [`image_conversion.py:SUPPORTED_ENCODINGS`].
- `gesture_labels.HRI_GESTURES` duplicates the `hri_msgs/Gesture` constants and must stay in sync (checked by `test/test_gesture_labels.py`).

## Side Effects

- Reads the MediaPipe model at `model_path`; the detector raises `FileNotFoundError` if it is missing [`detector_node.py:HandGestureDetector.__init__`].
- Reads the mapping YAML at start-up [`command_mapping.py:load_mapping`].
- Sends JSON goals to the `llm_app` skill, which drives the arm and gripper; `dry_run` only logs them [`commander_node.py:_send_next`].
- The commander raises `RuntimeError` at start-up if a Sunrise topic is set and `sunrise_msgs` is not installed [`commander_node.py:GestureCommander.__init__`].
- `hand_gestures.launch.py` can start `v4l2_camera_node` on `video_device`.

## Verification

- Run: `colcon test --packages-select hand_gestures && colcon test-result --verbose`
- Run: `python3 -m pytest -p no:anyio src/hand_gestures/test/`
