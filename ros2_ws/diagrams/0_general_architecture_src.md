# 🏗️ Diagramma Generale - Architettura Completa src/

```mermaid
graph TB
    subgraph "Hardware & External"
        REALSENSE["📷 RealSense Camera<br/>(Intel D435i)<br/>NOT in launcher<br/>but used by system"]
        ROBOT["🤖 UR10e Robot<br/>ros2_control hardware<br/>Joint controllers"]
    end

    subgraph "Launch: robot_vision_ik_traj_setup.launch"
        LAUNCHER["🚀 Service Launcher<br/>Starts core nodes"]
        
        STATIC_TF["Static TF Publisher<br/>Hand-Eye Calib<br/>(calibration_results/)"]
        
        FK["FK Node<br/>Forward Kinematics<br/>joint_states → EE pose"]
        
        TASK_SAVE["Task Saving Node<br/>SavePose Service<br/>JSON persistence"]
        
        TASK_EXEC["Task Executor Node<br/>Sequential execution<br/>TF2 transforms"]
        
        IK["IK Node<br/>(Pinocchio)<br/>Cartesian → Joint angles"]
    end

    subgraph "Active Packages"
        UR10E_PKG["<b>ur10e_ros2</b><br/>Core robot control<br/>- FK node<br/>- IK node<br/>- Task executor<br/>- Task saving"]
        
        LLM_PKG["<b>llm_app</b><br/>Skill ROS2 Node<br/>- NL → JSON<br/>- Service orchestrator<br/>- Ollama integration"]
        
        UR_MSGS["<b>ur_msgs</b><br/>Custom messages<br/>SavePose.srv<br/>GripperCommand.srv"]
        
        ARUCO_PKG["<b>aruco_ros</b><br/>ArUco detection<br/>- Marker detection<br/>- TF publishing<br/>- Pose estimation"]
        
        HANDEYE["<b>handeye_ros2</b><br/>Hand-eye calib<br/>- YAML storage<br/>- Transform estimation"]
    end

    subgraph "Passive/Unused Packages"
        HRI_PKG["❌ libhri<br/>(C++ HRI library)<br/>Not currently used"]
        
        HRI_MSGS["❌ hri_msgs<br/>HRI messages<br/>Not needed yet"]
        
        HRI_RVIZ["❌ hri_rviz<br/>RViz plugin<br/>Not used"]
        
        HUMAN_DESC["❌ human_description<br/>URDF: Human<br/>Not needed"]
        
        VOICE["❌ voice_command<br/>interpreter<br/>Not integrated"]
        
        STD_SKILLS["❌ std_skills<br/>Message defs<br/>Not used"]
        
        LLM_MSGS["❌ llm_app_skill_msgs<br/>LLM skill messages<br/>Alternative api"]
        
        HRI_ACTIONS["❌ hri_actions_msgs<br/>HRI actions<br/>Not used"]
        
        QBSHIN["❌ qbshin-ros<br/>Soft hand gripper<br/>Different hw"]
        
        PYHRI["❌ pyhri<br/>Python HRI<br/>Not used"]
    end

    subgraph "Data Storage"
        JSON_POSES["robot_poses_ws.json<br/>Saved poses<br/>(task_result/)"]
        
        CALIB_YAML["hand_eye_transform.yaml<br/>Calibration data<br/>(calibration_results/)"]
    end

    subgraph "ROS2 Core Infrastructure"
        ROS_MSGS["std_msgs, geometry_msgs<br/>sensor_msgs<br/>trajectory_msgs"]
        
        ROS_CONTROL["ros2_control<br/>Controller framework<br/>JointTrajectory"]
        
        TF2["TF2 System<br/>base_link<br/>camera_frame<br/>aruco_marker_*"]
    end

    %% Hardware Inputs
    REALSENSE -->|"RGB-D stream"| ARUCO_PKG
    REALSENSE -->|"Camera intrinsics"| HANDEYE
    
    ROBOT -->|"/joint_states"| FK
    
    %% Launcher starts nodes
    LAUNCHER -->|"starts"| STATIC_TF
    LAUNCHER -->|"starts"| FK
    LAUNCHER -->|"starts"| TASK_SAVE
    LAUNCHER -->|"starts"| TASK_EXEC
    LAUNCHER -->|"starts"| IK
    
    %% Calibration chain
    CALIB_YAML -->|"load"| STATIC_TF
    STATIC_TF -->|"publish TF<br/>camera → tool0"| TF2
    
    %% FK Chain
    FK -->|"subscribe<br/>joint_states"| ROBOT
    FK -->|"publish EE pose"| TF2
    
    %% Task Saving
    TASK_SAVE -->|"SavePose.srv"| UR_MSGS
    TASK_SAVE -->|"persist"| JSON_POSES
    TASK_SAVE -->|"forward to"| LLM_PKG
    
    %% Task Execution
    TASK_EXEC -->|"load"| JSON_POSES
    TASK_EXEC -->|"TF lookups"| TF2
    TASK_EXEC -->|"publish target"| IK
    
    %% IK Chain
    IK -->|"subscribe<br/>/target_cart_pose"| ARUCO_PKG
    IK -->|"URDF model"| ROS_CONTROL
    IK -->|"publish trajectory"| ROBOT
    IK -->|"feedback"| TASK_EXEC
    
    %% LLM Integration
    LLM_PKG -->|"call services"| TASK_SAVE
    LLM_PKG -->|"call services"| TASK_EXEC
    LLM_PKG -->|"uses messages"| UR_MSGS
    LLM_PKG -->|"uses messages"| ROS_MSGS
    
    %% ArUco Integration
    ARUCO_PKG -->|"publish markers"| TF2
    ARUCO_PKG -->|"uses messages"| ROS_MSGS
    
    %% Hand-Eye Calib
    HANDEYE -->|"YAML → TF"| CALIB_YAML
    
    %% Unused packages (gray, no connections)
    style HRI_PKG fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style HRI_MSGS fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style HRI_RVIZ fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style HUMAN_DESC fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style VOICE fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style STD_SKILLS fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style LLM_MSGS fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style HRI_ACTIONS fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style QBSHIN fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    style PYHRI fill:#e0e0e0,stroke:#999999,stroke-width:1px,color:#666666
    
    %% Active styling
    style UR10E_PKG fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style LLM_PKG fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style UR_MSGS fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style ARUCO_PKG fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
    style HANDEYE fill:#fce4ec,stroke:#880e4f,stroke-width:2px
    
    style REALSENSE fill:#bbdefb,stroke:#1565c0,stroke-width:3px
    style ROBOT fill:#c8e6c9,stroke:#558b2f,stroke-width:3px
    
    style LAUNCHER fill:#fff59d,stroke:#f57f17,stroke-width:2px
    style TF2 fill:#fff9c4,stroke:#f9a825,stroke-width:2px
```

