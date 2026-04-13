# Modalità di Salvataggio, Transform & IK Computation

```mermaid
graph TB
    subgraph "Save Mode Explanation"
        MODE0["<b>Mode 0: World/Base Frame</b><br/>save_mode = 0<br/>───────────────────<br/>✓ Absolute pose in robot base<br/>✓ Repeatable reference frame<br/>✓ Best for: fixed positions<br/><br/>Frame: base_link"]
        
        MODE1["<b>Mode 1: Camera Frame</b><br/>save_mode = 1<br/>───────────────────<br/>✓ Relative to camera mounting<br/>✓ For vision-based operations<br/>✓ Best for: object tracking<br/><br/>Frame: camera_frame<br/>(transforms to base_link)"]
        
        MODE2["<b>Mode 2: ArUco Markers</b><br/>save_mode = 2<br/>───────────────────<br/>✓ Relative to detected markers<br/>✓ Dynamic workspace definition<br/>✓ Best for: adaptive tasks<br/><br/>Frame: aruco_marker_<id><br/>(transforms to base_link)"]
    end

    subgraph "Coordinate Transformation Pipeline"
        JSON_STORAGE["JSON File Entry<br/>───────────────<br/>{<br/>  task_name: 'pick',<br/>  source_frame: 'camera_frame',<br/>  transform: {<br/>    translation: {x,y,z},<br/>    rotation: {x,y,z,w}<br/>  }<br/>}"]
        
        TF2_LOOKUP["TF2 Lookup<br/>───────────────<br/>Request transform from<br/>source_frame → base_link<br/><br/>Timeout: 1 second<br/>Uses TransformListener"]
        
        FINAL_POSE["Final Pose<br/>───────────────<br/>PoseStamped<br/>header.frame_id = 'base_link'<br/>ready for IK solver"]
    end

    subgraph "IK Computation Details"
        IK_INPUT["IK Input<br/>───────────────<br/>PoseStamped in base_link<br/>- Position (x, y, z)<br/>- Orientation (quat)"]
        
        PINOCCHIO["Pinocchio Solver<br/>───────────────<br/>• Load URDF from ur_description<br/>• Build 6-DOF model<br/>• Numerical IK (CRBA)<br/>• 2 iterations typically"]
        
        JOINT_ANGLES["Joint Angles<br/>───────────────<br/>[q1, q2, q3, q4, q5, q6]<br/>shoulder_pan_joint<br/>shoulder_lift_joint<br/>elbow_joint<br/>wrist_1_joint<br/>wrist_2_joint<br/>wrist_3_joint"]
        
        TRAJECTORY["Trajectory<br/>───────────────<br/>JointTrajectoryPoint<br/>- positions: [q1..q6]<br/>- velocities: [0..0]<br/>- time_from_start"]
    end

    subgraph "Execution Flow"
        EXEC_START["Execute Saved Tasks<br/>start"]
        
        LOOP_POSE["For Each Pose in JSON"]
        
        TF_DECISION{{"Is source_frame<br/>== base_link?"}}
        
        SKIP_TF["No TF needed<br/>Use pose directly"]
        
        DO_TF["YES<br/>Perform TF2<br/>transformation"]
        
        PUBLISH["Publish to<br/>/target_cartesian_pose"]
        
        SUBSCRIBE["IK Node subscribes<br/>computes trajectory"]
        
        SEND_TRAJ["Send to controller<br/>action server"]
        
        WAIT_RESULT["Wait for<br/>/ik_action_result<br/>max 20 sec"]
        
        CHECK_SUCCESS{{"Success?"}}
        
        NEXT["→ Next Pose"]
        
        TIMEOUT["⚠️ Timeout/<br/>Failure"]
    end

    %% Save Mode Connections
    MODE0 --> JSON_STORAGE
    MODE1 --> JSON_STORAGE
    MODE2 --> JSON_STORAGE

    %% Transformation Pipeline
    JSON_STORAGE --> TF2_LOOKUP
    TF2_LOOKUP --> FINAL_POSE
    FINAL_POSE --> IK_INPUT

    %% IK Pipeline
    IK_INPUT --> PINOCCHIO
    PINOCCHIO --> JOINT_ANGLES
    JOINT_ANGLES --> TRAJECTORY

    %% Execution Flow
    EXEC_START --> LOOP_POSE
    LOOP_POSE --> TF_DECISION
    TF_DECISION -->|stream_frame == base_link| SKIP_TF
    TF_DECISION -->|otherwise| DO_TF
    DO_TF --> PUBLISH
    SKIP_TF --> PUBLISH
    PUBLISH --> SUBSCRIBE
    SUBSCRIBE --> SEND_TRAJ
    SEND_TRAJ --> WAIT_RESULT
    WAIT_RESULT --> CHECK_SUCCESS
    CHECK_SUCCESS -->|✓ true| NEXT
    CHECK_SUCCESS -->|✗ false| TIMEOUT
    NEXT --> LOOP_POSE
    TIMEOUT --> LOOP_POSE

    %% Styling
    style MODE0 fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style MODE1 fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px
    style MODE2 fill:#ffe0b2,stroke:#f57c00,stroke-width:2px
    style PINOCCHIO fill:#e8f5e9,stroke:#388e3c,stroke-width:2px
    style FINAL_POSE fill:#fff9c4,stroke:#f9a825,stroke-width:2px
    style IK_INPUT fill:#fff9c4,stroke:#f9a825,stroke-width:2px
```

