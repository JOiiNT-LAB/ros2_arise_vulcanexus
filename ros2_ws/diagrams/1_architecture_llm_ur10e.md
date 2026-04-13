# Integrazione Dettagliata: llm_app ↔ ur10e_ros2

```mermaid
graph TB
    subgraph "LLM App Skill"
        LLM_APP_SKILL["<b>LlmAppSkillImpl</b><br/>(Lifecycle Node)<br/>ROS Action Server"]
        OLLAMA["Ollama LLM<br/>(mistral)<br/>localhost:11434"]
        
        PROMPT["NL → JSON Converter<br/>Prompt Template<br/>- save_pose<br/>- gripper<br/>- clear_poses<br/>- execute_tasks"]
        
        SERVICE_CALLER["Service Caller<br/>call_service()"]
    end

    subgraph "UR10e Control Stack"
        TASK_EXE["<b>TaskExecutorNode</b><br/>Manages task execution<br/>from JSON file"]
        
        IK_NODE["<b>UR10eIKTrajectoryNode</b><br/>Pinocchio IK Solver<br/>6-DOF Inverse Kinematics"]
        
        TRAJ_CTRL["Joint Trajectory<br/>Controller<br/>/scaled_joint_trajectory<br/>_controller/follow<br/>_joint_trajectory"]
        
        GRIPPER["Gripper Control<br>Service Handler<br/>/gripper_control"]
    end

    subgraph "Pose Management"
        SAVE_POSE_SRV["<b>SavePose Service</b><br/>/save_pose<br/>(ur_msgs.srv)<br/>Saves poses to JSON<br/>- save_mode: 0/1/2<br/>- reference_frame"]
        
        JSON_FILE["robot_poses_ws.json<br/>Persistent Storage<br/>Task name + Transform"]
        
        CLEAR_POSES["<b>ClearPoses Service</b><br/>/clear_saved_poses<br/>(std_srvs.srv.Trigger)"]
    end

    subgraph "Transform & Coordinate Systems"
        TF_BUFFER["TF2 Buffer<br/>base_link<br/>camera_frame<br/>aruco_marker_*"]
        
        MARKER_POSE["MarkerPoseTransformer<br/>ArUco → Pose conversion"]
    end

    subgraph "ROS2 Core Messages"
        POSE_STAMPED["PoseStamped<br/>/target_cartesian_pose<br/>(geometry_msgs)"]
        IK_RESULT["IK Result Topic<br/>/ik_action_result<br/>(Bool)"]
        JOINT_STATE["JointState<br/>/joint_states"]
    end

    %% User Input Flow
    INPUT["<b>User Natural Language</b><br/>e.g. 'pick the object'"]
    
    %% LLM App Flow
    INPUT -->|"Action Goal"| LLM_APP_SKILL
    LLM_APP_SKILL -->|"send command"| OLLAMA
    OLLAMA -->|"generate JSON"| PROMPT
    PROMPT -->|"parse response"| LLM_APP_SKILL
    LLM_APP_SKILL -->|"call_service()"| SERVICE_CALLER
    
    %% Service Calls
    SERVICE_CALLER -->|"SavePose Request"| SAVE_POSE_SRV
    SERVICE_CALLER -->|"GripperCommand Request"| GRIPPER
    SERVICE_CALLER -->|"Trigger: execute_tasks"| TASK_EXE
    SERVICE_CALLER -->|"Trigger: clear_poses"| CLEAR_POSES
    
    %% Pose Storage Chain
    SAVE_POSE_SRV -->|"save_mode:<br/>0=world, 1=camera,<br/>2=aruco"| JSON_FILE
    JSON_FILE -->|"load on execute"| TASK_EXE
    CLEAR_POSES -->|"clear"| JSON_FILE
    
    %% Task Execution Chain
    TASK_EXE -->|"load poses"| JSON_FILE
    TASK_EXE -->|"TF transformations"| TF_BUFFER
    TF_BUFFER -->|"provides transforms"| TASK_EXE
    TASK_EXE -->|"publish pose"| POSE_STAMPED
    
    %% IK Computation
    POSE_STAMPED -->|"subscribe: /target_cartesian_pose"| IK_NODE
    IK_NODE -->|"Pinocchio<br/>URDF from<br/>ur_description"| IK_NODE
    IK_NODE -->|"computed joint angles"| TRAJ_CTRL
    
    %% Feedback Loop
    TRAJ_CTRL -->|"status"| IK_NODE
    IK_NODE -->|"publish result"| IK_RESULT
    IK_RESULT -->|"wait for completion"| TASK_EXE
    
    %% Gripper Control
    GRIPPER -->|"command: open/close"| GRIPPER
    
    %% Pose Saving from Markers
    MARKER_POSE -->|"convert ArUco<br/>to Pose"| SAVE_POSE_SRV
    
    %% Return Result
    SERVICE_CALLER -->|"✓ Result Message"| LLM_APP_SKILL
    LLM_APP_SKILL -->|"Action Goal Result"| INPUT

    %% Styling
    style LLM_APP_SKILL fill:#e8f5e9,stroke:#2e7d32,stroke-width:3px
    style TASK_EXE fill:#fff3e0,stroke:#e65100,stroke-width:3px
    style IK_NODE fill:#fff3e0,stroke:#e65100,stroke-width:3px
    style INPUT fill:#bbdefb,stroke:#1565c0,stroke-width:2px
    style OLLAMA fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
    style SAVE_POSE_SRV fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style TF_BUFFER fill:#fce4ec,stroke:#880e4f,stroke-width:2px
```

## Descrizione

Questo diagramma mostra l'**architettura completa** dell'integrazione tra:
- **llm_app**: skill ROS2 che converte linguaggio naturale in comandi
- **ur10e_ros2**: stack di controllo del robot manipolatore

### Componenti Principali:

1. **LLM App Skill**: Nodo lifecycle che espone un'azione ROS
2. **Ollama LLM**: Modello locale (mistral) per generare JSON dai comandi NL
3. **Service Caller**: Orchestratore dei servizi ROS
4. **TaskExecutor**: Carica ed esegue sequenze di pose
5. **IK Solver**: Calcola soluzione di cinematica inversa usando Pinocchio
6. **Pose Management**: Salvataggio persistente in JSON con 3 modalità
7. **Transform System**: TF2 per gestire trasformazioni di coordinate
