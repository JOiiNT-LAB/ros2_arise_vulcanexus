# 🤖 LLM App - Natural Language Robot Control

An intelligent system that converts **natural language commands** into ROS2 actions for controlling the robotic arm — robot-agnostic, works the same for UR10e or Franka FR3 (see [Multi-Robot Usage Guide](../../../README.md#-multi-robot-usage-guide)).

---

## 🎯 What It Does

`llm_app` is an application that allows you to control the robot using natural language phrases:

```
"Save home position"
      ↓
   [LLM - Mistral]
      ↓
ROS2 Service Call
      ↓
🤖 Robot executes
```

It transforms natural language commands into **6 ROS2 intents**:

| Intent | Description | Example |
|--------|-------------|---------|
| **save_pose** | Save arm position | "Save this position" |
| **save_gripper** | Save gripper action to sequence | "Save gripper open" |
| **gripper** | Move gripper NOW (no save) | "Open hand" |
| **clear_poses** | Delete all saved poses | "Clear everything" |
| **execute_tasks** | Execute saved sequence | "Execute tasks" |
| **system_status** | Report whether arm/gripper/camera are connected | "Is everything connected?" |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│              llm_app (ROS2 Skill Node)                  │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  ┌──────────────────────────────────────────────────┐  │
│  │  chatlive.py (Interactive Chat)                  │  │
│  │  └─> ActionClient → /skill/llm_app               │  │
│  └──────────────────────────────────────────────────┘  │
│                                                          │
│  ┌──────────────────────────────────────────────────┐  │
│  │  skill_impl.py (Core Logic)                      │  │
│  │                                                  │  │
│  │  1. ask_ollama()                                 │  │
│  │     "Save pose" → Ollama/Mistral → JSON         │  │
│  │                                                  │  │
│  │  2. call_service()                               │  │
│  │     JSON → Dispatch ROS2 Services                │  │
│  └──────────────────────────────────────────────────┘  │
│                                                          │
└─────────────────────────────────────────────────────────┘
                          ↓
         ┌────────────────┼────────────────┐
         ↓                ↓                ↓
    /save_pose      /gripper/command  /execute_tasks
   (generic_arm_controller)  (generic_arm_controller)  (generic_arm_controller)
```

---

## 📚 Main Components

### 1️⃣ `skill_impl.py` - Skill Core

**Main function:** Receives natural command → LLM → calls ROS2 service

```python
class LlmAppSkillImpl(Node):
    def ask_ollama(self, text):
        # 1. Create prompt with instructions
        # 2. Send to Ollama/Mistral
        # 3. Extract JSON from response
        # 4. Return dict with intent, save_mode, task_name, etc.
    
    def call_service(self, json_data):
        # 1. Read intent from JSON
        # 2. Call corresponding ROS2 service
        # 3. Return result
```

#### Complete Flow

```
Input: "Save position relative to marker"
         ↓
ask_ollama()
  - Prompt: "Convert to JSON. save_mode=2 if marker mentioned..."
  - Ollama responds with JSON
  - Extract JSON from response
         ↓
call_service(json_data)
  - intent: "save_pose"
  - save_mode: 2
  - reference_frame: "aruco_marker"
         ↓
SavePose.Request() → /save_pose service
         ↓
Output: "✅ Position saved relative to marker"
```

---

### 2️⃣ `chatlive.py` - Interactive Chat

**What it does:** User-friendly interface to send robot commands

```bash
$ ros2 run llm_app chatlive

------------ ROS2 LLM INTERACTIVE CHAT
Type a command (e.g., 'save pose' or 'execute task')
Type 'exit' to quit
------------ 

Prompt >>> Save home position
🤖 Robot Response: ✅ Position saved (mode=0)

Prompt >>> Close hand
🤖 Robot Response: ✅ Gripper closed

Prompt >>> Execute tasks
🤖 Robot Response: ✅ Sequence executed in 5.3s
```

**How it works:**
1. Reads input from terminal
2. Creates ActionClient
3. Sends goal to `/skill/llm_app`
4. Prints live feedback while the action is running (see below)
5. Waits for result
6. Prints response

**Live feedback:** before dispatching the ROS2 service call, `skill_impl.py` publishes a
human-readable description of the resolved intent through the action's `feedback` channel (until
now unused), and `chatlive` prints it as soon as it arrives — so you see *what* is being executed,
not just the final result. This is especially useful for `execute_tasks`, which can take up to 60s
with otherwise no feedback:
```
Prompt >>> Execute tasks
⚙️  Processing command...
   → ▶️  Executing saved task sequence (this can take a while)...
🤖 Robot Response: ✅ Sequence executed in 5.3s
```
If the deterministic classifier can't resolve the phrase and falls back to Ollama, an extra
feedback line appears first (`🤔 Interpreting command via Ollama (mistral)...`).

**Startup health check:** before showing the prompt, `chatlive` now checks Ollama (server reachable + `mistral` model pulled) and the ROS side (`/skill/llm_app` action server, `/save_pose`, `/gripper/command`, `/execute_saved_tasks`), printing `[OK]`/`[FAIL]` for each:
```
🩺 Health check...
  [OK]   Ollama server
  [OK]   Modello 'mistral'
  [OK]   /skill/llm_app (action server)
  [OK]   /save_pose
  [FAIL] /gripper/command - non trovato entro il timeout
  [OK]   /execute_saved_tasks

⚠️  Alcuni controlli sono falliti: i comandi corrispondenti potrebbero non rispondere...
```
It doesn't block the chat — you can still type commands even if something failed — but it tells you *up front* which ones will likely fail, instead of silently timing out after you type them.

**Connected systems check:** right after the health check, `chatlive` automatically sends a
`system_status` request and prints which subsystems are actually connected — arm (via
`/joint_states` freshness), gripper (via `/gripper/command` readiness) and camera (via a publisher
on the image topic):
```
📡 Checking connected systems (arm / gripper / camera)...
System status:
  [OK]   Arm — /joint_states active
  [OK]   Gripper — /gripper/command service ready
  [FAIL] Camera — no publisher on /camera/camera/color/image_raw
```
You can ask for it again at any time during the conversation, e.g. `"is everything connected?"`,
`"system status"`, `"stato sistema"` — see [Intent: `system_status`](#intent-system_status) below.

---

## 💡 How the LLM Works

### Model Used
- **Provider:** Ollama (local)
- **Model:** Mistral 7B
- **URL:** `http://localhost:11434/api/generate`

### Intelligent Prompt

When you type: `"Save position relative to camera"`

The system sends this prompt to Ollama:

```
You are an AI that converts natural language into ROS2 service calls.

RULES FOR SAVE_MODE:
- save_mode = 0: Absolute (relative to robot base)
- save_mode = 1: Relative to camera
- save_mode = 2: Relative to ArUco marker

Output JSON with:
{
  "intent": "save_pose" | "save_gripper" | "gripper" | "clear_poses" | "execute_tasks",
  "save_mode": 0 | 1 | 2,
  "task_name": "<short name>",
  "reference_frame": "<frame_id or empty>"
}

User: "Save position relative to camera"
ONLY JSON.
```

**Ollama Response:**
```json
{
  "intent": "save_pose",
  "save_mode": 1,
  "task_name": "save_camera_relative",
  "reference_frame": "camera_color_optical_frame"
}
```

---

## 🚀 Startup

### 1. Launch the node (Terminal 1)
```bash
# any supported robot works the same way, e.g. robot:=ur10e or robot:=fr3
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e
```

`enable_llm` defaults to `true`, so this automatically starts `llm_app` as well (delayed 3s to let the other control nodes come up first).

### 2. Interactive Chat (Terminal 2)
```bash
ros2 run llm_app chatlive
```

Or skip the second terminal entirely with `open_chat:=true` on the same launch command — it opens `chatlive` automatically in a new `terminator` window (needs X11/DISPLAY, same as RViz/Gazebo):
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e open_chat:=true
```

### 3. Or: Send commands directly (Terminal 3)
```bash
ros2 action send_goal /skill/llm_app llm_app_skill_msgs/action/LlmApp \
  "skill_data: 'save current position'"
```

---

## 📝 Command Examples

### Save Poses

| Command | Mode | Effect |
|---------|------|--------|
| `"Save home position"` | Mode 0 (Absolute) | Save fixed global position |
| `"Save this position relative to camera"` | Mode 1 (Camera) | Save pose relative to fixed camera |
| `"Save grasp relative to marker"` | Mode 2 (Marker) | Save pose relative to ArUco marker |

### Gripper

| Command | Effect | Note |
|---------|--------|------|
| `"Open hand"` | Gripper opens NOW | intent: "gripper" |
| `"Close hand"` | Gripper closes NOW | intent: "gripper" |
| `"Save hand open"` | Save open in sequence | intent: "save_gripper" |
| `"Save hand closed"` | Save close in sequence | intent: "save_gripper" |

### Tasks

| Command | Effect |
|---------|--------|
| `"Execute tasks"` | Execute saved sequence |
| `"Clear everything"` | Delete all poses |

### System Status

| Command | Effect |
|---------|--------|
| `"Is everything connected?"` | Report arm/gripper/camera connection status |

---

## 🔧 Detailed Intents

### Intent: `save_pose`

Save current arm position in 3 modes:

**Mode 0 - Absolute (World Frame)**
```json
{
  "intent": "save_pose",
  "save_mode": 0,
  "task_name": "home",
  "reference_frame": ""
}
```
→ Save fixed coordinates relative to `base_link`

**Mode 1 - Relative to Camera**
```json
{
  "intent": "save_pose",
  "save_mode": 1,
  "task_name": "approach_from_camera",
  "reference_frame": "camera_color_optical_frame"
}
```
→ Save offset relative to camera (perfect for fixed camera)

**Mode 2 - Relative to ArUco Marker**
```json
{
  "intent": "save_pose",
  "save_mode": 2,
  "task_name": "grasp_marker",
  "reference_frame": "aruco_marker"
}
```
→ Save offset relative to marker (dynamic picking!)

---

### Intent: `save_gripper`

Save gripper action to sequence (executed with `execute_tasks`)

```json
{
  "intent": "save_gripper",
  "command": "close" | "open" | "move",
  "position": 0.0 to 1.0,
  "gripper_type": "robotiq" | "rg2" | "softhand" | "franka_hand"
}
```

**Examples:**
- `"Save hand open"` → `{"command": "open", "position": 1.0}`
- `"Save hand at 50%"` → `{"command": "move", "position": 0.5}`
- `"Save hand closed"` → `{"command": "close", "position": 0.0}`

---

### Intent: `gripper`

Move gripper **IMMEDIATELY** (no save to sequence)

```json
{
  "intent": "gripper",
  "command": "open",
  "position": 1.0
}
```

→ `"Open hand"` → Gripper opens now, without saving

---

### Intent: `system_status`

Report whether the arm, gripper and camera are currently connected — no service call to the robot,
just a set of local liveness checks:

```json
{
  "intent": "system_status"
}
```

- **Arm**: OK if `/joint_states` published a message in the last 5s.
- **Gripper**: OK if the `/gripper/command` service is available.
- **Camera**: OK if something is publishing on the configured image topic (`camera_image_topic`,
  default `/camera/camera/color/image_raw`).

```
Prompt >>> Is everything connected?
🤖 Robot Response: System status:
  [OK]   Arm — /joint_states active
  [OK]   Gripper — /gripper/command service ready
  [FAIL] Camera — no publisher on /camera/camera/color/image_raw
```

---

### Intent: `clear_poses` & `execute_tasks`

**clear_poses:**
```bash
"Clear everything" → Delete all saved poses
```

**execute_tasks:**
```bash
"Execute tasks" → Execute all saved poses + gripper actions in order
```

---

## 📊 Realistic Workflow: Picking

### Step 1: Start system
```bash
# Terminal 1
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e enable_realsense:=true

# Terminal 2
ros2 run llm_app chatlive
```

### Step 2: Teach picking

```
Prompt >>> Save home position
🤖 ✅ Position saved (mode=0)

Prompt >>> Move near marker
# (you move the robot manually via /target_cartesian_pose topic)

Prompt >>> Save this position relative to marker
🤖 ✅ Position saved (mode=2, reference_frame=aruco_marker)

Prompt >>> Save hand closed
🤖 ✅ Gripper action saved

Prompt >>> Save home position
🤖 ✅ Position saved (mode=0)
```

### Step 3: Execute automatic picking

```
Prompt >>> Execute tasks
🤖 ✅ Sequence executed:
   1. Home (absolute)
   2. Approach marker (relative)
   3. Gripper closed
   4. Home
```

---

## 🛠️ Configuration

### LLM Model

```python
# skill_impl.py
OLLAMA_MODEL = "mistral"
OLLAMA_URL   = "http://localhost:11434/api/generate"
```

To change model:
```bash
ollama pull llama2  # download
# then modify OLLAMA_MODEL = "llama2"
```

### Required ROS2 Services

`skill_impl.py` expects these services available:

- `/save_pose` (generic_arm_interfaces/SavePose)
- `/gripper/command` (generic_arm_interfaces/GripperCommand)
- `/clear_saved_poses` (std_srvs/Trigger)
- `/execute_saved_tasks` (std_srvs/Trigger)

---

## 🐛 Troubleshooting

`chatlive`'s startup health check (see above) now catches most of the rows below automatically and tells you which one failed — check its `[FAIL]` lines first.

| Error | Cause | Solution |
|-------|-------|----------|
| `Server not available` | llm_app not launched, or still in its 3s startup delay | `ros2 launch arm_gz_bringup bringup.launch.py robot:=<ur10e\|fr3>`, wait a few seconds |
| `Ollama connection refused` | Ollama not running/reachable in the container | check `curl http://localhost:11434/api/version`; `ollama serve` if needed |
| `No JSON in output` | Prompt misinterpreted by the local model | Improve instructions in `ask_ollama()`, or try a larger model |
| `Service /save_pose not found` | `generic_arm_controller` not active | Launch main system (`bringup.launch.py`) |

---

## 📖 Compile and Install

```bash
cd ~/ros2_ws
colcon build --packages-select llm_app
source install/setup.bash
```

---

## 🎓 References

- **Ollama:** https://ollama.ai
- **ROS2 Lifecycle Nodes:** https://docs.ros.org/en/humble/Concepts/Intermediate/About-Lifecycle-Nodes.html
- **ROS2 Action:** https://docs.ros.org/en/humble/Tutorials/Intermediate/Writing-an-Action-Server-Client.html
