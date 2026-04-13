# Esempio: Salvataggio Posa Relativa ad ArUco Marker

## 📍 Scenario Pratico

Immagina che il robot UR10e stia lavorando con una scatola marcata con un **marker ArUco di ID=5**. Vuoi salvare la posizione per il picking relativa a questo marker, non in coordinate assolute del robot.

---

## 🎤 Input Utente

```
Utente: "Salva questa posizione come pick_aruco relativa al marker"
```

oppure semplicemente:

```
Utente: "Save pick position on marker"
```

---

## 🧠 Elaborazione NL → JSON

Il modello **Ollama (mistral)** riceve il comando e genera:

```json
{
  "intent": "save_pose",
  "save_mode": 2,
  "task_name": "pick_aruco",
  "reference_frame": "aruco_marker_5"
}
```

### Interpretazione dei campi:
- **intent**: `"save_pose"` → Salva una posizione
- **save_mode**: `2` → Salva relativa a un marker ArUco (non in world frame)
- **task_name**: `"pick_aruco"` → Nome descrittivo del task
- **reference_frame**: `"aruco_marker_5"` → Marker ArUco con ID=5

---

## 🔄 Sequenza di Acquisizione

### Step 1: Rilevamento Marker ArUco

Il sistema ArUco pubblica continuamente nel TF tree:

```
Transform pubblicato:
├─ frame_id: "base_link" (origine)
├─ child_frame_id: "aruco_marker_5"
├─ position: {x: 0.35, y: -0.12, z: 0.80}  [metri]
└─ rotation: {x: 0.0, y: 0.707, z: 0.0, w: 0.707}  [quaternione]
```

### Step 2: Posizione Target del Robot

L'end-effector del robot (gripper) è attualmente in:

```
Posizione EE (in base_link):
├─ position: {x: 0.40, y: -0.10, z: 0.75}
└─ rotation: {x: 0.0, y: 0.707, z: 0.0, w: 0.707}
```

### Step 3: Calcolo della Posa Relativa

Il sistema esegue una **trasformazione inversa**:

```
Posa_relativa = Inverse(Transform_marker) × Posa_EE

Cioè:
├─ Esprime la posa dell'EE nel frame del marker
├─ Anziché nel frame "base_link"
└─ Perfetto per task ripetibili su marker diversi
```

Risultato:

```
Posa relativa al marker:
├─ position: {x: 0.05, y: 0.02, z: -0.05}  [offset dal marker]
└─ rotation: {x: 0.0, y: 0.707, z: 0.0, w: 0.707}
```

---

## 💾 JSON File Salvato

Il sistema salva in **`/home/leandro/ros2_ws/robot_poses_ws.json`**:

```json
[
  {
    "task_name": "pick_aruco",
    "source_frame": "aruco_marker_5",
    "transform": {
      "translation": {
        "x": 0.05,
        "y": 0.02,
        "z": -0.05
      },
      "rotation": {
        "x": 0.0,
        "y": 0.707,
        "z": 0.0,
        "w": 0.707
      }
    },
    "save_mode": 2,
    "timestamp": "2026-02-17T10:45:32.123456",
    "robot_state": {
      "joint_positions": [0.5, -1.2, 1.8, -3.14, 1.57, 0.0],
      "end_effector_frame": "tool0",
      "description": "Pick position relative to ArUco marker 5"
    }
  }
]
```

### Spiegazione dei campi:

| Campo | Valore | Significato |
|-------|--------|-------------|
| `task_name` | `pick_aruco` | Nome identificativo del task |
| `source_frame` | `aruco_marker_5` | Frame di riferimento (marker ArUco) |
| `transform.translation` | `{0.05, 0.02, -0.05}` | Offset in metri da marker a EE |
| `transform.rotation` | quaternione | Orientamento relativo al marker |
| `save_mode` | `2` | Indica salvataggio relativo ad ArUco |
| `timestamp` | ISO 8601 | Quando è stata salvata |
| `robot_state` | dettagli | Snapshot dello stato del robot |

---

## ⚙️ Esecuzione Successiva (Scenario di Reuso)

Ora immagina che il **marker si sposti** o che il robot debba fare lo stesso task su marker **diversi**.

### Step 1: Sistema Rileva Nuovo Marker

```
Transform pubblicato:
├─ frame_id: "base_link"
├─ child_frame_id: "aruco_marker_5"  ← Stesso marker, nuova posizione!
├─ position: {x: 0.45, y: -0.20, z: 0.85}  [SPOSTATO!]
└─ rotation: {x: 0.0, y: 0.707, z: 0.0, w: 0.707}
```

### Step 2: TaskExecutor Carica e Esegue

```python
# TaskExecutor legge il JSON
tasks = load_json("robot_poses_ws.json")

for task in tasks:
    if task["source_frame"] == "aruco_marker_5":
        # Trasformazione: marker_frame → base_link
        transform = tf_buffer.lookup_transform(
            "base_link",
            "aruco_marker_5",
            timeout=1.0
        )
        
        # Applica la posa relativa
        target_pose = transform × task["transform"]
        
        # Risultato in base_link:
        target_pose = {
            "position": {x: 0.50, y: -0.18, z: 0.80},
            "rotation": {...}
        }
```