## Modalità di Salvataggio

| Mode | Frame | Caso d'Uso | Necessita TF2 |
|------|-------|-----------|---------------|
| **0** | `base_link` | Posizioni fisse assolute (home, safe pos) | ✗ No |
| **1** | `camera_frame` | Vision-based picking, object detection | ✓ Sì |
| **2** | `aruco_marker_*` | Adaptive tasks, dynamic workspace | ✓ Sì |

### **Save Mode 0: World/Base Frame**
- Salva la posa direttamente in coordinate assolute del robot
- Nessuna trasformazione richiesta
- Ideale per posizioni di riferimento fisso
- Esempio: home position, safe configuration

### **Save Mode 1: Camera Frame**
- Salva posa relativa al frame della camera
- Durante esecuzione, applica trasformazione TF2: `camera_frame` → `base_link`
- Ideale per picking basato su vision
- Richiede che il camera_frame sia pubblicato nel TF tree

### **Save Mode 2: ArUco Markers**
- Salva posa relativa a un marker ArUco rilevato
- Durante esecuzione, applica trasformazione: `aruco_marker_<id>` → `base_link`
- Ideale per task adattativi dove il workspace cambia
- Richiede che i marker siano rilevati e pubblicati nel TF tree

## Pipeline di Trasformazione

```
JSON Storage
    ↓
    {task_name, source_frame, transform}
    ↓
TF2 Lookup
    ↓
    lookup_transform(source_frame → base_link)
    ↓
Final Pose
    ↓
    PoseStamped in base_link (ready for IK)
```

## IK Computation (Pinocchio)

### Input
- **PoseStamped** con frame `base_link`
- Posizione (x, y, z) in metri
- Orientamento in quaternioni (x, y, z, w)

### Processo
1. Carica URDF dal package `ur_description`
2. Costruisce modello 6-DOF Pinocchio
3. Risolve cinematica inversa numerica (CRBA)
4. Tipicamente 2 iterazioni per convergenza

### Output
- **Angoli giunti** [q1, q2, q3, q4, q5, q6]
- **JointTrajectoryPoint** pronto per il controller
- **Feedback** su `/ik_action_result` (Bool: success/fail)

## Execution Flow

Per ogni posa nel JSON:
1. **Check**: source_frame == base_link?
   - **SÌ** → Usa posa direttamente
   - **NO** → Applica TF2 transformation
2. Pubblica su `/target_cartesian_pose`
3. IK Solver sottoscrive e calcola angoli
4. Invia FollowJointTrajectory action al controller
5. Aspetta `/ik_action_result` (max 20 sec)
6. Se successo → prossima posa
7. Se fallimento/timeout → salta e continua
