# A Reusable LLM App: the Contract Between the App and a Robot

* **Author:** Leandro Pitturelli
* **Date:** 2026-12-15

## Overview

**Status (2026-12-17):** implemented. Every robot command is a declared skill, and `llm_app` has [its own repository](https://github.com/JOiiNT-LAB/arise_llm_app) with the contract and an example robot. The text below is the analysis of 2026-12-15, kept for its reasons: file paths, line numbers and "today" refer to the code before the change. Still open: findings 1 (stop) and 2 (misread phrases), DDS Enabler, user evaluation, a real partner.

**Concept.** An operator builds and runs pick-and-place routines in natural language, by chat or voice, instead of typing terminal commands. A routine is an ordered list of arm poses and gripper actions. The local LLM interprets requests and does not plan. If a step fails, the routine stops and the failure is reported.

**Priority (set by the author).** The central problem is the contract: what someone must provide so that `llm_app` can command their robot without changes to the app. Other ARISE partners should be able to reuse it, although none does today. The work is done in-house.

**Answer in short.** The app is already mostly independent of the robot arm, but not of this repository's control stack. The modules are already separate and talk through two interface packages: `arise_llm_app_msgs` (clients to app) and `generic_arm_interfaces` (app to robot). The second is only part of a contract: service names, the meaning of each command and its risk are still written in the app's code and prompt. Making the app reusable means completing that side, with this repository as its first user. The chosen direction separates two roles that `llm_app` mixes today: it stays the interpreter, and each robot capability becomes a small skill with its own description. ROS4HRI, the standard ARISE uses, already defines the description format and several of the skills needed here.

The misread phrases and stop problems in findings 1 and 2 are real, but the author does not consider them the priority now.

**How this was produced.** Seven reviewers read the code. All seven worked from the original framing, in which partner reuse was a main goal; their findings were first reweighed for an in-house priority, then the author set the contract as the central topic. "The contract" section was written after the review and no reviewer has checked it. The code was read, not run. Statements marked *inference* follow from reading and have not been reproduced.

**Path conventions.** Paths are relative to `ros2_ws/src/`, except `docs/`, which is at the repository root. `LLM/` means `arise_llm_app/arise_llm_app/`. `GAC/` means `generic_arm_controller/generic_arm_controller/`.

## Analysis

### What works today

| Function | State | Evidence |
|---|---|---|
| Save the current arm pose, relative to the base or to marker N | Exists | `LLM/service_dispatch.py:88-111` |
| Move the gripper now, or record a gripper step | Exists, as two commands | `LLM/service_dispatch.py:114-128`, `:151-164` |
| Run the sequence; stop at the first failure; report step and reason | Exists | `GAC/sequence.py:62-68` |
| Confirm risky commands | Partial: LLM-resolved run, clear and teach mode; voice run and clear | `LLM/intent_classifier.py:151-155`, `LLM/skill_impl.py:144-149` |
| Stop | Partial; see finding 1 | `GAC/task_executor_node_complete.py:178-186` |
| Name, list, undo, edit, or keep several routines | Missing: one fixed file | `GAC/pose_store.py:16` |
| Move the arm by chat | Missing: no such intent | `docs/architecture.md:114-116` |
| Ask for a missing value | Missing | `LLM/service_dispatch.py:59-67` |

**What chat can and cannot replace.** The chat saves the pose the arm is already in. Something else must bring it there:

- On the real FR3, the operator can guide the arm by hand. Teach mode can be switched from chat; `fr3_real` is the only profile that supports it (`generic_arm_controller/config/robots/fr3_real.yaml:50-55`).
- In simulation, `goto_cube` does it from a terminal. It reads the cube pose from Gazebo and stands in for hand-guiding (`docs/demo-pick-sim.md:47`).

So much of the terminal typing in the demos comes from moving the simulated arm, which better language understanding does not remove. The cabinet demo also recommends services over the LLM: "same result every time" (`docs/demo-pick-sim.md:183`).

### The contract

#### What is wrong with the present skill

`llm_app` is described as one skill whose input is a free string (`arise_llm_app_msgs/package.xml:43-63`). It looks able to do anything, while in fact it accepts nine commands that are listed only in the code and the prompt. The interpreter is described as the skill; the real capabilities behind it are not described at all.

```
today:   clients -> llm_app (one "skill", commands hidden inside) -> services
chosen:  clients -> llm_app (interpreter) -> gripper | save pose | run routine | re-lock marker | teach mode | stop
```

`llm_app` keeps its action as the single entry point for chat, voice and gestures.

#### What the standards say (checked 2026-12-15)

The workspace cites PAL's PAPS-013. No public copy was found, but ROS4HRI publishes the skill documentation and a JSON schema, and the ARISE documentation refers to ROS4HRI for skills.

- **A skill is a robot capability:** a regular ROS node exposing an action, service or topic, with a definition in a package manifest [1]. Existing services can therefore be described without first becoming actions.
- **Required fields:** `id`, `description`, `interface`, `datatype`. Parameters have a name, type and description [2].
- **Risk, confirmation, value ranges, timeout and stop are not in the schema.** It does not forbid extra fields, so they can be added and the manifest still passes the schema. Other tools may ignore them.
- **Using a standard skill fully** means adopting its interface, including the common `meta` and `result` fields. The present services do not have them.

Several standard skills already cover this app's needs [3]:

| Need | Standard skill | Fit |
|---|---|---|
| Open or close the gripper | `hand_grasp` (action) | Open and close only. No field for a position such as 50% |
| Run a saved routine | `replay_motion` (action) | Takes a motion name. Today there is one unnamed sequence |
| List saved routines | `list_motions` (service) | Not available here today |
| Pick or place an object | `grasp`, `place` (actions) | Higher level; possible later |
| Save a pose or gripper step, clear, re-lock the marker, teach mode, stop | None among the 20 listed | Needs its own definition |

Where a standard skill fits, using it is better for reuse than inventing a new one.

#### The ARISE checklist for reusable modules

ARISE publishes a checklist and calls inputs and outputs "the skill contract" [4]. Compared with this repository:

| ARISE asks for | Here |
|---|---|
| Skill contract, supported robots, known limits | Partial |
| Container with pinned versions, demo without the robot | Present |
| Licence, changelog, tagged release | Licence files in the two LLM packages; none at the root. No changelog or tag found |
| DDS Enabler configuration for FIWARE | None found in the docs or container files |
| User evaluation and safety checks | None found |

#### VulcanAI: an existing alternative to compare first

ARISE points to VulcanAI, an eProsima beta library for controlling ROS 2 robots in natural language [5][6]. Its source was read, not run.

- **In common:** capabilities are registered as tools with a description and typed inputs, unknown tools and wrong types are refused, and Ollama models are supported.
- **Different:** a tool is a Python class, not a declaration. No confirmation step, risk level or value range was found in its core. It produces plans with several steps, retries and failure branches, which the author does not want. Voice, gestures, and Italian rules are not part of it.

It does not replace this app as it stands, but it could replace the part that turns text into validated calls. A short comparison should come before writing that part.

#### Today's contract: two interfaces, one incomplete

```
chat, voice, gestures --[arise_llm_app_msgs]--> llm_app --[generic_arm_interfaces + std_srvs]--> generic_arm_controller
```

- **Clients to app: in place.** `arise_llm_app_msgs/action/LlmApp.action` carries text or a JSON intent, and three clients already use it. The names and fields of the JSON intents are not formally defined there.
- **App to robot: partial.** `generic_arm_interfaces` defines two message types, `SavePose` and `GripperCommand`. Run, clear, re-lock, stop and teach mode use the generic `Trigger` and `SetBool` types, so only their names, written in the code, say what they do.

What the robot side must match today:

| What a robot must offer today | Evidence |
|---|---|
| Four services with exact names and types, or startup fails after 60 s: `/save_pose`, `/clear_saved_poses`, `/execute_saved_tasks`, `/gripper/command` | `LLM/skill_impl.py:249-265` |
| Optional services, also with fixed names: `/save_gripper_action`, `/relock_marker`, `/set_teach_mode`, `/stop_sequence` | `LLM/skill_impl.py:224-247` |
| ArUco frames named `aruco_marker` or `aruco_marker_<N>` | `LLM/service_dispatch.py` (`_MARKER_FRAME_RE`) |
| The command and gripper names written in the prompt | `LLM/ollama_client.py:43-107` |

A partner with the same abilities under other names must change the app or imitate this stack.

#### What each side would provide

| The robot's side declares | The app guarantees |
|---|---|
| **Name and description** of each capability, with example phrases | It offers only declared capabilities |
| **How to call it:** ROS 2 service or action, name and type | It calls the interface without code specific to it |
| **Parameters:** type, unit, range or allowed values, and whether required | It never sends a value that is missing or out of range |
| **Risk:** whether confirmation is needed. If not stated, it is | Confirmation follows the declaration, not a command name |
| **How success and the message are read**, and the maximum duration | It reports failure and never assumes success |
| **How to stop it** | A stop request does not depend on the LLM |

A declaration with missing or invalid fields is refused at startup with the reason. A declared capability whose service is not running is reported as unavailable; it does not block the others.

#### Possible form

The ROS4HRI manifest for each skill, plus a few extra fields. For the gripper as it is today:

```json
{
  "id": "gripper",
  "description": "Open, close or move the gripper now.",
  "interface": "service",
  "default_interface_path": "/gripper/command",
  "datatype": "generic_arm_interfaces/srv/GripperCommand",
  "functional_domains": ["manipulation"],
  "parameters": {"in": [
    {"name": "command", "type": "string", "required": true, "values": ["open", "close", "move"]},
    {"name": "position", "type": "float", "range": [0.0, 1.0], "description": "Only with move"}
  ]},
  "confirm": false,
  "timeout_s": 10,
  "examples": ["open the gripper", "chiudi la pinza"]
}
```

`values`, `range`, `confirm`, `timeout_s` and `examples` are extensions and are not in the schema. `required` is not in the schema either, but ROS4HRI's own published skill list uses it.

#### What declaring cannot do

- **Create a missing ability.** It describes a working service or action. A robot controlled only through topics or a vendor protocol needs an adapter.
- **Carry over the keyword rules.** The Italian and English rules know only today's commands. New capabilities would depend on the LLM or on declared example phrases, so accuracy must be measured for each declaration.
- **Make a wrong declaration safe.** The app can check that a risk is stated, not that it is true.

#### Who owns the routine?

For now, the robot's stack, as accepted with the plan below. The alternative is kept for later.

| | The robot's stack owns it (as today) | The app owns it |
|---|---|---|
| A partner must provide | Save, replay and clear, plus gripper control | Move to a pose, gripper control, and reading the current pose |
| Work in this repository | Smallest: existing services are declared as they are | Larger: storage, replay, marker-relative poses and stop move into the app or a new node |
| Main drawback | A partner without a recorder must build one or adopt `generic_arm_controller` | Duplicates tested replay logic in `GAC/sequence.py` |
| Fit with "only declare, do not touch the app" | Only for stacks that already record routines | For more robots |

#### How to prove it is reusable

1. Describe the gripper skill and get the same behaviour as today, including JSON intents from `arise_hand_gestures`.
2. Replace it with a simulated gripper that has a different service name, type and parameters, changing only the description.

If step 2 needs an edit inside `llm_app`, the contract is incomplete. This does not replace a real partner, but it exposes hidden assumptions early.

### Findings from the review

These are ordered by the reviewers' severity. The author's priority is the contract, so findings 4, 6 and 7 matter most to it.

#### 1. Blocker: stop is not dependable

- **Voice cannot stop a routine that voice started.** The listening loop waits for each result before it listens again (`LLM/Voice_command_node.py:252-255`, `:375-381`).
- **A one-word "stop" or "ferma" is discarded** as too short; only confirmations may be one word (`LLM/Voice_command_node.py:342-351`).
- **Gestures cannot stop.** They are ignored while a gesture command runs (`arise_hand_gestures/arise_hand_gestures/commander_node.py:164-166`), and `stop` is not an accepted intent in gesture mappings (`arise_hand_gestures/arise_hand_gestures/command_mapping.py:30-31`).
- **A stop can be lost and still reported as done** (*inference*). The inverse-kinematics node ignores a cancel when it holds no accepted trajectory (`GAC/ik_trajectory_node.py:393-397`). It runs on a single thread, so a cancel that arrives while it computes is handled after the goal is sent but possibly before it is accepted, and is dropped. The executor has already returned (`GAC/task_executor_node_complete.py:315-316`) and the message is "Sequence stopped by request" (`GAC/sequence.py:59-61`). The arm would then complete that one move.
- **A move that times out is not cancelled** (`GAC/task_executor_node_complete.py:318-324`). The failure is reported while the arm may still be moving (*inference*).
- **A gripper step in progress is not interrupted** (`GAC/task_executor_node_complete.py:239`).

Typed chat can send a stop during a run, because it does not wait for the result (`LLM/chatlive.py:69-71`), but its help text does not mention the command (`:178-182`).

A software stop is not a certified safety function. The hardware emergency stop stays mandatory.

#### 2. Blocker: some phrases do something other than what was said

The keyword rules run before the LLM and return at the first match. They do not notice words they failed to use.

| Phrase | What happens | Evidence |
|---|---|---|
| "chiudi la pinza al 50%" | Closes fully | `LLM/intent_classifier.py:293-297` |
| "save open" (suggested by the chat's own help) | Saves an **arm pose**, not a gripper step | `LLM/chatlive.py:180`, `LLM/intent_classifier.py:278-291` |
| "cancella l'ultima posa" | Clears the **whole** sequence; no confirmation when typed. A backup is made | `LLM/intent_classifier.py:260-261`, `LLM/skill_impl.py:144-150` |
| "save position relative to marker thirty-one" | Uses the default marker, because only digits are read | `LLM/intent_classifier.py:47`, `:279-282` |
| "move above the marker, then close the gripper" | Closes the gripper; the first part is dropped | `LLM/intent_classifier.py:293-297` |

Two of these can leave a wrong step in a routine without any error. This must be settled before richer sentences are accepted. A rule worth considering: if any number, qualifier or second action is left unused, do nothing and say so.

Also relevant:

- A gripper command resolved by the LLM needs no confirmation (`LLM/intent_classifier.py:151`). The demo guide records a misheard phrase opening the gripper (`docs/demo-pick-sim.md:102-103`). With a part in the hand, that could drop it (*inference*).
- The model's accuracy is not measured. A code comment records it misreading "save position" (`LLM/intent_classifier.py:26-28`).

#### 3. Major: a routine cannot be named, reviewed or corrected

- There is one sequence file (`GAC/pose_store.py:16`), and the run service takes no routine name (`GAC/task_executor_node_complete.py:101`).
- There is no "delete last". Correcting one step means clearing and starting again (`docs/demo-pick-sim.md:262-264`).
- Every pose saved through the rules is named `voice_saved_pose`, even for "save home position" (`LLM/intent_classifier.py:290-291`). A failure report such as "step 7/15 ('voice_saved_pose')" does not identify the step.
- The cabinet demo repeats one block five times with only the object, marker, slot and name changed (`docs/demo-pick-sim.md:310-318`). Saying each step aloud would not reduce the number of steps.

#### 4. Major: adding one command touches many places

Adding a command backed by a new service means editing:

| Place | What changes |
|---|---|
| `LLM/intent_classifier.py` | Word list, matching order, description, and confirmation list if risky |
| `LLM/ollama_client.py:43-107` | Intent list, rule text, examples |
| `LLM/service_dispatch.py:36-50`, `:82-217` | Constructor argument and one branch |
| `LLM/skill_impl.py:206-247`, `:279-291` | Service client and wiring |
| The server in `GAC/` | The actual behaviour; this is a separate submodule |
| `arise_hand_gestures/arise_hand_gestures/command_mapping.py:30-32` | Intent and confirmation lists, if gestures may use it |
| Chat help, skill manifest text, READMEs, tests | Descriptions and expected results |

That is four `llm_app` modules, plus the controller and usually the gesture package. The copies have already drifted: `stop` is missing from the gesture list, from the count in `docs/architecture.md:114`, and from the chat help.

#### 5. Major: "success" does not mean "object picked"

- On the real FR3 the gripper closes with Franka's `Move` action, not `Grasp`, so nothing checks that an object is held (`GAC/gripper_manager.py:477-490`). The code comment gives a reason: `Grasp` crashed when nothing was between the fingers.
- The Robotiq branch succeeds only within 0.01 rad of the target (`GAC/gripper_manager.py:365-366`). Closing on a real object may be reported as a failure (*inference*; test before using the UR10e).
- The RG2 branch reports success immediately after publishing (`GAC/gripper_manager.py:282-291`). No current robot profile selects it, so this matters less here.

The rule "a failed step stops the routine" is implemented, but it can only act on failures the gripper reports.

#### 6. Major: asking for a missing value is a new feature

The only conversation state is one pending confirmation per client. It expires after 15 s, and the next message consumes it (`LLM/intent_classifier.py:156`, `:179-189`). Missing values currently become defaults (a missing gripper command means "open", `LLM/service_dispatch.py:59`) or errors.

A question also needs its own result code. Today "not done yet, reply conferma" ends as a success with error code 0 (`LLM/skill_impl.py:146-149`, `:182-194`), so a program cannot tell it from a completed command.

#### 7. Major: changes must not break the gesture client

`arise_hand_gestures` sends JSON intents to the same skill and continues its chain only on error code 0 (`arise_hand_gestures/arise_hand_gestures/commander_node.py:224`). JSON intents deliberately skip the skill's confirmation, and a test fixes that behaviour (`llm_app/test/test_skill_impl.py:113`). Moving all confirmation into the skill would break gesture runs: the skill would answer "reply conferma" with code 0, and the commander would report the run as done. Any central check needs a way for a client to state that it has already confirmed.

#### 8. Minor: hard to diagnose after the fact

Feedback is one line before execution. No identifier links the phrase, the interpretation, the routine and the failed step. Showing "step N of M" and whether a command came from a rule, the LLM or JSON would cover most cases.

### Does the contract also pay off here?

Probably yes, if more commands are added: today each one touches four `llm_app` modules (finding 4), while a declared one could supply the prompt entry, validation, confirmation and call from one place. The Italian and English rules and the server behaviour would still be written by hand. For one or two commands alone, it would cost more than it saves.

The reviewers disagreed. The structural reviewer considered an internal declaration worthwhile without partners; the scope reviewer advised waiting for a partner; the others placed it after routine editing. Their main objection stands: with no real second user, the contract may fit only this stack. The simulated second robot is the proposed check.

### Inventive contradictions and suggested patterns

Pattern names come from the EGM catalog. Each is a suggestion, not a decision.

| Contradiction | Suggested pattern | Secondary trade-off |
|---|---|---|
| Voice convenience versus physical safety: the channel that starts a run goes deaf during it | **Extraction / Taking Out:** a separate listening path for a few stop words that calls `/stop_sequence` directly, without the LLM | A second path to maintain; false stops from noise |
| Free phrasing versus a reliable small model | **Preliminary Action:** build the prompt and parameter checks from one command table at startup, and test them against a fixed phrase list | Start-up work; accuracy must be measured again when commands or the model change |
| Several actions in one sentence versus predictable execution | **Segmentation:** turn the sentence into a visible draft, then confirm and run the draft separately | One more step for the operator; possibly more model time |
| One confirmation policy versus existing clients that confirm themselves | **Intermediary:** one check in the skill that also accepts an explicit "already confirmed" from trusted clients | An interface change; direct service calls still bypass it |
| Short commands versus complete parameters | **Blessing in Disguise:** turn the validator's "missing value" error into the question to the operator | Conversation state, expiry, and a new result code |

### Other trade-offs

- **Speed and memory.** A voice command resolved by the LLM takes about 5-7 s. The more accurate Whisper `small` does not fit beside Mistral and Gazebo on a 6 GB GPU (`docs/demo-pick-sim.md:102-107`).
- **Local model.** There is no usage fee, but each model or prompt change needs a regression test on real phrases in both languages.
- **Physical limits.** Joint speed and step limits exist in all three robot profiles. Reviewers found no workspace or collision check in the motion path. Adding motion by chat would increase reliance on the operator.
- **Submodules.** Routine storage and replay are in `generic_arm_controller`, so most routine work spans two repositories.

### Ideal Final Result

Someone with a working robot writes one declaration, starts the app, and commands the robot without opening the app's code.

The operator guides the arm by hand and says "save this as pick, relative to marker 31". The app repeats what it understood. "Show the routine", "undo the last step" and "run cabinet A" work as expected. Common phrases never need the LLM. Unclear phrases change nothing. "Stop" works from every channel whatever is running. With the LLM off, common phrases and saved routines still work.

## Goals vs. Non-Goals

These are proposed for the author to confirm, except where marked as decided.

### In-Scope Goals

- A written, versioned contract between the app and a robot.
- A robot is connected by declaring its capabilities, with no change to the app (decided).
- This repository uses the same contract as everyone else, with no private path.
- Confirmation follows the declared risk; undeclared risk means confirmation.
- Stop works from chat, voice and gestures during any run, and "stopped" is reported only once motion has ended or been cancelled.
- No phrase is partly executed or given a silent default.
- The operator can name, list, review, undo and rerun routines without a terminal.
- A failure report identifies the routine and step.
- Adding a command requires fewer edits, and mismatched lists are caught by a test.
- Existing gesture mappings and saved sequence files keep working.
- The LLM stays local (decided).
- A failed step stops the routine and is reported (decided).

### Out-of-Scope Non-Goals

- Autonomous planning or failure recovery (decided).
- Discovering capabilities automatically from whatever services are running: names and types do not say what is safe.
- LLM-generated coordinates.
- Conditions, loops, or transferring taught routines between robots. Replay already refuses poses saved for a different end-effector frame (`GAC/sequence.py:97-100`).
- Replacing the hardware emergency stop or certifying safety.

## Alternatives Weighed

All options except the last were raised by review and are undecided. They can be combined.

| Option | For | Against | Status |
|---|---|---|---|
| **A. Fix the current app only** (findings 1 and 2) | Removes the most serious problems; needed by every other option | Routines still cannot be edited | Raised by review; undecided |
| **B. A, plus routine management:** names, list, undo last, several routines | Meets the main need; reuses tested replay and marker logic | Selecting a routine needs an interface change; spans the controller submodule | Raised by review; undecided |
| **C. Fixed pick-and-place template:** the operator supplies object marker, destination and a few taught poses | Tasks are always pick and place; fits the cabinet demo's five repeated blocks | Less flexible; reusing offsets across different devices is untested | Raised by review; undecided |
| **D. Internal command table** | Fewer edits per command; less drift | Rules, examples and servers stay manual; little visible to operators | Raised by review; undecided |
| **E. Whole routine in one request:** the LLM drafts several steps from taught poses, then the operator reviews and confirms | Closest to the original idea; the model never moves the robot directly | Accuracy is unknown; needs draft state and all-or-nothing parsing | Raised by review; undecided |
| **F. Menu, form or terminal script instead of language** | Exact values; no misreading; useful baseline | Not hands-free; a script remains a terminal | Raised by review; undecided |
| **G. Separate module with its own executor** | Clean boundary for reuse | Duplicates replay, locking and stop logic | Raised by review; undecided |
| **H. Declared contract with generic calls** | Meets the author's main goal; fewer edits per command here too | No real second user yet; some partners still need an adapter | Chosen by author; based on ROS4HRI manifests |
| **J. Complete `generic_arm_interfaces` as the fixed contract:** every robot offers the same services | Builds on what exists; simplest app; keyword rules keep working | Partners write an adapter, which is more than declaring; a new kind of command still means editing the app | Raised after review; not chosen as the end goal |
| **K. Build on VulcanAI** | Maintained by eProsima; tools, validation and Ollama support exist | Beta; tools are Python code; no confirmation or ranges found; plans more than wanted | Raised after review; compare before stage 2 |
| **I. Autonomous planning or failure recovery** | None sought | Outside the purpose: the module helps a person create routines | Rejected by author |

## Key Decisions & Staging for Next Steps

### Decided by the author

- The central problem is the contract that makes `llm_app` reusable. The work is done in-house.
- Whoever connects a robot only declares its capabilities and does not touch the app.
- `llm_app` is only the interpreter. Each robot capability is a separate, described skill.
- The work starts with the gripper alone and moves the other commands one at a time.
- Saving and running routines stays on the robot's side for now.
- The stop and misread-phrase findings are not the priority for now.
- Tasks are always pick and place.
- The module helps create routines. No autonomous planning or failure recovery.
- The LLM stays local.
- A failed step stops the routine and is reported.

### Assumption not yet confirmed

- The app asks the operator when a required value is missing. Refusing with a clear message is the cheaper alternative.

### Open questions

1. **Build the part that turns text into validated calls, or use VulcanAI for it?**
2. How should the arm reach each pose: hand-guiding only, return to a named saved pose, or small spoken moves? Each adds a different risk. The current stop command acts only on a running sequence, so single moves by chat would need their own stop.
3. Which terminal steps cost the most time on the real FR3, as opposed to the simulation?
4. Is one routine with undo enough, or are several named routines needed?
5. May one sentence create several steps?
6. May voice start motion, or only handle short commands while values and review stay on screen?
7. Should opening the gripper by voice or LLM always need confirmation?
8. After a failure with a part in the gripper, what may the operator do?
9. Must existing sequence files keep working unchanged?
10. For the gripper, adopt the standard `hand_grasp` skill (no percentage) or keep the present service and describe it?

### Stages

The gripper-first order is accepted by the author. No code has been written or approved.

| Stage | What to do | Continue if |
|---|---|---|
| 0. Compare with VulcanAI | Try the gripper command with it and the local model | The choice between building and reusing is clear |
| 1. Describe the gripper | Write its manifest and validate it against the ROS4HRI schema | The present service needs no change |
| 2. Read it in `llm_app` | Derive the prompt entry, value checks, confirmation and call from the manifest; other commands unchanged | Existing tests and gesture mappings still pass |
| 3. Different simulated gripper | Change only the description | No edit inside `llm_app` |
| 4. Measure interpretation | About 20 Italian and English phrases, without gripper-specific rules | The author's accuracy target is met |
| 5. Move the other commands | One at a time: save pose, run, clear, marker, teach mode, stop | Each behaves as before |
| 6. Prepare for reuse | Complete the ARISE checklist and ask a partner to try it | A partner connects a robot without editing the app |

Any later test on the real robot should begin without an object and at reduced speed, with a person at the hardware emergency stop.

### Reasons to stop

- The simulated second robot cannot be connected without editing the app, even after the contract is revised.
- Potential partners would need so much adapter work that declaring saves them nothing.
- The local model cannot meet the agreed accuracy on the available GPU.

## References

1. ROS4HRI, Standard Skills: https://ros4hri.github.io/skills/index.html
2. ROS4HRI, skill definition schema: https://github.com/ros4hri/architecture_schemas/blob/main/schemas/skill.schema.json
3. ROS4HRI, list of skills (JSON): https://ros4hri.github.io/skills.json
4. ARISE, Make your Module ARISE-ready: https://arise-framework-documentation.readthedocs.io/en/latest/rst/contribute/arise_ready.html
5. ARISE, LLM-driven Robots: https://arise-framework-documentation.readthedocs.io/en/latest/rst/how_to/llm_driven_robots.html
6. eProsima, VulcanAI: https://github.com/eProsima/VulcanAI