---

## 📊 Spiegazione per Sezioni

### 🚀 **Launch: robot_vision_ik_traj_setup.launch**

Il launcher avvia **5 nodi principali** di ur10e_ros2:

| Nodo | Funzione |
|------|----------|
| **Static TF Publisher** | Pubblica trasformazione hand-eye calibrata da YAML |
| **FK Node** | Legge `/joint_states` → calcola EE pose |
| **Task Saving Node** | Riceve richieste SavePose, persiste su JSON |
| **Task Executor Node** | Carica JSON, applica TF2, pubblica pose target |
| **IK Node (Pinocchio)** | Riceve pose cartesiana → calcola joint angles |

---

### 🟠 **Active Packages** (Realmente Utilizzati)

#### **ur10e_ros2** (Core)
- Contiene tutti e 5 i nodi del launcher
- Dipende da: ur_msgs, ROS2 core, Pinocchio
- Pubblica/subscribe su: `/joint_states`, `/target_cartesian_pose`, `/ik_action_result`

#### **llm_app** (NL Interface)
- Skill ROS2 Lifecycle Node
- Converte comandi NL → JSON via Ollama
- Chiama servizi di ur10e_ros2
- Non è nel launcher (viene gestito separatamente)

#### **ur_msgs** (Custom Messages)
- Definisce: `SavePose.srv`, `GripperCommand.srv`
- Usato da sia llm_app che ur10e_ros2

#### **aruco_ros** (Vision)
- Rileva marker ArUco dalla RealSense
- Pubblica trasformazioni nel TF2 tree
- Gestito separatamente (non nel launcher)

#### **handeye_ros2** (Calibration)
- Genera YAML di calibrazione hand-eye
- Static TF publisher legge questo file
- Non nel launcher ma prequisito

---

### 🔴 **Unused Packages** (Grigi nel Diagramma)

| Pacchetto | Motivo Non Usato |
|-----------|-----------------|
| **libhri, hri_msgs, hri_rviz** | HRI non ancora integrato nel workflow |
| **voice_command_interpreter** | NL input via LLM app, non voice |
| **human_description** | Non c'è umano nel task |
| **std_skills, llm_app_skill_msgs** | Skill manager non utilizzato |
| **qbshin-ros** | Gripper è diverso (UR built-in) |
| **pyhri** | HRI non integrato |

---

### 🎥 **Hardware Esterno**

