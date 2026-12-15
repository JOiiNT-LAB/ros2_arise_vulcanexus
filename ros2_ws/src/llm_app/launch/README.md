# launch

## Overview
Launch description that starts the `llm_app` skill as a lifecycle node and drives it to `active`.
It is installed to `share/llm_app/launch` by `../setup.py`.

## Interface
- `llm_app.launch.py:generate_launch_description()` starts `launch_ros.actions.LifecycleNode`
  (package `llm_app`, executable `start_skill`, name `llm_app`, empty namespace), with parameters,
  remappings and arguments taken from `launch_pal.get_pal_configuration(pkg='llm_app', node='llm_app')`
  (defaults in [`../config/00-defaults.yml`](../config/00-defaults.yml)).

## Invariants
- The node is configured at launch via `EmitEvent(ChangeState(TRANSITION_CONFIGURE))` and activated
  once, when it reaches `inactive` (`OnStateTransition(..., handle_once=True)`)
  [llm_app.launch.py:generate_launch_description].
- `on_configure()` blocks until the `generic_arm_controller` services exist, so activation waits
  for them [../llm_app/skill_impl.py:on_configure].

## Side Effects
- Spawns the `start_skill` process (output `both`, `emulate_tty=True`) and emits lifecycle
  transitions [llm_app.launch.py].

## Verification
- Run (not run here): `ros2 launch llm_app llm_app.launch.py`; normally started
  by `arm_gz_bringup`'s `bringup.launch.py` with `enable_llm:=true`.
