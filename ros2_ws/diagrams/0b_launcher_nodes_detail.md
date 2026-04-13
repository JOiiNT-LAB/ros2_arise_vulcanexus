# 🎯 Nodi Lanciati da robot_vision_ik_traj_setup.launch

```mermaid
graph TB
    subgraph "Robot Hardware"
        ROBOT["🤖 UR10e Robot<br/>ros2_control Driver"]
    end
    
    subgraph "RealSense (External, Always Running)"
        REALSENSE["📷 RealSense D435i<br/>NOT in launcher"]
    end

    subgraph "robot_vision_ik_traj_setup.launch Nodes"
        STATIC_TF["🔧 Static TF Publisher<br/>hand_eye_transform.yaml<br/>─────────────<br/>Frame: camera → tool0<br/>Type: TransformStamped<br/>Read: calibration_results/"]
        
        FK["📊 FK Node<br/>Forward Kinematics<br/>─────────────<br/>Input: /joint_states<br/>Process: q → EE_pose<br/>Output: Pose on TF"]
        
        TASK_SAVE["💾 Task Saving Node<br/>Manages SavePose<br/>─────────────<br/>Service: /save_pose<br/>Storage: JSON file<br/>Types: ur_msgs.srv"]
        
        TASK_EXEC["🎯 Task Executor Node<br/>Sequential Execution<br/>─────────────<br/>Service: /execute_tasks<br/>Process: Load JSON<br/>Output: /target_cart_pose"]
        
        IK["📐 IK Trajectory Node<br/>Pinocchio Solver<br/>─────────────<br/>Input: /target_cart_pose<br/>Process: Pose → q angles<br/>Output: FollowJointTraj"]
    end

    subgraph "External Integration (Not in Launcher)"
        ARUCO["🎨 ArUco Detector<br/>aruco_ros<br/>─────────────<br/>Input: RealSense RGB<br/>Output: Markers in TF<br/>Topic: /aruco_poses"]
        
        LLM["🧠 LLM App Skill<br/>llm_app<br/>─────────────<br/>Input: User NL<br/>Process: Ollama<br/>Output: Service calls"]
    end

    subgraph "TF2 Tree"
        TF["🌳 TF2 Buffer<br/>─────────────<br/>base_link<br/>camera_frame<br/>tool0<br/>aruco_marker_*"]
    end

    %% Data Flows
    ROBOT -->|"/joint_states<br/>(JointState)"| FK
    FK -->|"EE transform<br/>(TF publish)"| TF
    
    ROBOT -->|"/scaled_joint_<br/>trajectory_controller<br/>/follow_joint_trajectory<br/>(action)"| IK
    
    STATIC_TF -->|"Publish<br/>camera → tool0"| TF
    
    REALSENSE -->|"RGB-D stream<br/>(sensor_msgs)"| ARUCO
    ARUCO -->|"marker TF<br/>Publish"| TF
    
    IK -->|"Subscribe<br/>/target_<br/>cartesian_pose"| TASK_EXEC
    TASK_EXEC -->|"TF lookups<br/>camera → base_link"| TF
    
    TASK_SAVE -->|"Persist JSON"| TASK_SAVE
    
    LLM -->|"Call: /save_pose"| TASK_SAVE
    LLM -->|"Call: /execute_tasks"| TASK_EXEC
    
    TF -->|"FK subscribes<br/>base_link"| FK
    TF -->|"IK uses for<br/>transforms"| IK
    
    %% Styling
    style STATIC_TF fill:#ffe082,stroke:#f57f17,stroke-width:2px
    style FK fill:#b2dfdb,stroke:#00796b,stroke-width:2px
    style TASK_SAVE fill:#c8e6c9,stroke:#558b2f,stroke-width:2px
    style TASK_EXEC fill:#bbdefb,stroke:#0d47a1,stroke-width:2px
    style IK fill:#f8bbd0,stroke:#880e4f,stroke-width:2px
    style TF fill:#fff9c4,stroke:#f9a825,stroke-width:2px
    style LLM fill:#e1bee7,stroke:#4a148c,stroke-width:2px
    style ARUCO fill:#ffccbc,stroke:#d84315,stroke-width:2px
    style ROBOT fill:#a5d6a7,stroke:#1b5e20,stroke-width:2px
    style REALSENSE fill:#81d4fa,stroke:#01579b,stroke-width:2px
```

---

## 📋 Tabella: Nodi del Launcher

| # | Nodo | Component | Input | Output | Port |
|---|------|-----------|-------|--------|------|
| 1 | static_transform_publisher | ur10e_ros2 | calibration_results/hand_eye_transform.yaml | TF: camera → tool0 | Part of launch |
| 2 | fk_node | ur10e_ros2 | /joint_states (from UR driver) | EE pose on TF2 | Base |
| 3 | task_saving_node_complete | ur10e_ros2 | Service /save_pose | JSON file (robot_poses_ws.json) | Port 8000+ |
| 4 | task_executor_node_complete | ur10e_ros2 | Service /execute_tasks | /target_cartesian_pose topic | Port 8000+ |
| 5 | ur10e_ik_trajectory_node | ur10e_ros2 | /target_cartesian_pose | FollowJointTrajectory action | Action server |

