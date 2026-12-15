# 🤖 LLM App - Natural Language Robot Control

An intelligent system that converts **natural language commands** into ROS2 actions for controlling the robotic arm — robot-agnostic, works the same for UR10e or Franka FR3 (see [Robots and simulation](../../../docs/robots-and-simulation.md)).

For where this fits in the whole system, see [Architecture](../../../docs/architecture.md#natural-language-layer) in the main repository.

---

## 🎯 What It Does

`llm_app` is an application that allows you to control the robot using natural language phrases:

```
"Save home position"
      ↓
   [LLM - Gemma 4]
      ↓
ROS2 Service Call
      ↓
🤖 Robot executes
```

It transforms natural language commands into **8 ROS2 intents**:

| Intent | Description | Example |
|--------|-------------|---------|
| **save_pose** | Save arm position | "Save this position" |
| **save_gripper** | Save gripper action to sequence | "Save gripper open" |
| **gripper** | Move gripper NOW (no save) | "Open hand" |
| **clear_poses** | Delete all saved poses | "Clear everything" |
| **execute_tasks** | Execute saved sequence | "Execute tasks" |
| **stop** | Stop the running sequence and cancel the trajectory (`/stop_sequence`) | "Stop", "ferma tutto" |
| **system_status** | Report whether arm/gripper/camera are connected | "Is everything connected?" |
| **relock_marker** | Re-lock the ArUco marker pose (object was moved during teaching) | "Re-lock the marker" |
| **teach_mode** | Hand-guiding on/off (robots whose profile has a `teach_mode_controller`: `fr3_real`) | "Enable teach mode", "disattiva la guida manuale" |

**Confirmation for LLM guesses:** phrases the deterministic rules resolve run at once. When the
LLM resolved the phrase instead, `execute_tasks`, `clear_poses` and `teach_mode` are only
announced (`Not done yet. I understood ...: reply "conferma" within 15 s to do it.`); the next message must be
`conferma` (or `confermo`, `confirm`), anything else drops it. A negated phrase the rules do not
resolve is refused instead of being sent to the LLM. The voice node lets a lone `conferma` through.

Non-language front-ends send the intent itself instead of a sentence: `skill_data` holding a JSON
object with a string `"intent"` (e.g. `{"intent": "save_pose", "save_mode": 0}`) skips the rules
and the LLM and goes straight to the dispatcher, which validates it like any other intent. The
hand gesture commander ([`hand_gestures`](../hand_gestures/README.md)) works this way. Plain
text is never read as JSON.

Every failure (a result `value` starting with `Error`, or no JSON from the model) also sets the
result's `std_skills/Result.error_code` to `ROS_EOTHER`, with the text in `error_msg`, so
programmatic callers need not parse the text. The goal's `meta.caller` is logged.

---

## 🏗️ Architecture

`skill_impl.py` (`LlmAppSkillImpl`, a lifecycle node) is a thin orchestrator: it creates the ROS2
clients in `on_configure()` and hands them to dedicated, mostly ROS-free modules instead of
implementing the logic itself:

```
┌──────────────────────────────────────────────────────────────────┐
│                    Input sources (either one)                    │
│  chatlive.py (typed) ──┐                          ┌─ Voice_command_node.py (spoken,
│  ActionClient          │                          │  Whisper STT, optional)
└─────────────────────────┼──────────────────────────┼─────────────┘
                          ↓                          ↓
                 /skill/llm_app  (ActionServer, served by skill_impl.py)
                          ↓
┌─────────────────────────────────────────────────────────────────┐
│              skill_impl.py — LlmAppSkillImpl.run_skill()         │
│                                                                   │
│  0. intent_classifier.parse_structured_intent(text)              │
│     skill_data already a JSON intent → used as is                │
│  1. intent_classifier.parse_intent_rule_based(text)              │
│     deterministic EN/IT keyword rules → JSON, or None            │
│                       ↓ (None = not recognized)                  │
│  2. ollama_client.ask_ollama(text)                                │
│     text → Ollama/Gemma 4 → JSON                                 │
│                       ↓                                          │
│  3. service_dispatch.ServiceDispatcher.dispatch(json_data)       │
│     JSON → the matching generic_arm_controller ROS2 service      │
│     (system_status intent → system_status.SystemStatusChecker    │
│      instead, no service call)                                  │
└─────────────────────────────────────────────────────────────────┘
                          ↓
      ┌──────────┬───────────────┬────────────────┬───────────────┐
      ↓          ↓               ↓                ↓                ↓
/save_pose  /gripper/command  /execute_saved_tasks  /clear_saved_poses  /relock_marker
/save_gripper_action  /set_teach_mode             (all generic_arm_controller)
```

| Module | Responsibility |
|--------|-----------------|
| `skill_impl.py` | Lifecycle node, action server, wires the modules below together |
| `intent_classifier.py` | Rule-based EN/IT classifier (no ROS/network dependency) + `describe_intent()` for action feedback |
| `ollama_client.py` | LLM fallback (`ask_ollama()`) — prompt + Ollama HTTP call |
| `skills.py` | Reads the skills declared by the robot's packages, checks their values, describes them to the LLM |
| `service_dispatch.py` | `ServiceDispatcher.dispatch()` — calls the service of the declared skill |
| `system_status.py` | `SystemStatusChecker` — arm/gripper/camera liveness checks for the `system_status` intent |
| `chatlive.py` | Interactive typed chat (`ActionClient`) + startup health check |
| `Voice_command_node.py` | Optional spoken-command front-end (Whisper STT), same `/skill/llm_app` action client |
| `audio_diagnostic.py` | Standalone helper to find a working microphone device/sample-rate for `Voice_command_node.py` |

---

## 📚 Main Components

### 1️⃣ `skill_impl.py` - Skill Core

**Main function:** thin lifecycle-node orchestrator — creates the ROS2 clients in
`on_configure()`, then on every goal delegates to `intent_classifier`/`ollama_client` (text → JSON)
and `service_dispatch.ServiceDispatcher` (JSON → ROS2 service call). See [Architecture](#-architecture)
above for the module breakdown.

```python
class LlmAppSkillImpl(Node):
    def run_skill(self, skill_data, goal_handle=None):
        json_data = intent_classifier.parse_intent_rule_based(skill_data)
        if not json_data:
            json_data = ollama_client.ask_ollama(skill_data, logger=self.get_logger())
        self._publish_feedback(goal_handle, intent_classifier.describe_intent(json_data))
        return self._dispatcher.dispatch(json_data)
```

Real order: pending confirmation, structured JSON intent, rule-based parser, negation check, then Ollama (see [llm_app/README.md](./llm_app/README.md#invariants)).

#### Complete Flow

```
Input: "Save position relative to marker"
         ↓
intent_classifier.parse_intent_rule_based()
  - keyword rules (EN/IT) match "save" + "marker" → JSON directly, no Ollama round-trip
  (if no rule matches: ollama_client.ask_ollama() — prompt → Ollama/Gemma 4 → JSON)
         ↓
service_dispatch.ServiceDispatcher.dispatch(json_data)
  - intent: "save_pose"
  - save_mode: 1
  - reference_frame: "aruco_marker"
         ↓
SavePose.Request() → /save_pose service
         ↓
Output: "Saved 'voice_saved_pose' (relative: <end_effector_frame> w.r.t. aruco_marker). Total entries: N. [aggancio: ...]"
```

---

### 2️⃣ `chatlive.py` - Interactive Chat

**What it does:** User-friendly interface to send robot commands

```bash
$ ros2 run llm_app chatlive        # here with robot:=ur10e

==================================================
🤖 ROS2 LLM AI ROBOTIC ASSISTANT
==================================================
Welcome! You can send natural language commands to the robot.
...
Type 'exit' or 'quit' to finish.
...                                 (health check + system status, see below)

Prompt >>> Save home position
🤖 Robot Response: Saved 'voice_saved_pose' (absolute: tool0 w.r.t. base_link). Total entries: 1.

Prompt >>> Close hand
🤖 Robot Response: Robotiq set to … (Logical input: 0.00), reached …

Prompt >>> Execute tasks
🤖 Robot Response: Executed 1 tasks: 1 OK, 0 failed.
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
not just the final result. This is especially useful for `execute_tasks`, which can take up to 10 minutes
with otherwise no feedback:
```
Prompt >>> Execute tasks
⚙️  Processing command...
   → ▶️  Executing saved task sequence (this can take a while)...
🤖 Robot Response: Executed 3 tasks: 3 OK, 0 failed.
```
If the deterministic classifier can't resolve the phrase and falls back to Ollama, an extra
feedback line appears first (`🤔 Interpreting command via Ollama (gemma4:12b)...`).

**Model kept loaded:** Ollama unloads an idle model after 5 minutes, and reloading Mistral 7B on a
6 GB GPU takes 30-60 s, longer than the client's 60 s timeout allows for. So the skill preloads
the model when it is configured (log: `LLM gemma4:12b loaded in ... s.`), every request keeps it
loaded with no expiry (`keep_alive: -1`), and the skill unloads it when it exits. If the skill
was killed instead, `ollama stop gemma4:12b` frees the GPU memory.

**Startup health check:** before showing the prompt, `chatlive` now checks Ollama (server reachable + `gemma4:12b` model pulled) and the ROS side (`/skill/llm_app` action server, the services of the declared skills), printing `[OK]`/`[FAIL]` for each:
```
🩺 Health check...
  [OK]   Ollama server
  [OK]   Model 'gemma4:12b'
  [OK]   /skill/llm_app (action server)
  [FAIL] /execute_saved_tasks - not found within the timeout
  [OK]   /gripper/command
  [OK]   /save_pose

⚠️  Some checks failed: the corresponding commands may not respond. Check that
'bringup.launch.py' was launched with enable_llm:=true and that all nodes had time to start up.
```
It doesn't block the chat — you can still type commands even if something failed — but it tells you *up front* which ones will likely fail, instead of silently timing out after you type them.

**Connected systems check:** right after the health check, `chatlive` automatically sends `"status"`
through the normal action pipeline (same as typing it yourself) and prints which subsystems are
actually connected — arm (via `/joint_states` freshness), gripper (via `/gripper/command`
readiness) and camera (via a publisher on the image topic):
```
   → 📡 Checking connected systems (arm / gripper / camera)...
System status:
  [OK]   Arm — /joint_states active
  [OK]   Gripper — /gripper/command service ready
  [FAIL] Camera — no publisher on /camera/camera/color/image_raw
```
You can ask for it again at any time during the conversation, e.g. `"is everything connected?"`,
`"system status"`, `"stato sistema"` — see [Intent: `system_status`](#intent-system_status) below.

---

### 3️⃣ `Voice_command_node.py` / `audio_diagnostic.py` - Voice Control (optional)

Spoken alternative to `chatlive.py`, feeding the same `/skill/llm_app` action server — not started
by `bringup.launch.py`, run manually when wanted:
```bash
# find a working microphone device/sample-rate first
ros2 run llm_app audio_diagnostic

# then, e.g. with the suggested parameters
ros2 run llm_app Voice_command_node --ros-args \
  -p device_index:=0 -p sample_rate:=44100 -p whisper_model:=base -p language:=en
```
**How it works:** records the microphone continuously, uses an RMS-threshold voice activity
detector (`silence_sec`, `min_speech_sec`; the speech threshold is calibrated at startup from `calibrate_sec` seconds of background noise — stay silent — as `noise_factor` × noise, at least `rms_floor`; `calibrate_sec:=0` uses the fixed `rms_threshold`) to isolate one spoken phrase
at a time, resamples it to 16kHz and transcribes it with local [Whisper](https://github.com/openai/whisper)
(`whisper_model`, default `base`). Transcriptions that are too short or match known
noise/hallucination phrases (`"you"`, `"thanks"`, `"hmm"`, ...) are discarded before being sent to
`/skill/llm_app` — from there it goes through the exact same
`intent_classifier`/`ollama_client`/`service_dispatch` pipeline as a typed command.

Requires `pyaudio` and `openai-whisper`: not declared in `package.xml`, but already installed in
the container image (see `Dockerfile` — `portaudio19-dev` + `pip install openai-whisper pyaudio
sounddevice librosa`), with PulseAudio wired to the host microphone by `entrypoint.sh`. Outside that
image, install them manually (`pip install pyaudio openai-whisper`) — if either is missing the node
logs an error and stops initialising instead of crashing (the process keeps running but never listens).

---

## 💡 How the LLM Works

### Model Used
- **Provider:** Ollama (local) — started automatically by the container's `entrypoint.sh`
  (`ollama serve`, log in `/tmp/ollama.log`), which also pulls `gemma4:12b` on first start
- **Model:** Gemma 4 12B, reasoning off (about 9 GB of GPU memory)
- **URL:** `http://localhost:11434/api/generate`

### Intelligent Prompt

This fallback only runs when [`intent_classifier.parse_intent_rule_based()`](llm_app/intent_classifier.py)
doesn't recognize the phrase (see [Architecture](#-architecture)). When you type e.g. an unusual
phrasing of `"Save position relative to the marker"`, `ollama_client.ask_ollama()` sends the full
instructions (rules + examples for every intent, condensed here) to Ollama:

```
You are an AI that converts natural language instructions into ROS2 service calls
for a robot arm and a gripper.

Output JSON with:
{
  "intent": "clear_poses" | "execute_tasks" | ... (the declared skills) | "system_status" | "none"
}

Skills of this robot (from their declarations: "clear_poses", "execute_tasks", "gripper", ...):
   * "save_pose": Save, record or remember where the ARM is now ...
     JSON: {"intent": "save_pose", "save_mode": <0 | 1>, "reference_frame": <string>, "task_name": <string>}

User: "Save position relative to the marker"
ONLY JSON.
```
See [`ollama_client.py`](llm_app/ollama_client.py) for the exact prompt (per-intent rules)
and the skills' `package.xml` for theirs.

**Ollama Response:**
```json
{
  "intent": "save_pose",
  "save_mode": 1,
  "task_name": "save_marker_relative",
  "reference_frame": "aruco_marker"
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
| `"Save grasp relative to marker"` | Mode 1 (Marker) | Save pose relative to ArUco marker |
| `"Save relative to camera"` | — | Refused with an explanation: there is no camera-relative mode (the camera moves with the arm) |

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

### Marker

| Command | Effect |
|---------|--------|
| `"Re-lock the marker"` | Re-acquire the ArUco marker pose (object was moved during teaching) |

---

## 🔧 Detailed Intents

### Intent: `save_pose`

Save current arm position relative to the robot base (mode 0) or to the ArUco marker (mode 1):

**Mode 0 - Absolute (World Frame)**
```json
{
  "intent": "save_pose",
  "save_mode": 0,
  "task_name": "home",
  "reference_frame": ""
}
```
→ Save fixed coordinates relative to the robot's `base_frame` from its profile (`base_link` on ur10e, `fr3_link0` on fr3, `panda_link0` on fr3_real)

**Mode 1 - Relative to ArUco Marker**
```json
{
  "intent": "save_pose",
  "save_mode": 1,
  "task_name": "grasp_marker",
  "reference_frame": "aruco_marker"
}
```
→ Save offset relative to marker (dynamic picking!)

**No camera-relative mode.** The camera is mounted on the arm, so the gripper is always at the
same offset from it and such a pose would carry no information. Phrases that mention the
camera (`"save relative to the camera"`) are answered with an explanation and call no service,
instead of silently saving relative to the base.

---

### Intent: `save_gripper`

Save gripper action to sequence (executed with `execute_tasks`)

```json
{
  "intent": "save_gripper",
  "command": "close" | "open" | "move",
  "position": 0.0 to 1.0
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

### Intent: `relock_marker`

Re-acquires the ArUco marker pose lock, without saving anything — for when the tracked object is
moved mid-teaching (the initial lock happens automatically, this just redoes it):

```json
{
  "intent": "relock_marker"
}
```

Calls `/relock_marker` (served by `generic_arm_controller`'s `task_saving_node_complete`). Requires
a recent enough version of that node — if the service isn't available, the response says so instead
of timing out silently:
```bash
"Re-lock the marker" → /relock_marker Trigger service
```

⚠️ Not to be confused with `"save position relative to the marker"` — that's `save_pose` with
`save_mode: 1`, a different intent.

---

### Intent: `teach_mode`

Switches hand-guiding on or off, so poses can be taught by moving the arm by hand:

```json
{
  "intent": "teach_mode",
  "enable": true
}
```

Calls `/set_teach_mode` (`std_srvs/SetBool`, served by `task_executor_node_complete`), which
deactivates or reactivates the profile's `teach_mode_controller`. Only `fr3_real` has one: on the
other robots the service refuses, and it also refuses while a sequence is running
(`/execute_saved_tasks` is in turn refused while teach mode is on). A
missing service is reported instead of blocking. The rules need an explicit direction ("enable /
attiva / on" or "disable / disattiva / off" next to "teach mode", "hand guiding", "guida manuale",
"modalità insegnamento"); "teach mode" alone goes to the LLM.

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
🤖 Saved 'voice_saved_pose' (absolute: tool0 w.r.t. base_link). Total entries: 1.

# Move the arm near the marker OUTSIDE the chat (there is no "move" intent):
# e.g. publish on /target_cartesian_pose, stamped with the robot's base frame

Prompt >>> Save this position relative to marker
🤖 Saved 'voice_saved_pose' (relative: tool0 w.r.t. aruco_marker). Total entries: 2. [aggancio: ...]

Prompt >>> Save hand closed
🤖 Saved gripper action: close (auto). Total entries: 3.

Prompt >>> Save home position
🤖 Saved 'voice_saved_pose' (absolute: tool0 w.r.t. base_link). Total entries: 4.
```

### Step 3: Execute automatic picking

```
Prompt >>> Execute tasks
🤖 Executed 4 tasks: 4 OK, 0 failed.
```

---

## 🛠️ Configuration

### LLM Model

Set by environment variables, read when `ollama_client.py` is imported:

| Variable | Default | Meaning |
|----------|---------|---------|
| `LLM_APP_MODEL` | `gemma4:12b` | Ollama model used for the fallback classification |
| `OLLAMA_HOST` | `localhost:11434` | Ollama server (`host`, `host:port` or `http://host:port`) |

To change model:
```bash
ollama pull mistral  # download
LLM_APP_MODEL=mistral ros2 launch ...
```
On a GPU with less than about 12 GB use `mistral` (7B, about 7 GB). On 104 EN/IT phrases given
straight to the LLM (2026-12-15) `gemma4:12b` got 103 right at 0.20 s each, `mistral` 96 at 0.13 s;
Mistral mostly failed on requests the robot cannot do ("move the arm up" opened the gripper).

If Ollama also runs on the host, it holds port 11434 and the container uses it: pull the model there.
`chatlive.py` imports the model and the server URL from `llm_app/ollama_client.py`, so there is no separate copy to change.

### Required ROS2 Services

`service_dispatch.py` (via `skill_impl.py`'s `on_configure()`) uses these services of
`generic_arm_controller`; none is required at startup, a missing one is reported when it is used:

- `/save_pose` (generic_arm_interfaces/SavePose) — declared as a skill
- `/save_gripper_action` (generic_arm_interfaces/GripperCommand) — declared as a skill
- `/gripper/command` (generic_arm_interfaces/GripperCommand) — declared as a skill
- `/clear_saved_poses` (std_srvs/Trigger) — declared as a skill
- `/execute_saved_tasks` (std_srvs/Trigger) — declared as a skill
- `/relock_marker` (std_srvs/Trigger) — declared as a skill
- `/set_teach_mode` (std_srvs/SetBool) — declared as a skill
- `/stop_sequence` (std_srvs/Trigger) — declared as a skill; also called when a goal is canceled

---

## 🐛 Troubleshooting

`chatlive`'s startup health check (see above) now catches most of the rows below automatically and tells you which one failed — check its `[FAIL]` lines first.

| Error | Cause | Solution |
|-------|-------|----------|
| `LLM skill server is not available` | llm_app not launched, or still in its 3s startup delay | `ros2 launch arm_gz_bringup bringup.launch.py robot:=<ur10e\|fr3>`, wait a few seconds |
| `Ollama connection refused` | Ollama not running/reachable in the container | check `curl http://localhost:11434/api/version`; `ollama serve` if needed |
| `No valid JSON obtained from the model` | Prompt misinterpreted by the local model | Improve instructions in `ollama_client.ask_ollama()`, or try a larger model |
| `Error: /<service> not available.` | `generic_arm_controller` not active, or too old to offer it | Launch main system (`bringup.launch.py`) |
| `Voice_command_node` exits right after startup with an error | `pyaudio` or `openai-whisper` not installed, no supported microphone sample rate, or the microphone cannot be opened | `pip install pyaudio openai-whisper`; run `ros2 run llm_app audio_diagnostic` to find a working `device_index`/`sample_rate` |

---

## 📖 Compile and Install

```bash
cd ~/ros2_ws
colcon build --packages-select llm_app
source install/setup.bash
```

---

## Adding a robot skill

What the robot can do is not written in `llm_app`: it is declared by the robot's packages, in the
[ROS4HRI skill format](https://ros4hri.github.io/skills/index.html), and read at startup.

1. In the `package.xml` of the package that defines the service, add a `<skill>`
   (example: [`generic_arm_interfaces`](../generic_arm_interfaces/package.xml)).
2. In the `package.xml` of the package that serves it, add
   `<implements type="skill" package="<interface package>" id="<skill id>" />`.
3. Build both, restart `llm_app` and check its log line `Robot skills: ...`; a definition that
   cannot be used is ignored, with the reason.

Beyond the standard fields, `llm_app` reads: per parameter `required`, `required_if`, `only_if`
(refused unless the other parameter has that value), `values`, `range`, `pattern` (regular expression
for the whole string), `fallback` (used when the value is missing or invalid), `field` (name of the
request field, if it differs from the parameter's); per skill `confirm` (if absent, a command understood by the LLM waits for "conferma"),
`timeout_s` (10 s) and `examples`. Give examples for both directions of an action (grab and
release): with one only, Mistral tends to answer it for the other too. A request to refuse goes in
the examples, not in the description, where it makes Mistral refuse valid requests as well.

Limits: services only (no actions yet), answering with `success` and `message`. Still written in
`llm_app`: `system_status`, the keyword rules that answer before the LLM (a phrase whose fields do
not fit the declared skill goes to the LLM), and which spoken commands always need "conferma".
Canceling a goal calls the skill named `stop`: without it the robot is not stopped.

---

## 📐 Contract

### Interface
- Action server `/skill/llm_app` (`llm_app_skill_msgs/action/LlmApp`), served by the lifecycle
  node `LlmAppSkillImpl` [llm_app/skill_impl.py:LlmAppSkillImpl].
- Console scripts `start_skill`, `chatlive`, `Voice_command_node`, `audio_diagnostic` [setup.py:entry_points].
- Parameters `joint_states_topic`, `camera_image_topic` [defaults in llm_app/skill_impl.py: `/joint_states` and the camera topic; config/00-defaults.yml sets none, keys commented out].
- Subdirectories: [`./llm_app/README.md`](llm_app/README.md) (Python sources),
  [`./launch/README.md`](launch/README.md) (launch description).
- Marker numbering: a phrase naming a marker number (e.g. "relative to marker 2") makes
  `save_pose` use `reference_frame: "aruco_marker_<N>"` instead of `"aruco_marker"`
  [llm_app/intent_classifier.py:_MARKER_NUMBER].

### Invariants
- Failures are strings starting with `Error` (or `No valid JSON obtained from the model`) and set
  `error_code = ROS_EOTHER` [llm_app/skill_impl.py:_is_failure].
- LLM-resolved `execute_tasks`, `clear_poses`, `teach_mode` need a `conferma` within 15 s
  [llm_app/intent_classifier.py:CONFIRM_WINDOW_S; `confirm` of the declared skills].
- Spoken `execute_tasks` and `clear_poses` need a `conferma` even when the rules resolve them
  [llm_app/intent_classifier.py:VOICE_CONFIRM_INTENTS].
- module/llm_app_module.yaml is the skill module descriptor.
- Full list: [`llm_app/README.md`](llm_app/README.md#invariants).

### Side Effects
- Calls the `generic_arm_controller` services (moving the arm/gripper, editing the saved sequence)
  and talks to Ollama on `localhost:11434` (preload on configure, unload on exit)
  [llm_app/service_dispatch.py:dispatch, llm_app/ollama_client.py].

### Verification
- Run (not run here): `colcon test --packages-select llm_app`

---

## 🎓 References

- **Ollama:** https://ollama.ai
- **ROS2 Lifecycle Nodes:** https://docs.ros.org/en/humble/Concepts/Intermediate/About-Lifecycle-Nodes.html
- **ROS2 Action:** https://docs.ros.org/en/humble/Tutorials/Intermediate/Writing-an-Action-Server-Client.html
- **Whisper (voice STT):** https://github.com/openai/whisper
