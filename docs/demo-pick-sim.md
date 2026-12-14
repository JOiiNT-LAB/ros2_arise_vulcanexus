# Pick demo in simulation (FR3, wrist camera, ArUco)

A video-ready demo of the whole stack in Gazebo. You teach a pick-and-place relative to an ArUco
marker on a cube, move the cube somewhere else, and the robot finds it with the wrist camera and
repeats the task.

It shows:
- the marker-relative teach & replay the real cell uses (`save_mode 1`, `marker_lock`);
- commands from chat, gestures and voice;
- the camera placed by the real hand-eye calibration.

## What is real and what is a shortcut

| Part | In this demo |
|---|---|
| Camera image, ArUco detection, marker lock, pose maths, IK, trajectories | the same code as on the real robot |
| Moving the arm to teach poses | `goto_cube` reads the cube pose from Gazebo and publishes `/target_cartesian_pose`. It replaces hand-guiding. **The replay never uses it: it only uses the camera.** |
| Grasping | not simulated. When the gripper closes with the fingertips within 4 cm of the cube centre, `sim_grasp` fixes the cube to the hand (Gazebo `DetachableJoint`); opening releases it. |

Pieces:
- `arm_gz_bringup/worlds/pick_demo.sdf`: table, `grasp_cube` and a drop zone drawn on the table
  (green 14 × 14 cm outline at 0.45, 0.25; visual only);
- `models/grasp_cube`: 6 cm cube with ArUco `ARUCO_MIP_36h12` id 26 (5 cm) on top;
- `scripts/sim_grasp.py`, `scripts/goto_cube.py`;
- the DetachableJoint in `urdf/fr3_camera.gazebo.xacro`;
- sim time: `/clock` bridge in `fr3.launch.py` and `use_sim_time` in `generic_arm_controller/config/robots/fr3.yaml`.

## Tutorial (tested end to end on 2026-11-25)

Three terminals, each opened with `docker exec -it ros2_humble_vulcanexus_v2 bash`
(`xhost +local:docker` on the host first).

**Terminal 1: everything.** Gazebo (robot, table, cube, green drop zone), the control stack,
the LLM and the webcam gestures. Leave it alone (logs only); Ctrl+C at the end.

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 world:=pick_demo.sdf \
  marker_id:=26 marker_size:=0.05 enable_llm:=true enable_gestures:=true publish_debug_image:=true
```

`publish_debug_image:=true` adds the webcam image with the hand skeleton and the recognized
gesture (`/hand_gesture_detector/debug_image`, see terminal 3), about 3-4 fps with Gazebo
running.

Wait for these log lines: three `Configured and activated`, `grasp_cube found: released from
the hand, ready.` and `LLM mistral loaded`.

**Terminal 2: the chat.**

```bash
ros2 run llm_app chatlive
```

**Terminal 3: camera view and arm moves.** The camera window stays open on its own. Keep it
open: `aruco_single` only processes images while something subscribes to its outputs.

```bash
ros2 run rqt_image_view rqt_image_view /aruco_single/result &
ros2 run rqt_image_view rqt_image_view /hand_gesture_detector/debug_image &   # gestures
```

**Terminal 4 (optional): voice.** Commands spoken into the laptop microphone, one sentence at a
time with a short pause after it. They go to the same skill as the chat.

```bash
ros2 run llm_app Voice_command_node --ros-args -p language:=it
```

- `language:=it` is required: the default is English.
- Whisper `base` mishears Italian. "Apri la pinza" became "apri la pinta" or "apri la pilienza",
  and Mistral still opened the gripper, about 5-7 s per command. A garbled sentence ("più di la
  piensa") is refused and nothing moves.
- `whisper_model:=small` transcribes better, but on a 6 GB GPU it doesn't fit next to Mistral
  and Gazebo (CUDA out of memory). On the CPU (`CUDA_VISIBLE_DEVICES=` in front) it is slower.
  The demo uses `base`.
- Run only one voice node: two can't share the microphone.

### Sequence

✍️ = type in the chat (terminal 2, or say it with the voice node), ⌨️ = command in terminal 3,
✋ = gesture in front of the webcam. Each `goto_cube` prints `Arrived.` when the arm is there: wait for it before saving.

The pick poses are saved **relative to the marker**, so the robot finds the cube wherever it is.
The drop poses are saved **relative to the robot base**, so the cube always ends in the green
zone.

**Teach**

| # | Input | What happens |
|---|---|---|
| 1 | ✍️ `cancella le pose salvate` | empty sequence (old file backed up to `task_result/backup_poses_*.json`) |
| 2 | ✋ ✌️ V | opens the gripper and records it (it starts **closed** in Gazebo) |
| 3 | ⌨️ `ros2 run arm_gz_bringup goto_cube` <br> ✍️ `salva la posa rispetto al marker` | approach, 15 cm above the cube; the marker is boxed in the camera window. The first marker save locks the marker. |
| 4 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0` <br> ✍️ `salva la posa rispetto al marker` | grasp pose |
| 5 | ✋ ✊ fist | closes the gripper and records it; the cube attaches (log: `cube attached`) |
| 6 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0.15` <br> ✍️ `salva la posa rispetto al marker` | lift |
| 7 | ⌨️ `ros2 run arm_gz_bringup goto_cube --zone --height 0.15` <br> ✍️ `salva la posa` | above the drop zone (base frame) |
| 8 | ⌨️ `ros2 run arm_gz_bringup goto_cube --zone --height 0` <br> ✍️ `salva la posa` | drop pose |
| 9 | ✋ ✌️ V | opens and records it; the cube is released in the zone (log: `cube released`) |
| 10 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0.15` <br> ✍️ `salva la posa` | retreat |