---

## 🔄 Message/Service Types

### Topics Published BY Launcher Nodes

```yaml
Static TF Publisher:
  - /tf (geometry_msgs/TransformStamped)
    Type: camera → tool0 (fixed)
  
FK Node:
  - /tf (geometry_msgs/TransformStamped)
    Type: base_link → tool0 (dynamic, updated ~10Hz)
  
Task Executor Node:
  - /target_cartesian_pose (geometry_msgs/PoseStamped)
    Type: Cartesian goal for IK solver
  - /ik_action_result (std_msgs/Bool)
    Type: Feedback from IK execution
  
IK Trajectory Node:
  - /ik_action_result (std_msgs/Bool)
    Type: True if IK reached target
```

### Topics Subscribed BY Launcher Nodes

```yaml
FK Node:
  - /joint_states (sensor_msgs/JointState)
    From: UR10e driver
    Content: q1..q6 angles + velocities

Task Executor Node:
  - /tf (lookup_transform)
    Type: TF queries to base_link, camera_frame
  - /ik_action_result
    Type: Feedback from IK node
  
IK Trajectory Node:
  - /target_cartesian_pose
    Type: From task executor
  - /joint_states (for feedback)
    Type: From UR driver
```

### Services PROVIDED BY Launcher Nodes

```yaml
Task Saving Node:
  - /save_pose (ur_msgs/SavePose)
    Input: task_name, save_mode, reference_frame
    Output: success, message
    Caller: llm_app skill
  
  - /clear_saved_poses (std_srvs/Trigger)
    Input: (none)
    Output: success, message
    Caller: llm_app skill

Task Executor Node:
  - /execute_saved_tasks (std_srvs/Trigger)
    Input: (none)
    Output: success, message
    Process: Sequentially execute JSON tasks
    Caller: llm_app skill
```

---

## ⏱️ Timing & Rates

| Node | Frequency | Latency | Notes |
|------|-----------|---------|-------|
| FK Node | ~10 Hz | <50ms | Updates EE pose from joint state |
| Static TF | 1 time only | N/A | Published once at startup |
| Task Executor | Service-based | Varies | Blocks until execution done |
| IK Node | ~2 Hz when active | <500ms | Pinocchio solving + trajectory generation |

---

## 🔐 Dependencies Between Nodes

```
Static TF Publisher (1)
    └─ Reads: calibration_results/hand_eye_transform.yaml

FK Node (2)
    ├─ Subscribes: /joint_states (from UR driver, NOT in launcher)
    └─ Publishes: TF tree

Task Saving Node (3)
    ├─ Calls from: llm_app (NOT in launcher)
    └─ Persists: robot_poses_ws.json

Task Executor Node (4)
    ├─ Calls from: llm_app (NOT in launcher)
    ├─ Reads: robot_poses_ws.json
    ├─ Lookups: TF2 transforms
    └─ Publishes: /target_cartesian_pose

IK Trajectory Node (5)
    ├─ Subscribes: /target_cartesian_pose (from Task Executor)
    ├─ Publishes: FollowJointTrajectory action
    └─ Uses: URDF from ur_description
```

---

## 🔍 Execution Order

```
t=0s:  Launch file starts
  ├─ Load calibration YAML
  ├─ Start static_transform_publisher → publishes camera→tool0
  ├─ Start fk_node → subscribes /joint_states
  ├─ Start task_saving_node → service ready
  ├─ Start task_executor_node → service ready
  └─ Start ur10e_ik_trajectory_node → ready for poses

t=1s:  System fully operational
  ├─ FK node receives /joint_states, publishes EE pose
  ├─ TF tree complete: base_link → tool0
  ├─ Services /save_pose and /execute_tasks available
  └─ Ready to receive LLM commands
```

---

## ✅ System Health Check

To verify all launcher nodes are running:

```bash
# Check nodes
ros2 node list | grep -E "static_transform|fk_node|task_saving|task_executor|ik_"

# Expected output:
# /camera_hand_eye_tf_publisher (static_transform_publisher)
# /fk_node
# /task_executor_node_complete
# /task_saving_node_complete
# /ur10e_ik_trajectory_node

# Check topics
ros2 topic list | grep -E "joint_states|target_cartesian|ik_action"

# Check services
ros2 service list | grep -E "save_pose|execute_tasks|clear"
```

---

## 🎯 Integration with LLM App

The **llm_app** (NOT in launcher, runs separately) orchestrates everything:

```python
def run_skill(command: str):
    # 1. Send to Ollama
    json_result = ollama_inference(command)
    
    # 2. Based on intent, call launcher node services
    if json_result.intent == "save_pose":
        response = save_pose_client.call(SavePose.Request(...))
        # → Calls task_saving_node service
    
    elif json_result.intent == "execute_tasks":
        response = execute_client.call(Trigger.Request())
        # → Calls task_executor_node service
        # → task_executor publishes to IK node
        # → IK node sends to robot
    
    # 3. Return result to user
    return response.message
```

This orchestration makes the entire system **modular and scalable**! 🚀
