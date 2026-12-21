# Simulated demos of the FR3 (cube in Gazebo, electrical cabinet in Isaac Sim)

Video-ready demos of the whole stack. In both of them you **teach** a task by moving the arm to a
few poses and saving them, then you **move the object** and the robot **finds it again with the
wrist camera** (ArUco markers) and repeats the task.

## The two simulation environments

| | A. Cube in Gazebo (light) | B. Electrical cabinet in Isaac Sim (full) |
|---|---|---|
| Simulator | Gazebo | Isaac Sim |
| Scenario | world `pick_demo.sdf` | `fr3_cabinet` (real Schneider cabinet + pick bench) |
| Task | pick a cube, drop it in the green zone | pick five DIN devices from a bench, clip them onto the rails of a cabinet |
| Markers | 26 (cube) | 26 (cabinet); 31..35 (one per device on the bench) |
| Grasp | shortcut: cube attached to the hand | real: fingers and friction |
| Starts with | one bringup launches Gazebo too | Isaac on the host, then bringup |
| Where | [A](#a-cube-in-gazebo) | [B](#b-electrical-cabinet-in-isaac-sim) |

Both use the same ROS 2 stack (`bringup.launch.py robot:=fr3`: IK, trajectories, marker lock,
task saving and executor); only the simulator behind it changes (`simulator:=isaac` for B).

**ARISE v2.** This page is for v2 (branch `arise-v2`: ROS 2 Jazzy, Gazebo Harmonic, container
`arise_v2`, LLM `gemma4:12b` from the host's Ollama). The walkthroughs below were first written and
timed on v1 (Humble, Gazebo Fortress, Mistral 7B); the dates in the "Tested" lines say which. On v2
the same loop was checked on 2026-12-19 with `demo.py` (teach and replay 1/1 with the marker and
with SAM 3, cube 1 mm from the zone centre; [validation-v2-jazzy.md](validation-v2-jazzy.md)).

**DDS domain.** The `arise_v2` container uses `ROS_DOMAIN_ID=30`, the real FR3's. In simulation
with no real robot on the network that is harmless; with the real FR3 switched on, run the
simulation on another domain (`export ROS_DOMAIN_ID=77` in every terminal), or its trajectories
reach the real arm.

Start **only one bringup**: two copies send every trajectory twice and the second cancels the first
(`Trajectory failed — status=5`).

## What every demo needs

Every ROS terminal is opened with `docker exec -it arise_v2 bash`
(`xhost +local:docker` on the host first). The teach & replay loop is always the same:

| Step | What you do | How |
|---|---|---|
| Move the arm | in the real cell you guide it by hand; in simulation `goto_cube` does it | `ros2 run arm_gz_bringup goto_cube ...` (prints `Arrived.`: wait for it before saving) |
| Save the pose | the current hand pose is appended to the sequence | chat (`salva la posa`, `salva la posa rispetto al marker`), gesture, or the `/save_pose` service |
| Gripper | open / close, and record it in the sequence | gesture ✌️ / ✊, chat, or the services `/gripper/command` (moves) + `/save_gripper_action` (records) |
| Move the object | the cube, the panel or the bench go somewhere else | `goto_cube --move-cube X Y [--yaw DEG]` (or `--object NAME --move-cube ...`) |
| Replay | the robot finds the marker and repeats the sequence | chat `esegui la sequenza`, gesture ☝️ then 🤟, or `/execute_saved_tasks` |
| Start over | clears the sequence (old file backed up in `task_result/backup_poses_*.json`) | chat `cancella le pose salvate`, or `/clear_saved_poses` |

A pose is saved **relative to a marker** (it follows the object when it moves) or **relative to the
robot base** (it stays where it is). The first save relative to a marker locks that marker from where
the arm is at that moment; the replay locks it at the same step.

## What is real and what is a shortcut (environment A)

| Part | In this demo |
|---|---|
| Camera image, ArUco detection, marker lock, pose maths, IK, trajectories | the same code as on the real robot |
| Moving the arm to teach poses | `goto_cube` reads the cube pose from Gazebo and publishes `/target_cartesian_pose`. It replaces hand-guiding. **The replay never uses it: it only uses the camera.** |
| Grasping | in Gazebo not simulated. When the gripper closes with the fingertips within 4 cm of the cube centre, `sim_grasp` fixes the cube to the hand (Gazebo `DetachableJoint`); opening releases it. |

Pieces:
- `arm_gz_bringup/worlds/pick_demo.sdf`: table, `grasp_cube` and a drop zone drawn on the table
  (green 14 × 14 cm outline at 0.45, 0.25; visual only);
- `models/grasp_cube`: 6 cm cube with ArUco `ARUCO_MIP_36h12` id 26 (5 cm) on top;
- `scripts/sim_grasp.py`, `scripts/goto_cube.py`;
- the DetachableJoint in `urdf/fr3_camera.gazebo.xacro`;
- sim time: `/clock` bridge in `fr3.launch.py` and `use_sim_time` in `arise_arm_controller/config/robots/fr3.yaml`.

## A. Cube in Gazebo

Tested end to end on 2026-11-25; taught and replayed from the chat alone on 2026-12-17 (both on v1).
On v2: `demo.py` teach and replay 1/1 on 2026-12-19.

The operator works from **the web page** (`arise_operator_web`): chat, camera, the saved sequence
with the step running, and STOP, in one browser page and with no code. Two terminals run the
rest, each opened with `docker exec -it arise_v2 bash` (`xhost +local:docker` on the host first).

**Terminal 1: everything.** Gazebo (robot, table, cube, green drop zone), the control stack,
the LLM, the web page and the webcam gestures. Leave it alone (logs only); Ctrl+C at the end.

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 world:=pick_demo.sdf \
  marker_id:=26 marker_size:=0.05 enable_llm:=true enable_web:=true \
  enable_gestures:=true publish_debug_image:=true
```

Wait for these log lines: three `Configured and activated`, `grasp_cube found: released from
the hand, ready.` and `LLM gemma4:12b loaded`. Without a webcam, leave out `enable_gestures:=true
publish_debug_image:=true`: the gripper is then driven from the chat (see the sequence).

**The web page.** Open http://127.0.0.1:8080 in a browser on the same PC. The camera on the page is
the marker image (`/aruco_single/result`, or `/aruco_markers/result` with `marker_ids`): the marker
is boxed when it is seen, and the page keeps the marker search on. Type the commands in its chat; when the robot asks for a confirmation, answer `sì` (or `conferma`) in the same chat. STOP
stops the sequence that is running. The page listens only on the local PC: see the
[`arise_operator_web` README](../ros2_ws/src/arise_operator_web/README.md) before opening it to the
network. The terminal chat `ros2 run arise_llm_app chatlive` takes the same commands, if a
browser is not at hand.

**Terminal 2: arm moves.** The `goto_cube` commands of the sequence: in simulation they stand in
for the hand that guides the real arm. With `publish_debug_image:=true` a window shows the webcam
image with the hand skeleton and the recognized gesture, about 3-4 fps with Gazebo running:

```bash
ros2 run rqt_image_view rqt_image_view /hand_gesture_detector/debug_image &
```

`aruco_single` only processes images while something subscribes to its outputs: with the page
node not started (no `enable_web:=true`), keep `rqt_image_view /aruco_single/result` open instead.

**Terminal 3 (optional): voice.** Commands spoken into the laptop microphone, one sentence at a
time with a short pause after it. They go to the same skill as the chat.

```bash
ros2 run arise_llm_app Voice_command_node --ros-args -p language:=it
```

- `language:=it` is required: the default is English.
- Whisper `base` mishears Italian. "Apri la pinza" became "apri la pinta" or "apri la pilienza",
  and the LLM still opened the gripper, about 5-7 s per command (measured on v1 with Mistral 7B). A
  garbled sentence ("più di la piensa") is refused and nothing moves.
- `whisper_model:=small` transcribes better but needs more GPU memory: on v1, on a 6 GB GPU, it did
  not fit next to Mistral 7B and Gazebo (CUDA out of memory). On v2 `gemma4:12b` alone takes about
  9 GB, so check `nvidia-smi` first; on the CPU (`CUDA_VISIBLE_DEVICES=` in front) it is slower.
  The demo uses `base`.
- Run only one voice node: two can't share the microphone.

### Sequence

✍️ = type in the chat of the web page (or say it with the voice node), ⌨️ = command in terminal 2,
✋ = gesture in front of the webcam. Each `goto_cube` prints `Arrived.` when the arm is there: wait for it before saving.

The pick poses are saved **relative to the marker**, so the robot finds the cube wherever it is.
The drop poses are saved **relative to the robot base**, so the cube always ends in the green
zone.

**Teach**

| # | Input | What happens |
|---|---|---|
| 1 | ✍️ `cancella le pose salvate` | empty sequence (old file backed up to `task_result/backup_poses_*.json`) |
| 2 | ✋ ✌️ V | opens the gripper and records it (it starts **closed** in Gazebo) |
| 3 | ⌨️ `ros2 run arm_gz_bringup goto_cube` <br> ✍️ `salva la posa rispetto al marker` | approach, 15 cm above the cube; the marker is boxed in the page camera. The first marker save locks the marker. |
| 4 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0` <br> ✍️ `salva la posa rispetto al marker` | grasp pose |
| 5 | ✋ ✊ fist | closes the gripper and records it; the cube attaches (log: `cube attached`) |
| 6 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0.15` <br> ✍️ `salva la posa rispetto al marker` | lift |
| 7 | ⌨️ `ros2 run arm_gz_bringup goto_cube --zone --height 0.15` <br> ✍️ `salva la posa` | above the drop zone (base frame) |
| 8 | ⌨️ `ros2 run arm_gz_bringup goto_cube --zone --height 0` <br> ✍️ `salva la posa` | drop pose |
| 9 | ✋ ✌️ V | opens and records it; the cube is released in the zone (log: `cube released`) |
| 10 | ⌨️ `ros2 run arm_gz_bringup goto_cube --height 0.15` <br> ✍️ `salva la posa` | retreat |

Without the webcam, steps 2, 5 and 9 from the chat: `apri la pinza` then `salva la pinza aperta` (2 and 9),
`chiudi la pinza` then `salva la pinza chiusa` (5). The last save must answer `Total entries: 9`.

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

For the video, frame Gazebo and the web page. The terminals can stay off
screen.

Tested on 2026-11-25 (v1): cube moved to (0.55, −0.15) and rotated −20°; replay `9 OK, 0 failed`,
cube dropped 1.5 cm from the zone centre (zone 14 × 14 cm).

### The same demo without markers

`arise_object_locator` finds the cube from its description, with SAM 3 in its own container
([setup and weights](../ros2_ws/src/arise_object_locator/README.md)). On the host:

```bash
docker compose --profile vision up -d
```

Terminal 1 becomes:

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 world:=pick_demo_objects.sdf \
  enable_object_locator:=true enable_llm:=true enable_web:=true
```

Same sequence, with `salva la posa rispetto al cubo rosso` in place of `salva la posa rispetto al marker`. The whole
cube must be in view at the first save and when the replay starts (step 12). `vedi il cubo rosso?` checks it.
`ros2 run arm_gz_bringup check_locator` measures the accuracy on 20 cube positions.

`prendi il cubo rosso` (then `conferma` or `sì`) picks it up without teaching anything: the arm finds it, goes
down, closes and lifts it. `prendi il pezzo`, with no colour or kind, only closes the gripper where the arm is.
Objects the model does not know by name are described by what they look like ("black box with a white label").

With SAM 3 the web page also shows what SAM 3 saw at the last request, next to the camera.

Tested on 2026-12-18 (v1) with SAM 3, every command through the chat skill: 5 replays out of 5 (cube 7 to 18 mm from
the zone centre), `check_locator` 20 out of 20 (error at most 1.0 mm), `prendi il cubo rosso` from the web page
picked and lifted it. The same day, with the marker: 5 out of 5 (5 to 10 mm), with `rqt_image_view` on
`/aruco_single/result` open as above: without anything watching it, `aruco_single` does not look for the marker and
every save relative to it fails.

## B. Electrical cabinet in Isaac Sim

Assembly of an electrical cabinet: the robot picks five DIN devices from a bench and clips them onto
the rails of a real Schneider cabinet (CAD parts from TraceParts: cabinet NSYCRN66250 lying open,
NSYSDR60A rails, iC60 3P `ic60_1`/`ic60_2`, iDPN Vigi `idpn_1`/`idpn_2`, 30 W supply `psu_1`; slots
A1..A3, B1..B2, each sized for its device). Scenario `fr3_cabinet`, markers 26 (cabinet plate) + 31..35
(bench). The robot stands on a 25 cm pedestal and the cabinet walls reach 0.46 m, so lift and approach
at `--height 0.3`.

The grasp is real: the fingers close on the device and friction carries it, no attach shortcut. There
are no pockets: a device set down on the rail (`--to slot_X --height 0.003`, then open) and left still
clips onto it (Isaac log `[din] ... clipped on rail A`). The gripper starts **open**.

Start Isaac on the host and the bringup in the container, and keep the marker window open:
`aruco_single` / `aruco_markers` work only while something watches.

```bash
# host, in isaac_robot_sim (the camera at 30 Hz; without --headless the Isaac window opens)
./start_isaac.sh run --scenario fr3_cabinet --render-hz 30
# container, after "[ros2] fr3: active ..." in the Isaac log
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 simulator:=isaac \
  marker_id:=26 marker_size:=0.05 marker_ids:=26,31,32,33,34,35
ros2 run rqt_image_view rqt_image_view /aruco_markers/result &
```

### What to save and when

Use the services: no LLM, microphone or webcam, same result every time. In the commands terminal:

```bash
save_base()   { ros2 service call /save_pose arise_arm_interfaces/srv/SavePose \
                  "{save_mode: 0, task_name: '$1', reference_frame: ''}"; }
save_marker() { ros2 service call /save_pose arise_arm_interfaces/srv/SavePose \
                  "{save_mode: 1, task_name: '$1', reference_frame: 'aruco_marker_$2'}"; }
grip()        { ros2 service call /gripper/command arise_arm_interfaces/srv/GripperCommand "{command: '$1'}" \
                && ros2 service call /save_gripper_action arise_arm_interfaces/srv/GripperCommand "{command: '$1'}"; }
```

`save_base NAME`, `save_marker NAME ID` (ID = 26, 31..35), `grip open|close` (moves and records).
`task_name` is a free label. The tables below say "salva la posa" (= `save_base`),
"salva la posa rispetto al marker N" (= `save_marker NAME N`) and ✌️/✊ (= `grip open|close`):
the chat and gestures do the same thing.

Rules:
1. **Viewing pose** (arm above the panel or the bench, markers in view): save twice, first base,
   then marker. The first is where the replay goes to look, the second locks the marker.
2. **Poses at a device on the bench** (approach, grasp, lift): relative to that device's marker
   (31 ic60_1, 32 idpn_1, 33 psu_1, 34 idpn_2, 35 ic60_2), so they follow the bench.
3. **Poses over or in a slot** (approach, seat, lift): relative to marker 26, so they follow the panel.
4. **Poses in the air that depend on nothing**: relative to the base.
5. **Gripper**: open before going down to the device, close at the grasp pose, open at the seat pose
   (after saving that pose).
6. **Heights**: in `fr3_cabinet` lift and approach at `--height 0.3` (the cabinet walls reach 0.46 m);
   always a pose at `--height 0.05` before the slot, going down and coming up.

Clear the sequence first: `ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"`.
Replay: `ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"`.

### Pick bench with one marker per device

The five devices wait on a bench
beside the table (`pick_bench`, y −0.62..−0.32), each in a nest with its own ArUco beside it on the robot's
side: 31 `ic60_1`, 32 `idpn_1`, 33 `psu_1`, 34 `idpn_2`, 35 `ic60_2`; the panel keeps 26. All 5 cm, 36h12.
`marker_ids` (in the launch above) detects them all: one TF frame each, `aruco_marker_<id>` (`aruco_marker` stays = `marker_id`).

**What is in the scene.**
- **Pick bench**: a small table beside the cabinet. The five devices lie in nests on it, each with its
  own marker beside it (the robot finds the device through that marker).
- **Devices** (`OBJ`, the name `goto_cube` uses): Schneider parts lying on their back.
- **Cabinet**: the open enclosure with a mounting plate; marker 26 is on the plate (the robot finds
  the panel through it).
- **DIN rails**: two metal rails on the plate, A (front) and B (back). A device clips onto a rail.
- **Slots** (`slot_A1`...): the places on the rails where a device goes: `slot_A1..A3` on rail A,
  `slot_B1..B2` on rail B. A slot is not an object: it is the target position, it moves with the
  panel, and `goto_cube --to slot_A1` takes the hand there.

**What you teach: assembling the cabinet.** One device = one *block* of 9 steps (pick it from its
nest on the bench, clip it onto its slot). The five devices are the same block five times: only the
object, its marker and its slot change.

| Block | `OBJ` | What it is | `MK` (its marker) | `SLOT` | Rail |
|---|---|---|---|---|---|
| 1 | `ic60_1` | iC60 3P circuit breaker | 31 | `slot_A1` | A, 1st |
| 2 | `idpn_1` | iDPN Vigi 1P+N breaker | 32 | `slot_A2` | A, 2nd |
| 3 | `psu_1` | ABL modular 30 W power supply | 33 | `slot_A3` | A, 3rd |
| 4 | `idpn_2` | iDPN Vigi 1P+N breaker | 34 | `slot_B1` | B, 1st |
| 5 | `ic60_2` | iC60 3P circuit breaker | 35 | `slot_B2` | B, 2nd |

(Each slot is sized for its device: A1 and B2 take an iC60, A2 and B1 an iDPN, A3 the supply.
Check the names with `ros2 topic echo /sim/model_poses --once`.)

**How to save.** In the commands terminal paste once the three functions of "What to save and when"
(`save_base`, `save_marker`, `grip`), then:

```bash
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"      # empty sequence
GOTO="ros2 run arm_gz_bringup goto_cube"
```

Each save is one command typed right after the `goto_cube` that brought the arm there:
- `save_base NAME` appends the arm's current pose, relative to the robot base.
- `save_marker NAME 31` appends the current pose relative to marker 31 (it needs the marker in view).
- `grip open|close` moves the gripper and appends the action.

Each call prints `success: True` and `Total entries: N` (the number of entries in the sequence so
far); `success: False` means nothing was saved, read the message. The sequence is the file
`ros2_ws/src/task_result/robot_poses_ws.json`: `cat` it to check. There is no "delete last": to
redo a block, `/clear_saved_poses` and start again (the old file is backed up as
`task_result/backup_poses_*.json`).

| Step | Command | Where the robot goes |
|---|---|---|
| 1 | `--object $OBJ --height 0.3` | 30 cm above the device on the bench; the camera sees markers 31..35 |
| 3 | `--object $OBJ --height 0.1` | down to 10 cm above the device |
| 3 | `--object $OBJ --height 0` | down to the grasp: the fingers surround the device |
| 5 | `--object $OBJ --height 0.3` | back up to 30 cm, with the device in the hand |
| 6 | `--object panel --to panel --height 0.45 --dx -0.08` | 45 cm above the panel, 8 cm toward -x, so the camera sees marker 26 |
| 7 | `--object $OBJ --to $SLOT --height 0.3` | 30 cm above the slot, device in the hand |
| 7 | `--object $OBJ --to $SLOT --height 0.05` | down to 5 cm above the slot (approach) |
| 7 | `--object $OBJ --to $SLOT --height 0` | down onto the rail: the device is seated |
| 9 | `--object $OBJ --to $SLOT --height 0.05`, then `0.3` | up again, 5 cm first, then free |

`--to $SLOT` means "go to the slot instead of the device's current place"; `--dx`/`--dy` shift the
target in x/y [m]. `goto_cube` returns when the arm has arrived: save the pose then.

### Guida rapida: comandi e salvataggi (terminale e chat)

Variabili per il blocco 1: `OBJ=ic60_1; MK=31; SLOT=slot_A1; P=ic60_1`. Dopo ogni `goto_cube`, aspetta che il braccio sia arrivato e poi salva.

| # | Passo | Comando da lanciare | Salvataggio (terminale) | Salvataggio (chat) | Rispetto a |
|---|---|---|---|---|---|
| 1 | Vista sul banco | `$GOTO --object $OBJ --height 0.3` | `save_base ${P}_01_vista` poi `save_marker ${P}_02_vista $MK` | "salva la posa", poi "salva la posa rispetto al marker 31" | Prima la **base**, poi il **marker del dispositivo** |
| 2 | Apri pinza | | `grip open` | ✌️ | |
| 3a | Avvicinamento | `$GOTO --object $OBJ --height 0.1` | `save_marker ${P}_03_avvicina $MK` | "salva la posa rispetto al marker 31" | **Marker del dispositivo** |
| 3b | Presa | `$GOTO --object $OBJ --height 0` | `save_marker ${P}_04_presa $MK` | "salva la posa rispetto al marker 31" | **Marker del dispositivo** |
| 4 | Chiudi pinza | | `grip close` | ✊ | |
| 5 | Risali | `$GOTO --object $OBJ --height 0.3` | `save_marker ${P}_05_risali $MK` | "salva la posa rispetto al marker 31" | **Marker del dispositivo** |
| 6 | Vista sul pannello | `$GOTO --object panel --to panel --height 0.45 --dx -0.08` | `save_base ${P}_06_pannello` poi `save_marker ${P}_07_pannello 26` | "salva la posa", poi "salva la posa rispetto al marker 26" | Prima la **base**, poi il **marker 26** |
| 7a | Sopra lo slot | `$GOTO --object $OBJ --to $SLOT --height 0.3` | `save_marker ${P}_08_sopra_slot 26` | "salva la posa rispetto al marker 26" | **Marker 26** |
| 7b | Avvicina 5 cm | `$GOTO --object $OBJ --to $SLOT --height 0.05` | `save_marker ${P}_09_avvicina_slot 26` | "salva la posa rispetto al marker 26" | **Marker 26** |
| 7c | Aggancio | `$GOTO --object $OBJ --to $SLOT --height 0` | `save_marker ${P}_10_aggancio 26` | "salva la posa rispetto al marker 26" | **Marker 26** |
| 8 | Apri pinza | | `grip open` (dopo aver salvato il passo 7c) | ✌️ | Nel log di Isaac compare `[din] ... clipped on rail` |
| 9a | Risali 5 cm | `$GOTO --object $OBJ --to $SLOT --height 0.05` | `save_marker ${P}_11_risali_5cm 26` | "salva la posa rispetto al marker 26" | **Marker 26** |
| 9b | Risali libero | `$GOTO --object $OBJ --to $SLOT --height 0.3` | `save_marker ${P}_12_risali 26` | "salva la posa rispetto al marker 26" | **Marker 26** |

**Regola per scegliere "rispetto a cosa"**

| Dove si trova il braccio | Salva rispetto a |
|---|---|
| Sul banco, vicino al dispositivo (avvicina, presa, risali) | Marker del dispositivo (31..35) |
| Sul pannello o sullo slot (sopra, 5 cm, aggancio, risali) | Marker 26 |
| Pose di vista (passi 1 e 6) | Due salvataggi: prima base, poi marker. La base dice dove andare a guardare, il marker lo "blocca" |
| In aria, indipendente da tutto | Base |

**I 5 blocchi: cambiano solo queste variabili**

| Blocco | OBJ | MK | SLOT | P |
|---|---|---|---|---|
| 1 | ic60_1 | 31 | slot_A1 | ic60_1 |
| 2 | idpn_1 | 32 | slot_A2 | idpn_1 |
| 3 | psu_1 | 33 | slot_A3 | psu_1 |
| 4 | idpn_2 | 34 | slot_B1 | idpn_2 |
| 5 | ic60_2 | 35 | slot_B2 | ic60_2 |

Con la chat, nei passi 1 e 3-5 il marker è quello del blocco (31..35). Nei passi 6-9 è sempre il 26.

**Regole da non dimenticare**

- Il passo a 5 cm (0.05) non è opzionale: scendere direttamente da 30 cm fa oscillare il dispositivo di circa 4 cm e si aggancia inclinato di 18°. Vale anche in salita.
- Salva solo dopo che `goto_cube` è tornato.
- Ogni salvataggio deve stampare `success: True` e `Total entries: N`; con `success: False` non è stato salvato nulla.
- Non esiste "cancella l'ultimo": per rifare un blocco usa `/clear_saved_poses` e ricomincia (backup in `task_result/backup_poses_*.json`).
- Il marker deve essere visibile al momento del salvataggio, altrimenti `save_marker` fallisce.
- La pinza deve passare da aperta a chiusa per afferrare; parte aperta.

Block 2: set `OBJ=idpn_1; MK=32; SLOT=slot_A2; P=idpn_1` and run the same lines again; and so on
to block 5. Why each save is what it is: poses at the bench are relative to the device's marker (they
follow the bench), poses at the slot relative to marker 26 (they follow the panel), and the two
viewing poses (steps 1 and 6) are saved twice because a numbered marker is locked at its first save
relative to it, from where the arm is then (the replay locks it at the same step, from the same pose).
The 5 cm approach is not optional (see below).

Chat equivalent of the helpers: `save_base X` = `salva la posa`, `save_marker X 31` = `salva la posa
rispetto al marker 31`, `grip open|close` = ✌️ / ✊.

**Replay** (all five devices): move the bench and/or the panel, then run the sequence. The first
saved pose is the viewing pose over the bench, so the replay starts by looking at the markers.

```bash
$GOTO --object pick_bench --move-cube 0.38 -0.45 --yaw 6   # the devices still in their nest go with it
$GOTO --object panel --move-cube 0.52 0.03 --yaw 8         # the panel elsewhere
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"
```

The 5 cm approach matters: one IK goal is one joint-space move, straight at its ends but bowed in
between; from 30 cm straight down to the slot the device swung ~4 cm sideways into the duct and was
clipped tilted 18 deg. On the way back up too (step 9 after `--height 0.05`).
Tested on 2026-12-14 (v1) through the services, fresh Isaac, teach then two replays: bench (0.38, -0.45) 6 deg +
panel (0.52, 0.03) 5 deg: 15/15 steps, ic60_1 clipped flat 0.3 mm from the moved slot; bench (0.34, -0.49)
-5 deg + panel (0.49, 0.05) -4 deg: 15/15, clipped flat, 6 mm along the rail. Needs the rubber finger pads
of the Isaac FR3 (`robots/fr3/robot.yaml` `gripper.pad_friction`, `pad_torsion_radius`): without them the
device swung 4-6 deg in the grip and slid 5-8 mm. After hours of runs in one Isaac session the arm stopped
tracking (joint 2 ~3 deg behind, grasp 1 cm off): restart Isaac.

On v2 (2026-12-19, [validation-v2-jazzy.md](validation-v2-jazzy.md)): teach 16/16 saves, `ic60_1`
clipped 1.7 mm from the slot; replay on a fresh Isaac 15/15, clipped 2.2 mm (bench and panel not
moved). The first replay stopped at step 2 (marker 31 seen 1.18 s before the lock, limit 0.5 s); the
second went through. Free the GPU for Isaac first: `ollama stop gemma4:12b`, `docker stop
arise_sam3_server` (with both loaded Isaac ran at 0.26 real time and saw no marker).

## Troubleshooting

- **`goto_cube`: "No grasp_cube on /sim/model_poses"**: the world isn't `pick_demo.sdf`.
- **Save relative to the marker fails / no `aruco_marker` TF**: is `rqt_image_view` (or any
  subscriber of `/aruco_single/*`) open? Is the marker in view? From 15 cm above the cube it is.
  The launch also needs `marker_id:=26 marker_size:=0.05`.
- **The gripper closes but nothing is grasped**: `sim_grasp` logs the distance. The TCP must be
  within 4 cm of the cube centre, so go to `goto_cube --height 0` first. The gripper must also
  go from open to closed: it starts closed.
- **Replay moves away first, then stops with a marker error**: an extra pose at the start of the sequence (step 1
  did not clear it, or a pose was saved by mistake). Clear and teach again.
- **Replay stops at the first step with a marker error**: the camera didn't see the marker from
  where the sequence started. Use the viewing pose of step 12.