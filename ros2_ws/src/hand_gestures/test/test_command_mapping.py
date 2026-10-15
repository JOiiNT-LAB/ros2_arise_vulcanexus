# Copyright 2026 JOiiNT-LAB
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for the gesture -> intents mapping and arm-and-confirm (no ROS needed)."""

import os

from hand_gestures.command_mapping import (CommandMapper, load_mapping, parse_mapping,
                                           resolve_intent)
import pytest

DEFAULT_MAPPING = os.path.join(os.path.dirname(__file__), '..', 'config',
                               'gesture_mapping.yaml')
SAVE = {'intents': [{'intent': 'save_pose'}]}


def _mapping(**gestures):
    return parse_mapping({'gestures': gestures})


SUNRISE_MAPPING = os.path.join(os.path.dirname(__file__), '..', 'config',
                               'sunrise_mapping.yaml')


def test_sunrise_mapping_loads():
    mapping = load_mapping(SUNRISE_MAPPING)
    assert mapping.confirm_gesture == 'sunrise:touch:SINGLE_TAP'
    assert mapping.commands['sunrise:twist'].confirm
    assert mapping.commands['sunrise:voice:run_job_one'].confirm
    assert not mapping.commands['sunrise:up'].confirm


def test_demo_mapping_loads():
    mapping = load_mapping(os.path.join(os.path.dirname(__file__), '..', 'config',
                                        'demo_mapping.yaml'))
    assert set(mapping.commands) == {'OPEN_PALM', 'CLOSED_FIST'}
    assert mapping.cancel_gesture != 'OPEN_PALM'


def test_default_mapping_loads():
    mapping = load_mapping(DEFAULT_MAPPING)
    assert mapping.confirm_gesture == 'LOVE' and mapping.cancel_gesture == 'OPEN_PALM'
    assert mapping.commands['POINTING_UP'].confirm
    assert mapping.commands['THUMB_DOWN'].confirm
    assert not mapping.commands['THUMB_UP'].confirm
    intents = [i['intent'] for i in mapping.commands['CLOSED_FIST'].intents]
    assert intents == ['gripper', 'save_gripper']


@pytest.mark.parametrize('data', [
    None,
    {},
    {'gestures': {}},
    {'gestures': {'THUMB_UP': {'intents': [{'intent': 'launch'}]}}},
    {'gestures': {'THUMB_UP': {'intents': []}}},
    {'gestures': {'THUMB_UP': {**SAVE, 'extra': 1}}},
    {'gestures': {'THUMB_UP': {**SAVE, 'confirm': 'yes'}}},
    # moving the arm or deleting data without confirmation is refused
    {'gestures': {'THUMB_UP': {'intents': [{'intent': 'execute_tasks'}]}}},
    {'gestures': {'THUMB_UP': {'intents': [{'intent': 'clear_poses'}]}}},
    {'gestures': {'THUMB_UP': {'intents': [{'intent': 'teach_mode', 'enable': True}]}}},
    {'gestures': {'THUMB_UP': {'confirm': True,
                               'intents': [{'intent': 'teach_mode', 'enable': 'on'}]}}},
    # the confirm and cancel gestures can't run commands
    {'gestures': {'LOVE': SAVE}},
    {'gestures': {'THUMB_UP': SAVE}, 'confirm_gesture': 'LOVE', 'cancel_gesture': 'LOVE'},
    {'gestures': {'THUMB_UP': SAVE}, 'confirm_window_s': 0},
    {'gestures': {'THUMB_UP': SAVE}, 'typo': 1},
])
def test_invalid_mappings_are_refused(data):
    with pytest.raises(ValueError):
        parse_mapping(data)


def test_direct_gesture_runs():
    mapper = CommandMapper(_mapping(THUMB_UP=SAVE))
    decision = mapper.on_gesture('THUMB_UP', 0.0)
    assert decision.action == 'run' and decision.intents == [{'intent': 'save_pose'}]


def test_unknown_gesture_is_ignored():
    mapper = CommandMapper(_mapping(THUMB_UP=SAVE))
    assert mapper.on_gesture('VICTORY', 0.0).action == 'ignored'


def _confirm_mapper():
    return CommandMapper(_mapping(
        POINTING_UP={'confirm': True, 'intents': [{'intent': 'execute_tasks'}]},
        THUMB_UP=SAVE))


def test_arm_then_confirm_runs():
    mapper = _confirm_mapper()
    assert mapper.on_gesture('POINTING_UP', 0.0).action == 'armed'
    assert mapper.armed is not None and mapper.time_left(1.0) == pytest.approx(2.0)
    decision = mapper.on_gesture('LOVE', 2.0)
    assert decision.action == 'run' and decision.intents == [{'intent': 'execute_tasks'}]
    assert decision.description == 'execute_tasks'
    assert mapper.armed is None


def test_confirm_too_late_does_nothing():
    mapper = _confirm_mapper()
    mapper.on_gesture('POINTING_UP', 0.0)
    assert mapper.on_gesture('LOVE', 3.5).action == 'expired'
    assert mapper.on_gesture('LOVE', 4.0).action == 'ignored'


def test_tick_expires_the_armed_command():
    mapper = _confirm_mapper()
    mapper.on_gesture('POINTING_UP', 0.0)
    assert mapper.tick(1.0) is None
    assert mapper.tick(3.1).action == 'expired' and mapper.armed is None


def test_cancel_drops_the_armed_command():
    mapper = _confirm_mapper()
    mapper.on_gesture('POINTING_UP', 0.0)
    assert mapper.on_gesture('OPEN_PALM', 1.0).action == 'cancelled'
    assert mapper.on_gesture('LOVE', 1.5).action == 'ignored'


def test_confirm_or_cancel_alone_do_nothing():
    mapper = _confirm_mapper()
    assert mapper.on_gesture('LOVE', 0.0).action == 'ignored'
    assert mapper.on_gesture('OPEN_PALM', 0.0).action == 'ignored'


def test_another_gesture_drops_the_armed_command():
    mapper = _confirm_mapper()
    mapper.on_gesture('POINTING_UP', 0.0)
    assert mapper.on_gesture('THUMB_UP', 1.0).action == 'run'
    assert mapper.on_gesture('LOVE', 1.5).action == 'ignored'


@pytest.mark.parametrize('active, enable', [(False, True), (True, False)])
def test_teach_mode_toggle_is_resolved(active, enable):
    intent = {'intent': 'teach_mode', 'enable': 'toggle'}
    assert resolve_intent(intent, active) == {'intent': 'teach_mode', 'enable': enable}
    assert intent['enable'] == 'toggle'  # the mapping itself is not modified


def test_other_intents_are_sent_unchanged():
    intent = {'intent': 'teach_mode', 'enable': False}
    assert resolve_intent(intent, True) == intent
    assert resolve_intent({'intent': 'save_pose'}, True) == {'intent': 'save_pose'}