**Replay on a moved cube** (the key scene)

| # | Input | What happens |
|---|---|---|
| 11 | ⌨️ `ros2 run arm_gz_bringup goto_cube --move-cube 0.55 -0.15 --yaw -20` | the cube moves elsewhere on the table (any spot the camera sees from step 12, any yaw) |
| 12 | ⌨️ `ros2 topic pub --once /target_cartesian_pose geometry_msgs/msg/PoseStamped "{header: {frame_id: fr3_link0}, pose: {position: {x: 0.40, y: 0.0, z: 0.60}, orientation: {x: 0.9239, y: -0.3827, z: 0.0, w: 0.0}}}"` | viewing pose: the camera must see the marker when the sequence starts |
| 13 | ✋ ☝️ index up, then 🤟 "I love you" within 3 s <br> (or ✍️ `esegui la sequenza`) | the robot locks the marker in its new place, picks the cube there and drops it in the green zone |

Optional opening: ✍️ `è tutto collegato?` (system status).

Notes:
- Using the chat for poses and gestures for the gripper puts two input channels in the same
  video; the voice is a third (short commands like *"apri la pinza"* work best).
- In the chat, *"apri la pinza e salvalo"* only **records** the opening: use ✌️, which does both.
- The confirm window is tight: switch to 🤟 as soon as the chat/log shows `armed: ...`.

For the video, frame Gazebo, the camera window and the chat. Terminals 1 and 3 can stay off
screen.

Tested on 2026-11-25: cube moved to (0.55, −0.15) and rotated −20°; replay `9 OK, 0 failed`,
cube dropped 1.5 cm from the zone centre (zone 14 × 14 cm).

## The same demo in Isaac Sim

The FR3 can also run in Isaac Sim (`../isaac_robot_sim`, scenario `fr3_pick`): same table, cube
with marker 26 and green zone, same camera calibration, same topics. Only terminal 1 changes:

```bash
# host, in isaac_robot_sim (the camera at 30 Hz; without --headless the Isaac window opens)
./start_isaac.sh run --scenario fr3_pick --render-hz 30
# terminal 1, after "[ros2] fr3: active ..." in the Isaac log
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 simulator:=isaac \
  marker_id:=26 marker_size:=0.05 enable_llm:=true enable_gestures:=true publish_debug_image:=true
```

Differences from Gazebo:
- **The grasp is real**: the fingers close on the cube and friction carries it (20 N), no
  `sim_grasp` and no attach. Closing on the cube ends as `stalled: true`, which counts as success.
- The gripper starts **open** (step 2 still works, it just records the opening).
- `goto_cube` and `--move-cube` work unchanged: Isaac publishes `/sim/model_poses` and moves
  the cube through `/sim/set_model_poses`.
- Start only one bringup: two copies send every trajectory twice and the second cancels the first
  (`Trajectory failed — status=5`).

Tested on 2026-12-11: approach, marker detection, grasp and lift. The teach & replay sequence
was not run in Isaac yet.

