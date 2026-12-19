# Contributing

- [Which code is ours](#which-code-is-ours)
- [Working with submodules](#working-with-submodules)
- [Adding code](#adding-code)
- [Conventions](#conventions)
- [Tests](#tests)
- [Keeping the documentation right](#keeping-the-documentation-right)

## Which code is ours

| Kind | Packages | Edit? |
|---|---|---|
| In-repo packages | `arm_gz_bringup`, `robots/franka/franka_description_panda_legacy` | yes, commit here |
| Own submodules (JOiiNT-LAB) | `arise_arm_controller` (packages `generic_arm_controller`, `generic_arm_interfaces`), `arise_llm_app` (packages `arise_llm_app`, `arise_llm_app_msgs`), `arise_object_locator` (with `arise_object_locator_msgs`), `arise_operator_web`, `arise_hand_gestures`, `vision/arise_handeye`, `grippers/qb_softhand/qb_softhand_ros2`, `grippers/qb_softhand/softhand_industry` | yes, [submodule workflow](#working-with-submodules) |
| Own forks (LeoPits) | `vision/aruco_ros` (of pal-robotics) | yes, submodule workflow; keep the diff from upstream small |
| Upstream | everything else under `robots/`, `grippers/`, `vision/`, `hri/` (UR, Franka, OnRobot, Robotiq, `serial`, RealSense, ros4hri, `launch_pal`) | **no**: don't modify; if a change is unavoidable, fork it first |

When in doubt, the URL in `.gitmodules` is the truth.

## Working with submodules

A submodule is its own git repository; this repo only stores which commit of it to use.

```bash
cd ros2_ws/src/arise_arm_controller
git switch main                                 # submodules are checked out detached: get on a branch first
# ... edit, test ...
git commit -am "Describe the change"
git push

cd ../../..                                     # back in this repo
git add ros2_ws/src/arise_arm_controller      # record the new commit
git commit -m "Bump generic_arm_controller: describe the change"
```

Push the submodule **before** pushing the bump, otherwise others get a pointer to a commit that
doesn't exist on the remote.

Useful commands:

```bash
git submodule status                             # '-' prefix = not checked out, '+' = differs from the recorded commit
git submodule update --init --recursive          # check out what this repo records
git submodule update --init <path>               # one of the submodules that are off by default
```

`git submodule update --remote` moves submodules to their latest upstream commit: do it per
submodule and on purpose, never on the whole tree (upstream drivers are pinned for a reason, e.g.
`realsense-ros` at 4.58.2 to match the apt `librealsense2`).

## Adding code

- **Vendor package** (driver, description, sensor): a submodule under the matching category:
  ```bash
  git submodule add <url> ros2_ws/src/<robots|grippers|vision|hri>/<vendor>/<name>
  ```
- **In-house package**: flat under `ros2_ws/src/<name>`. If other projects should reuse it,
  make it its own repository and add it as a submodule, like `generic_arm_controller`.
- **New robot**: [robots-and-simulation.md](robots-and-simulation.md#adding-a-new-robot). It is
  configuration, not code.
- **New command for chat, voice and gestures**: declare the service as a `<skill>` in `generic_arm_interfaces/package.xml`
  and as `<implements>` in `generic_arm_controller/package.xml`; `llm_app` needs no change
  ([how](../ros2_ws/src/arise_llm_app/arise_llm_app/README.md#adding-a-robot-skill)).
- **New service between packages**: in `generic_arm_interfaces`, so clients don't depend on the
  server package.

## Conventions

- New comments, log messages and docs in **English**. A lot of existing code and launch text
  is in Italian: leave it as it is unless you are rewriting that code anyway.
- No per-robot branches in node code: anything robot-specific is a profile field with a default
  that keeps the existing robots unchanged.
- Never make `/opt/openrobots` global ([why](installation.md#full-build-first-time-or-after-touching-c-packages)).
- `documents/` (slides, reports) is local and gitignored; project documentation lives in `docs/`
  and in the package READMEs.

## Tests

```bash
colcon test --packages-select generic_arm_controller --pytest-args -p no:anyio && colcon test-result --verbose
python3 -m pytest -p no:anyio src/arise_arm_controller/generic_arm_controller/test/test_ik_safety.py     # a single file
```

`-p no:anyio`: the pip `anyio` (pulled in by `httpx` for Ollama) ships a pytest plugin too new
for Ubuntu's pytest 6.2, and without the flag pytest stops before running any test
(`No module named '_pytest.scope'`).

Whole workspace: the Franka C++ unit tests (vendored `franka_ros2`) link the C++ Pinocchio, so
they get `/opt/openrobots/lib`, scoped to their own command as for the build:

```bash
colcon test --pytest-args -p no:anyio
(export LD_LIBRARY_PATH=/opt/openrobots/lib:$LD_LIBRARY_PATH
 colcon test --packages-select franka_hardware franka_semantic_components franka_mobile \
   franka_robot_state_broadcaster franka_example_controllers)
colcon test-result --verbose
```

The `franka_bringup`, `franka_gripper` and `franka_gazebo_bringup` launch tests need a real
robot or a running Gazebo and fail otherwise.

Besides the ament linters (flake8, pep257, copyright), unit tests cover the pure-logic modules:
`generic_arm_controller` (`test_ik_safety.py`, `test_hand_eye.py`, `test_teach_mode.py`),
`llm_app` (`test_intent_classifier.py`, `test_ollama_client.py`, `test_service_dispatch.py`) and
`arise_hand_gestures` (`test_image_conversion.py`, `test_gesture_labels.py`, `test_gesture_filter.py`,
`test_command_mapping.py`, all passing the linters too). For anything that moves the robot, run the
[validation tutorial](validation-tutorial.md) (`validate_pipeline`) in simulation.

## Keeping the documentation right

Where things are written:

| Information | Place |
|---|---|
| What the project is, quick start, map of the docs | root `README.md` (keep it short) |
| Topics spanning several packages: install, architecture, robots, real hardware, calibration, troubleshooting | `docs/` |
| Interface and details of one package (nodes, topics, services, parameters, tools) | that package's README |

Write each fact in one place and link to it from the others. When you change a launch argument,
a profile field, a service or a frame name, grep the `.md` files for the old name in the same
commit.
