# Sunrise ↔ arm stack: ARISE interoperability demo

Shows two components from different ARISE partners working together through the middleware,
with no change to either:

- **Sunrise** ([Tactigon-Sunrise](https://github.com/TactigonTeam/Tactigon-Sunrise), Next
  Industries, ARISE FSTP experiment) runs as published, in its own **ROS 2 Jazzy** container.
- **This project's arm stack** runs in its own container: **ROS 2 Humble** in v1, Jazzy in v2
  (`ros2_jazzy_vulcanexus_v3`; the Humble-specific notes below then do not apply).
- They talk over **DDS (Vulcanexus / Fast DDS)** on the same host network and domain. Sunrise
  publishes its own messages (`sunrise_msgs`), our stack subscribes to them directly and
  translates them into its own interface, and a Sunrise gesture, touch or voice phrase moves the
  robot.

No Tactigon wearable is needed: Sunrise ships a mock GUI (`sunrise_mock`) that publishes
exactly the messages the wearable's driver publishes. With a wearable, its driver
(`sunrise_tactigon`) would replace the mock and nothing on the robot side would change.

```
┌─ sunrise_demo container (Jazzy) ─────────┐        ┌─ ros2_humble_vulcanexus_v2 (Humble) ───────────────┐
│ sunrise_mock  (Sunrise code, unmodified) │  DDS   │ sunrise_commander (arise_hand_gestures)                  │
│   ├─► /human/body/person1/gesture        │ ─────► │   sunrise_msgs → gesture name → mapping → intent   │
│   └─► /human/voices/person1/livespeech   │        │   └─► /skill/llm_app ─► arm controller ─► arm      │
└──────────────────────────────────────────┘        └────────────────────────────────────────────────────┘
```

## What is whose

| Piece | Origin |
|---|---|
| `sunrise_mock`, `sunrise_msgs`, `comau_msgs` | Sunrise, cloned at commit `867a9df` and built as is |
| `Dockerfile`, `docker-compose.yml` (this folder) | demo packaging of Sunrise: pinned base image, only the packages the mock needs |
| `sunrise_msgs` in the main image (`/opt/sunrise_ws`) | the same Sunrise packages, built in the main Dockerfile so our side can read the messages |
| `sunrise_commander` launch, `sunrise_events.py`, `sunrise_mapping.yaml` | `arise_hand_gestures` package: the translation into our interface, with the same commander as the camera gestures |
| `/skill/llm_app`, controller services | this project, unchanged |

Sunrise's own messages cross from Jazzy to Humble unchanged: there is no adapter in between. The
translation happens on our side, in `arise_hand_gestures/sunrise_events.py`:

| Sunrise message | Gesture name in the mapping |
|---|---|
| `Gesture {type: 0 (HAND), payload: "pull"}` | `sunrise:pull` |
| `Gesture {type: 1 (TOUCH), payload: "SINGLE_TAP"}` | `sunrise:touch:SINGLE_TAP` |
| `Transcription {path: [run, job, one], timeout: false}` | `sunrise:voice:run_job_one` |

## Run it

1. **Robot side** (main container), e.g. the FR3 simulation, then the Sunrise commander in a
   second terminal:
   ```bash
   ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3
   ros2 launch arise_hand_gestures sunrise_commander.launch.py      # add dry_run:=true to only log
   ```
   `sunrise_msgs` must be sourced (`/opt/sunrise_ws/install/setup.bash`): the image's
   entrypoint and `.bashrc` do it.
2. **Sunrise side** (on the host, from this folder):
   ```bash
   xhost +local:docker
   docker compose up --build        # opens the "Tactigon Mock" window
   ```
3. **In the mock window**, type the gesture name in "Gesture/Touch" and press **HAND** or
   **TOUCH**, or fill the transcription and press **Send Transcription**:

   | Mock input | Robot |
   |---|---|
   | `up` + HAND | saves the current pose |
   | `push` / `pull` + HAND | closes / opens the gripper and records it |
   | `circle` + HAND | system status (answer in the commander log) |
   | `twist` + HAND, or transcription path `run,job,one` | **arms** "run the saved sequence" |
   | `SINGLE_TAP` + TOUCH | **confirms** the armed command (within 10 s) |
   | `TWO_FINGER_TAP` + TOUCH | cancels it |

   Follow it with `ros2 topic echo /sunrise_commander/state` in the main container, and check the
   link with `ros2 topic info -v /human/body/person1/gesture` (type `sunrise_msgs/msg/Gesture`,
   publisher in the Sunrise container, subscriber `sunrise_commander`). The mapping is
   `ros2_ws/src/arise_hand_gestures/config/sunrise_mapping.yaml`; the arm-and-confirm rules are the
   ones of the camera gestures (see [docs/gesture-control.md](../../docs/gesture-control.md)).

Stop with `docker compose down`.

## Notes

- Both sides must use the same `ROS_DOMAIN_ID` (30 by default, as the main container) and
  `rmw_fastrtps_cpp`. **Domain 30 is also the real FR3's**: with the `fr3_real` stack running,
  Sunrise events move the real robot. Set `ROS_DOMAIN_ID` on both sides to keep a demo apart.
- Don't set `ROS_LOCALHOST_ONLY`: Humble and Jazzy handle it differently and the two
  containers then don't discover each other.
- The Humble side logs `sequence size exceeds remaining buffer` while the Jazzy container is up,
  and shows the Sunrise node as `_NODE_NAME_UNKNOWN_`: Fast DDS 2.6 (Humble) does not parse
  some discovery data of 2.14 (Jazzy). The messages themselves arrive intact.
- Sunrise's own Dockerfile does not build any more: its base image is not pinned and now has a
  Debian NumPy that pip cannot upgrade for `tactigon-gear`, which only the real wearable needs.
  This demo pins the base image (`jazzy-base-4.5.0`) and builds only what the mock needs.
- `sunrise_msgs/package.xml` declares no `<build_type>`, so colcon builds it as a plain CMake
  package: the messages work, but `ros2 interface show` does not find them.
