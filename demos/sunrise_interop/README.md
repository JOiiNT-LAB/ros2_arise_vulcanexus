# Sunrise ↔ arm stack: ARISE interoperability demo

Shows two components from different ARISE partners working together through the middleware,
with no change to either:

- **Sunrise** ([Tactigon-Sunrise](https://github.com/TactigonTeam/Tactigon-Sunrise), Next
  Industries, ARISE FSTP experiment) runs as published, in its own **ROS 2 Jazzy** container.
- **This project's arm stack** runs in its **ROS 2 Humble** container.
- They talk over **DDS (Vulcanexus / Fast DDS)** on the same host network and domain. A
  Sunrise event (a Tactigon gesture, a touch, or a voice phrase) moves the robot.

No Tactigon wearable is needed: Sunrise ships a mock GUI (`sunrise_mock`) that publishes
exactly the messages the wearable's driver publishes. With a wearable, its driver
(`sunrise_tactigon`) would replace the mock and nothing on the robot side would change.

```
┌─ sunrise_demo container (Jazzy) ────────────┐        ┌─ ros2_humble_vulcanexus_v2 (Humble) ──────────┐
│ sunrise_mock   (Sunrise code, unmodified)   │        │                                               │
│   └─► /human/body/person1/gesture           │        │                                               │
│       /human/voices/person1/livespeech      │  DDS   │                                               │
│ sunrise_adapter.py  (this demo)             │ ─────► │ sunrise_commander (hand_gestures)             │
│   └─► /sunrise/events  (std_msgs/String)    │        │   └─► /skill/llm_app ─► arm controller ─► arm │
└─────────────────────────────────────────────┘        └───────────────────────────────────────────────┘
```

## What is whose

| Piece | Origin |
|---|---|
| `sunrise_mock`, `sunrise_msgs`, `comau_msgs` | Sunrise, cloned at commit `867a9df` and built as is |
| `Dockerfile`, `start.sh`, `docker-compose.yml`, `sunrise_adapter.py` (this folder) | demo glue |
| `sunrise_commander` launch + `sunrise_mapping.yaml` | `hand_gestures` package, the same `gesture_commander` as the camera gestures |
| `/skill/llm_app`, controller services | this project, unchanged |

The adapter runs on the Sunrise side and republishes each event as a plain name on
`/sunrise/events`, so only `std_msgs/String` crosses from Jazzy to Humble. Sunrise's own
messages also cross correctly (checked while preparing the demo), but this way the Humble
workspace needs no Sunrise package.

## Run it

1. **Robot side** (main container), e.g. the FR3 simulation, then the Sunrise commander in a
   second terminal:
   ```bash
   ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3
   ros2 launch hand_gestures sunrise_commander.launch.py      # add dry_run:=true to only log
   ```
2. **Sunrise side** (on the host, from this folder):
   ```bash
   xhost +local:docker
   docker compose up --build        # opens the "Tactigon Mock" window
   ```
3. **In the mock window**, type the gesture name in "Gesture/Touch" and press **HAND** or
   **TOUCH**, or fill the transcription and press **Send Transcription**:

   | Mock input | Event | Robot |
   |---|---|---|
   | `up` + HAND | `sunrise:up` | saves the current pose |
   | `push` / `pull` + HAND | `sunrise:push` / `sunrise:pull` | closes / opens the gripper and records it |
   | `circle` + HAND | `sunrise:circle` | system status (answer in the commander log) |
   | `twist` + HAND | `sunrise:twist` | **arms** "run the saved sequence" |
   | transcription path `run,job,one` | `sunrise:voice:run_job_one` | **arms** "run the saved sequence" |
   | `SINGLE_TAP` + TOUCH | `sunrise:touch:SINGLE_TAP` | **confirms** the armed command (within 10 s) |
   | `TWO_FINGER_TAP` + TOUCH | `sunrise:touch:TWO_FINGER_TAP` | cancels it |

   Follow it with `ros2 topic echo /sunrise_commander/state` in the main container, and
   `docker logs -f sunrise_demo` for the adapter. The mapping is
   `ros2_ws/src/hand_gestures/config/sunrise_mapping.yaml`; the arm-and-confirm rules are the
   ones of the camera gestures (see [docs/gesture-control.md](../../docs/gesture-control.md)).

Without a display, `MOCK=false docker compose up --build` starts only the adapter, and events
can be sent from the same container:
```bash
docker exec sunrise_demo bash -c "source /sunrise/install/setup.bash && \
  ros2 topic pub --once /human/body/person1/gesture sunrise_msgs/msg/Gesture '{type: 0, payload: up}'"
```

Stop with `docker compose down`.

## Notes

- Both sides must use the same `ROS_DOMAIN_ID` (30 by default, as the main container) and
  `rmw_fastrtps_cpp`. **Domain 30 is also the real FR3's**: with the `fr3_real` stack running,
  Sunrise events move the real robot. Set `ROS_DOMAIN_ID` on both sides to keep a demo apart.
- Don't set `ROS_LOCALHOST_ONLY`: Humble and Jazzy handle it differently and the two
  containers then don't discover each other.
- The Humble side may log `sequence size exceeds remaining buffer` while the Jazzy container is
  up: Fast DDS 2.6 (Humble) does not parse some discovery data of 2.14 (Jazzy). The messages
  themselves arrive intact.
- Sunrise's own Dockerfile does not build any more: its base image is not pinned and now has a
  Debian NumPy that pip cannot upgrade for `tactigon-gear`, which only the real wearable needs.
  This demo pins the base image (`jazzy-base-4.5.0`) and builds only what the mock needs.
