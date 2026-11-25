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

## Start

```bash
# terminal 1: simulation + control stack + LLM (+ gestures from the laptop webcam)
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 world:=pick_demo.sdf \
  marker_id:=26 marker_size:=0.05 enable_llm:=true enable_gestures:=true
# terminal 2: camera view with the detected marker. Keep it open: aruco_single only
# processes images while something subscribes to one of its outputs.
ros2 run rqt_image_view rqt_image_view /aruco_single/result
# terminal 3: chat
ros2 run llm_app chatlive
# terminal 4: goto_cube and the other commands below
```

Wait for these log lines before starting:
- three lines `Configured and activated`;
- `grasp_cube found: released from the hand, ready.`;
- `LLM mistral loaded`.

## Script

**1. Status.** Chat: *"è tutto collegato?"*

**2. Clean start.** Chat: *"cancella le pose salvate"*. This backs up the old file to
`task_result/backup_poses_*.json`.

**3. Teach.** The pick poses are saved **relative to the marker**, so the robot finds the cube
wherever it is. The drop poses are saved **relative to the robot base**, so the cube always ends
in the green drop zone drawn on the table. The gripper starts **closed** in Gazebo, so open it
first:

| Step | Command | Save (chat) |
|---|---|---|
| open | ✌️ (opens and records it; in chat, *"apri la pinza e salvalo"* only records) | – |
| approach | `ros2 run arm_gz_bringup goto_cube` (15 cm above, marker in view) | *"salva la posa rispetto al marker"* |
| grasp | `goto_cube --height 0` | *"salva la posa rispetto al marker"* |
| close | ✊ (closes and records; log: `cube attached`) | – |
| lift | `goto_cube --height 0.15` | *"salva la posa rispetto al marker"* |
| above the zone | `goto_cube --zone --height 0.15` | *"salva la posa"* (base) |
| drop | `goto_cube --zone --height 0` | *"salva la posa"* |
| open | ✌️ (log: `cube released`) | – |
| retreat | `goto_cube --height 0.15` | *"salva la posa"* |

The first marker-relative save locks the marker, and all marker poses of the sequence use that
lock (`marker_lock_mode: once`). Using the chat for poses and gestures for the gripper puts two
input channels in the same video. The voice client works too.

**4. Move the cube** (any spot the camera can see from the viewing pose, any yaw):

```bash
ros2 run arm_gz_bringup goto_cube --move-cube 0.45 -0.12 --yaw 30
```

**5. Back to a viewing pose** (the camera must see the marker when the sequence starts):

```bash
ros2 topic pub --once /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: fr3_link0}, pose: {position: {x: 0.40, y: 0.0, z: 0.60}, orientation: {x: 0.9239, y: -0.3827, z: 0.0, w: 0.0}}}"
```

**6. Replay**: ☝️ then 🤟 within 3 s (or chat *"esegui la sequenza"*). The executor locks the
marker in its new place, the robot picks the cube there and drops it in the zone.

Tested on 2026-11-25: cube moved to (0.55, −0.15) and rotated −20°; replay `9 OK, 0 failed`,
cube dropped 1.5 cm from the zone centre (zone 14 × 14 cm).

## Troubleshooting

- **`goto_cube`: "No grasp_cube on /sim/model_poses"**: the world isn't `pick_demo.sdf`.
- **Save relative to the marker fails / no `aruco_marker` TF**: is `rqt_image_view` (or any
  subscriber of `/aruco_single/*`) open? Is the marker in view? From 15 cm above the cube it is.
  The launch also needs `marker_id:=26 marker_size:=0.05`.
- **The gripper closes but nothing is grasped**: `sim_grasp` logs the distance. The TCP must be
  within 4 cm of the cube centre, so go to `goto_cube --height 0` first. The gripper must also
  go from open to closed: it starts closed.
- **Replay stops at the first step with a marker error**: the camera didn't see the marker from
  where the sequence started. Use the viewing pose of step 5.