### Step 3: IK e Movimento

```
target_pose (base_link) → Pinocchio IK
          ↓
joint_angles [q1, q2, q3, q4, q5, q6]
          ↓
FollowJointTrajectory action
          ↓
Robot si muove nella posizione corretta rispetto al nuovo marker!
```

---

## 🎯 Confronto: Save_Mode 0 vs Save_Mode 2

### Save_Mode 0 (World/Base Frame) ❌ Problema

```
Task: "Salva posizione picking"

Posa salvata in base_link:
├─ position: {x: 0.40, y: -0.10, z: 0.75}
└─ rotation: {...}

Se il marker si sposta → ❌ PROBLEMA!
Puoi rieseguire il task SOLO nella stessa posizione assoluta
→ Non è più sul marker!
```

### Save_Mode 2 (ArUco Marker) ✅ Soluzione

```
Task: "Salva posizione picking"

Posa salvata relativa a aruco_marker_5:
├─ position: {x: 0.05, y: 0.02, z: -0.05}
└─ rotation: {...}

Se il marker si sposta → ✅ PERFETTO!
Durante esecuzione, il sistema:
1. Rileva la nuova posizione del marker
2. Calcola: marker_position + offset_relativo
3. Riesegue il task nella posizione corretta!
→ Task automaticamente adatto al nuovo marker
```

---

## 📋 Ulteriori Esempi di Task con ArUco

### Esempio 2: Diverse Operazioni sullo Stesso Marker

```json
[
  {
    "task_name": "pick_aruco",
    "source_frame": "aruco_marker_5",
    "transform": {
      "translation": {"x": 0.05, "y": 0.02, "z": -0.05},
      "rotation": {"x": 0.0, "y": 0.707, "z": 0.0, "w": 0.707}
    },
    "save_mode": 2
  },
  {
    "task_name": "place_aruco",
    "source_frame": "aruco_marker_5",
    "transform": {
      "translation": {"x": 0.03, "y": -0.01, "z": 0.15},
      "rotation": {"x": 0.0, "y": 0.707, "z": 0.0, "w": 0.707}
    },
    "save_mode": 2
  },
  {
    "task_name": "inspect_aruco",
    "source_frame": "aruco_marker_5",
    "transform": {
      "translation": {"x": -0.02, "y": 0.05, "z": 0.20},
      "rotation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
    },
    "save_mode": 2
  }
]
```

Sequenza di esecuzione:
1. **Pick**: Avvicina gripper al marker ed afferra
2. **Place**: Sposta l'oggetto 15cm sopra il marker
3. **Inspect**: Si posiziona lateralmente per visione

Tutte le posizioni rimangono **relative al marker**, indipendentemente dalla sua posizione assoluta!

---

## 🔍 Dettagli Tecnici

### Come il Sistema Pubblica il Marker nel TF Tree

**ArUco Detection Node** (parte di handeye_ros2):

```python
# Rileva marker ArUco nella camera
detected_markers = aruco_detector.detect(image)

for marker in detected_markers:
    # Pubblica trasformazione
    # camera_frame → aruco_marker_<id>
    tf_broadcaster.sendTransform(
        translation=(marker.x, marker.y, marker.z),
        rotation=marker.quaternion,
        time=now(),
        child="aruco_marker_5",
        parent="camera_frame"
    )
```

**TF2 Chain Completo**:

```
base_link (robot root)
    ↓ (fixed transform)
camera_frame (telecamera)
    ↓ (dynamic, aruco detection)
aruco_marker_5 (marker rilevato)
```

---

## ✅ Vantaggi di ArUco Save_Mode

| Vantaggio | Descrizione |
|-----------|-------------|
| **Adattabilità** | Stesso task su marker diversi automaticamente |
| **Riusabilità** | Task salvato una volta, usato N volte |
| **Robustezza** | Funziona anche se marker si sposta |
| **Scalabilità** | Supporta multipli marker (ID diversi) |
| **Precisione** | Pose precise rispetto al target, non al robot origin |

---

## 🎬 Video Concettuale del Flusso

```
[Human]
  "Save this pick on the marker"
         ↓
[LLM App]
  {intent: save_pose, save_mode: 2, reference_frame: aruco_marker_5}
         ↓
[SavePose Service]
  - Legge marker_pose da TF (marker in base_link)
  - Legge EE_pose attuale
  - Calcola: offset = inverse(marker_transform) × EE_transform
         ↓
[JSON Storage]
  {task_name: pick_aruco, source_frame: aruco_marker_5, 
   transform: offset, ...}
         ↓
[Later: Human]
  "Execute all tasks"
         ↓
[TaskExecutor]
  - Legge JSON (offset relativo a marker)
  - Rileva marker in base_link (potrebbe essere spostato)
  - Calcola: target = marker_transform × offset
  - Pubblica pose target
         ↓
[IK Solver]
  target (base_link) → joint angles
         ↓
[Robot]
  ✓ Si posiziona correttamente rispetto al marker
  ✓ Anche se il marker è in una posa diversa!
```

Questo è il **grande vantaggio** del sistema: le pose sono adattive! 🚀