#### **RealSense Camera (Blu Forte - 📷)**
```
Status: ✅ UTILIZZATO ma NON nel launcher
- Alimentato via USB (sempre attivo)
- Stream RGB-D continuous
- ArUco detection legge da questo stream
- Fornisce camera_frame nel TF tree
```

#### **UR10e Robot (Verde Forte - 🤖)**
```
Status: ✅ CONTROLLATO dal launcher via ros2_control
- Pubblica /joint_states
- Riceve FollowJointTrajectory actions
- FK legge state, IK scrive commands
```

---

### 📋 **Flusso di Dati Completo**

#### **Scenario: User chiede "Save pick on marker"**

```
1. [LLM App]
   Riceve: "Save pick on marker"
   ↓
2. [Ollama NL→JSON]
   {intent: save_pose, save_mode: 2, reference_frame: aruco_marker_5}
   ↓
3. [LLM App → Task Saving Service]
   Chiama SavePose.srv
   ↓
4. [Task Saving Node]
   - Legge FK node (EE pose attuale)
   - Legge TF2 (marker position)
   - Calcola offset relativo
   ↓
5. [JSON Storage]
   Salva in robot_poses_ws.json
   ↓
6. [LLM App riceve Result]
   ✓ Pose saved as pick_aruco
```

---

#### **Scenario: User chiede "Execute all tasks"**

```
1. [LLM App]
   Riceve: "Execute all tasks"
   ↓
2. [Task Executor Service]
   Chiama Trigger: /execute_saved_tasks
   ↓
3. [Task Executor Node]
   Carica JSON
   ↓
4. [TF2 Buffer]
   - Legge marker_position (da aruco_ros)
   - Legge base_link (robot origin)
   - Applica trasformazione
   ↓
5. [Publish on /target_cartesian_pose]
   Target pose in base_link
   ↓
6. [IK Node (Pinocchio)]
   Riceve pose cartesiana
   Calcola 6 joint angles
   ↓
7. [Publish FollowJointTrajectory]
   Robot controller esegue movimento
   ↓
8. [Robot Movement]
   Raggiunge la posizione target
   ↓
9. [IK Result Feedback]
   Pubblica /ik_action_result = true
   ↓
10. [Task Executor]
    Aspetta feedback, passa al task successivo
    ↓
11. [LLM App riceve Result]
    ✓ All tasks completed successfully
```

---

### 🔗 **Dipendenze Build-Time**

```
llm_app
├─ ur_msgs (messages)
├─ llm_app_skill_msgs (action)
└─ rclpy, lifecycle_msgs, launch_pal

ur10e_ros2
├─ ur_msgs (messages)
├─ pinocchio (IK solver)
├─ ros2_control (controller manager)
├─ tf2_ros (transforms)
└─ geometry_msgs, std_msgs

aruco_ros
├─ aruco_msgs
├─ cv_bridge (OpenCV ↔ ROS)
├─ image_transport
└─ sensor_msgs

handeye_ros2
├─ geometry_msgs
├─ tf2_ros
└─ sensor_msgs
```

---

### 🎯 **Cosa Potrebbe Essere Aggiunto**

Se volessi espandere il sistema:

| Funzionalità | Pacchetto | Stato |
|--------------|-----------|--------|
| Voice commands | voice_command_interpreter | Pronto, non integrato |
| HRI (Human awareness) | libhri + hri_msgs | Disponibile, non usato |
| Soft hand gripper | qbshin-ros | Diverso HW, non usato |
| Monitoring UI | hri_rviz | Disponibile, non usato |

---

## 📌 Riepilogo Architettura

```
┌─────────────────────────────────────────────────────────┐
│                    USER INPUT                           │
│              (NL via LLM App)                           │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
    ┌───▼────┐          ┌────────▼──────┐
    │ LLM    │          │ Task Executor  │
    │ App    │          │ (Persistence)  │
    └───┬────┘          └────────┬───────┘
        │                        │
    ┌───▼────────────────────────▼──────┐
    │         ur10e_ros2 Core            │
    │  ├─ FK (Forward Kinetics)          │
    │  ├─ IK (Inverse Kinematics)        │
    │  ├─ Task Executor (Sequential)     │
    │  └─ Task Saving (Persistence)      │
    └───┬─────────────────────┬──────────┘
        │                     │
   ┌────▼──┐  ◄──TF2───►  ┌──▼──────┐
   │ Robot │             │ RealSense│
   │UR10e  │  ◄──FKsub   │ Camera   │
   └───────┘  └───Topic───┘────┬─────┘
                                │
                          ArUco Detection
                          (handeye calib)
```

Tutto gira con **robot_vision_ik_traj_setup.launch** più RealSense sempre attiva! 🚀
