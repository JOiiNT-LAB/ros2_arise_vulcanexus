# Validation tutorial: move → save → replay

A smoke test after a fresh build, and a guided tour of the pipeline:
`/target_cartesian_pose` (motion) → `/save_pose` (teaching) → `/execute_saved_tasks` (replay).

## Automated version

With the stack running (step 0), one command does move → confirm arrival on `/fk_pose` → save
→ replay → cleanup and prints PASS/FAIL (exit code 1 on failure, usable in CI):

```bash
ros2 run generic_arm_controller validate_pipeline                       # UR10e defaults
ros2 run generic_arm_controller validate_pipeline \
  --base-frame fr3_link0 --pose1 0.3,0.0,0.5 --pose2 0.3,0.0,0.3          # FR3 simulation
```

For another robot pass its `base_frame` and two poses it can reach. The saved sequence must be
empty, or the replay would run your steps too and the cleanup would clear them: the tool refuses
to start otherwise (`/clear_saved_poses` empties it and keeps a backup). The rest of this page is
the same test by hand, to see what each call does.

## 0. Start the stack (simulation)

```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e enable_llm:=false
```

Then, in a second terminal:

```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
```

The poses below are for the UR10e (`base_link`). For `robot:=fr3` use `frame_id: 'fr3_link0'`
and poses within its reach (e.g. x 0.3, z 0.3–0.5); find others by jogging and reading
`/fk_pose`.

## 1. Move the arm

One `--once` publish per pose. Trajectories last at least 3 s (`trajectory_duration`), longer if
`max_joint_speed` requires it: wait for the arm to stop before the next pose.

```bash
# Pose A: home, arm up
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose B: lower, centred
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose C: off to the side
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.50, y: 0.30, z: 0.30}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
```

✅ The arm reaches each pose in Gazebo, and `ros2 topic echo /fk_pose --once` is close to it.
If it doesn't move, the `ik_trajectory_node` log says why the IK refused the pose (also
published on `/ik_action_result_reason`: keep an `echo` on it open while you publish).

## 2. Teach: pose A → close gripper → pose B

```bash
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_home', reference_frame: ''}"

ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"
ros2 service call /save_gripper_action generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"

ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_lower', reference_frame: ''}"
```

✅ Every call returns `success: true` and `ros2_ws/src/task_result/robot_poses_ws.json` grows by
one entry per call, in order.

## 3. Replay

```bash
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"
```

✅ The arm repeats pose A → gripper close → pose B on its own and the service returns `success: true`.

## 4. Reset

```bash
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"
```

## 5. Optional: the same through the chat

Start the stack without `enable_llm:=false`, then:

```bash
ros2 run arise_llm_app chatlive
```
```
Prompt >>> save current position
Prompt >>> close the gripper
Prompt >>> execute tasks
```

## What each step proves

| Step | Confirms |
|---|---|
| 1 | Gazebo bringup for `robot:=`, IK and trajectory execution (`ik_trajectory_node`) |
| 2 | `task_saving_node_complete` writes the sequence to `task_result/*.json` |
| 3 | `task_executor_node_complete` replays it in order |
| 5 | `llm_app` → intent → the same services, end to end |