### Electrical panel in Isaac Sim

Scenario `fr3_panel`: a panel lying on the table with DIN rails and pockets (slots A1..A4,
B1..B2), an ArUco on the plate (36h12 id 26, 5 cm, the cube's), and six modules beside it
(`mcb_1`, `mcb_2`, `mcb_3`, `mcb_2p_1`, `mcb_2p_2`, `rcd_4p`). **The camera finds the panel**:
the moves over the panel are saved relative to the marker, the picks relative to the base
(the modules are where the scenario puts them, as in a fixed tray). Move the panel, replay, and
the module goes into the slot where the panel is now.

Isaac publishes the modules, the `panel` and its slots (`slot_A1`, ...: where a seated module's
grip point is, turned with the panel) on `/sim/model_poses`, in the robot base frame (`fr3_link0`), so `goto_cube --object/--to` stands in
for hand-guiding while teaching. The replay never reads them: it uses the camera only. A module
is gripped by its 45 mm front bezel, fingers along x (`--height 0` = mid-bezel).

```bash
./start_isaac.sh run --scenario fr3_panel --render-hz 30          # host, in isaac_robot_sim
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 simulator:=isaac marker_id:=26 marker_size:=0.05
ros2 run rqt_image_view rqt_image_view /aruco_single/result &     # aruco_single works only while watched
```

Teach (`goto_cube` = `ros2 run arm_gz_bringup goto_cube`; the gripper as in the cube demo, ✌️/✊
or chat):

| # | Move | Save |
|---|---|---|
| 1 | `goto_cube --object panel --to panel --height 0.45 --dx -0.08` (viewing pose, marker in view) | `salva la posa`, then `salva la posa rispetto al marker` (locks the marker here, in the replay too) |
| 2 | — | open the gripper (✌️) |
| 3 | `goto_cube --object mcb_1` | `salva la posa` |
| 4 | `goto_cube --object mcb_1 --height 0` | `salva la posa` |
| 5 | — | close (✊) |
| 6 | `goto_cube --object mcb_1 --height 0.15` | `salva la posa` |
| 7 | `goto_cube --object mcb_1 --to slot_A1 --height 0.15` | `salva la posa rispetto al marker` |
| 8 | `goto_cube --object mcb_1 --to slot_A1 --height 0.005` | `salva la posa rispetto al marker` |
| 9 | — | open (✌️): the module drops 5 mm into its pocket |
| 10 | `goto_cube --object mcb_1 --to slot_A1 --height 0.15` | `salva la posa rispetto al marker` |

Replay on a moved panel:

```bash
goto_cube --object mcb_1 --move-cube 0.40 -0.32           # the module back in its place
goto_cube --object panel --move-cube 0.52 0.03 --yaw 8    # the panel elsewhere (empty: seated modules stay behind)
```

then `esegui la sequenza` (or `/execute_saved_tasks`). The slot must take the module's size:
A1..A3 and the `mcb_*` are 1p, A4/B2 2p, B1 the 4p `rcd_4p`. Keep the panel clear of the modules
beside it (they lie at y ±0.32).

**The real cabinet, `fr3_cabinet`**: the same, with Schneider parts from TraceParts (cabinet NSYCRN66250
lying open, NSYSDR60A rails, devices iC60 3P `ic60_1`/`ic60_2`, iDPN Vigi `idpn_1`/`idpn_2`, 30 W supply
`psu_1`; slots A1..A3, B1..B2, each sized for its device). The robot stands on a 25 cm pedestal; the
cabinet walls reach 0.46 m, so lift and approach at `--height 0.3`, not 0.15. There are no pockets: a
device set down on the rail (`--to slot_X --height 0.003`, then open) and left still clips onto it
(Isaac log `[din] ... clipped on rail A`). Tested on 2026-12-14 with `goto_cube` and the gripper
action: ic60_1 clipped on rail A 1.8 mm / 0.1 deg from the seat, 4.3 mm along the rail from the A1
centre. Teach & replay with the marker not run on the cabinet yet.

**Pick bench with one marker per device** (`fr3_cabinet`, 2026-12-14): the five devices wait on a bench
beside the table (`pick_bench`, y −0.62..−0.32), each in a nest with its own ArUco beside it on the robot's
side: 31 `ic60_1`, 32 `idpn_1`, 33 `psu_1`, 34 `idpn_2`, 35 `ic60_2`; the panel keeps 26. All 5 cm, 36h12.
Detect them all with `marker_ids`: one TF frame each, `aruco_marker_<id>` (`aruco_marker` stays = `marker_id`):

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 simulator:=isaac \
  marker_id:=26 marker_size:=0.05 marker_ids:=26,31,32,33,34,35
ros2 run rqt_image_view rqt_image_view /aruco_markers/result &
```

Save relative to a numbered marker with `salva la posa rispetto al marker 31` (chat/voice, or
`/save_pose` with `reference_frame: aruco_marker_31`). A numbered marker is locked at the first save
relative to it, from where the arm is then: so at each viewing pose save twice, `salva la posa` and
`salva la posa rispetto al marker N`. The replay locks it at the same step, from the same pose. Teach:

| # | Move | Save |
|---|---|---|
| 1 | `goto_cube --object ic60_1 --height 0.3` (over the bench: markers 31..35 in view) | `salva la posa`, `... rispetto al marker 31` |
| 2 | — | open (✌️) |
| 3 | `goto_cube --object ic60_1 --height 0.1`, then `--height 0` | `... rispetto al marker 31` each |
| 4 | — | close (✊) |
| 5 | `goto_cube --object ic60_1 --height 0.3` | `... rispetto al marker 31` |
| 6 | `goto_cube --object panel --to panel --height 0.45 --dx -0.08` | `salva la posa`, `... rispetto al marker 26` |
| 7 | `goto_cube --object ic60_1 --to slot_A1 --height 0.3`, then `--height 0.05` (approach), then `--height 0` | `... rispetto al marker 26` each |
| 8 | — | open (✌️) |
| 9 | `goto_cube --object ic60_1 --to slot_A1 --height 0.05`, then `--height 0.3` | `... rispetto al marker 26` each |

Move the bench (`goto_cube --object pick_bench --move-cube 0.38 -0.45 --yaw 6`: the devices still in
their nest go with it) and/or the panel, then `esegui la sequenza`.

The 5 cm approach matters: one IK goal is one joint-space move, straight at its ends but bowed in
between; from 30 cm straight down to the slot the device swung ~4 cm sideways into the duct and was
clipped tilted 18 deg. On the way back up too (step 9 after `--height 0.05`).
Tested on 2026-12-14 through the services, fresh Isaac, teach then two replays: bench (0.38, -0.45) 6 deg +
panel (0.52, 0.03) 5 deg: 15/15 steps, ic60_1 clipped flat 0.3 mm from the moved slot; bench (0.34, -0.49)
-5 deg + panel (0.49, 0.05) -4 deg: 15/15, clipped flat, 6 mm along the rail. Needs the rubber finger pads
of the Isaac FR3 (`robots/fr3/robot.yaml` `gripper.pad_friction`, `pad_torsion_radius`): without them the
device swung 4-6 deg in the grip and slid 5-8 mm. After hours of runs in one Isaac session the arm stopped
tracking (joint 2 ~3 deg behind, grasp 1 cm off): restart Isaac.

Tested on 2026-12-14 through the services (`/save_pose`, `/save_gripper_action`,
`/execute_saved_tasks`, gripper action called directly): panel moved by (+2, +3) cm and 8 deg,
replay `11 OK, 0 failed`, mcb_1 seated in A1 1.4 mm / 0.5 mm off the slot centre, 8.3 deg yaw
(slot 8 deg). Not tested: chat, gestures, the other modules, a 2p/4p into A4/B1/B2.

## Troubleshooting

- **`goto_cube`: "No grasp_cube on /sim/model_poses"**: the world isn't `pick_demo.sdf`.
- **Save relative to the marker fails / no `aruco_marker` TF**: is `rqt_image_view` (or any
  subscriber of `/aruco_single/*`) open? Is the marker in view? From 15 cm above the cube it is.
  The launch also needs `marker_id:=26 marker_size:=0.05`.
- **The gripper closes but nothing is grasped**: `sim_grasp` logs the distance. The TCP must be
  within 4 cm of the cube centre, so go to `goto_cube --height 0` first. The gripper must also
  go from open to closed: it starts closed.
- **Replay stops at the first step with a marker error**: the camera didn't see the marker from
  where the sequence started. Use the viewing pose of step 12.
