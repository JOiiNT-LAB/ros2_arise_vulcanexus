# Workflow Sequenziale: llm_app → ur10e_ros2

```mermaid
sequenceDiagram
    participant User as 👤 User<br/>(Natural Language)
    participant LLM as 🤖 llm_app<br/>(Skill)
    participant Ollama as 🧠 Ollama LLM<br/>(NL→JSON)
    participant SaveSrv as 💾 SavePose<br/>Service
    participant Storage as 📄 JSON File<br/>robot_poses_ws.json
    participant TaskExe as 🎯 TaskExecutor<br/>Node
    participant IK as 📐 IK Solver<br/>(Pinocchio)
    participant Robot as 🤖 UR10e Robot<br/>Controller

    rect rgb(100, 149, 237)
    note over User,Robot: Scenario 1: Record a Pose (save_pose intent)
    User->>LLM: "Save this position"
    LLM->>Ollama: POST {command, prompt}
    Ollama-->>LLM: {intent: "save_pose", save_mode: 0, task_name: "home"}
    LLM->>SaveSrv: SavePose.Request<br/>(save_mode=0, task_name="home")
    SaveSrv->>Storage: Save pose to JSON<br/>{task_name, transform,<br/>source_frame, timestamp}
    Storage-->>SaveSrv: ✓ Success
    SaveSrv-->>LLM: Result message
    LLM-->>User: ✓ "Pose saved as 'home'"
    end

    rect rgb(144, 238, 144)
    note over User,Robot: Scenario 2: Execute Saved Tasks (execute_tasks intent)
    User->>LLM: "Execute all tasks"
    LLM->>Ollama: POST {command, prompt}
    Ollama-->>LLM: {intent: "execute_tasks"}
    LLM->>TaskExe: Trigger /execute_saved_tasks
    TaskExe->>Storage: Load robot_poses_ws.json
    Storage-->>TaskExe: [{task1}, {task2}, ...]
    
    loop For each pose in JSON
        TaskExe->>TaskExe: TF2 transform to base_link<br/>(if needed)
        TaskExe->>IK: Publish /target_cartesian_pose
        IK->>IK: Compute IK using Pinocchio<br/>URDF for UR10e<br/>(6 DOF → joint angles)
        IK->>Robot: FollowJointTrajectory<br/>Action Goal
        Robot-->>IK: Joint trajectory executed
        IK->>IK: Monitor action feedback
        IK->>TaskExe: Publish /ik_action_result<br/>(Bool: success/fail)
        TaskExe->>TaskExe: Wait for result<br/>(timeout: 20s)
    end
    
    TaskExe-->>LLM: ✓ All tasks completed
    LLM-->>User: ✓ "All tasks executed successfully"
    end

    rect rgb(255, 165, 0)
    note over User,Robot: Scenario 3: Control Gripper (gripper intent)
    User->>LLM: "Open the gripper"
    LLM->>Ollama: POST {command, prompt}
    Ollama-->>LLM: {intent: "gripper", command: "open"}
    LLM->>SaveSrv: GripperCommand.Request<br/>(command="open")
    SaveSrv->>Robot: Send gripper PWM<br/>or torque command
    Robot-->>SaveSrv: ✓ Gripper opened
    SaveSrv-->>LLM: Result message
    LLM-->>User: ✓ "Gripper opened"
    end

    rect rgb(240, 128, 128)
    note over User,Robot: Scenario 4: Clear All Poses (clear_poses intent)
    User->>LLM: "Clear all saved poses"
    LLM->>Ollama: POST {command, prompt}
    Ollama-->>LLM: {intent: "clear_poses"}
    LLM->>Storage: Trigger /clear_saved_poses
    Storage->>Storage: Empty JSON file
    Storage-->>LLM: ✓ All poses cleared
    LLM-->>User: ✓ "All poses cleared"
    end
```

## Descrizione degli Scenari

### **Scenario 1 (BLU): Salvataggio Pose**
L'utente chiede di salvare la posizione attuale del robot. Il sistema:
1. Converte il comando NL → JSON con Ollama
2. Estrae intent "save_pose" con save_mode
3. Chiama il servizio SavePose
4. Salva la trasformazione nel file JSON
5. Ritorna conferma all'utente

### **Scenario 2 (VERDE): Esecuzione Task**
L'utente richiede l'esecuzione di tutti i task salvati. Il sistema:
1. Carica il file JSON con tutte le pose
2. Per ogni pose:
   - Applica trasformazioni TF2 (se necessaria)
   - Pubblica su `/target_cartesian_pose`
   - Calcola IK → angoli giunti
   - Invia azione al controller
   - Aspetta conferma (max 20 sec)
3. Ritorna successo dopo l'ultimo task

### **Scenario 3 (ARANCIO): Controllo Gripper**
L'utente comanda apertura/chiusura gripper. Il sistema:
1. Converte comando NL → JSON
2. Estrae intent "gripper" con comando
3. Chiama GripperCommand service
4. Invia PWM/torque al gripper
5. Ritorna conferma

### **Scenario 4 (ROSSO): Cancellazione Pose**
L'utente svuota la lista di pose salvate. Il sistema:
1. Converte comando NL
2. Estrae intent "clear_poses"
3. Cancella il file JSON
4. Ritorna conferma
