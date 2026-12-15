# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Tests for the rule-based intent classifier (pure Python, no ROS needed)."""

import pytest

from llm_app import intent_classifier as ic


@pytest.mark.parametrize('text, expected', [
    # save_pose: the save mode follows the reference named in the phrase
    ('save position', {'save_mode': 0, 'reference_frame': ''}),
    ('SAVE POSE', {'save_mode': 0, 'reference_frame': ''}),
    ('save position relative to marker',
     {'save_mode': 1, 'reference_frame': 'aruco_marker'}),
    ('salva la posizione rispetto al marker',
     {'save_mode': 1, 'reference_frame': 'aruco_marker'}),
    ('salva la posa rispetto al marker 31',
     {'save_mode': 1, 'reference_frame': 'aruco_marker_31'}),
    ('salva la posa rispetto al marker numero 26',
     {'save_mode': 1, 'reference_frame': 'aruco_marker_26'}),
    ('save the pose relative to aruco id 33',
     {'save_mode': 1, 'reference_frame': 'aruco_marker_33'}),
])
def test_save_pose(text, expected):
    result = ic.parse_intent_rule_based(text)
    assert result['intent'] == 'save_pose'
    for key, value in expected.items():
        assert result[key] == value


@pytest.mark.parametrize('text', [
    'save pose relative to camera',
    'salva la posizione rispetto alla telecamera',
])
def test_save_relative_to_camera_is_refused(text):
    # there is no camera-relative mode: explain, never fall back to a base-frame save
    result = ic.parse_intent_rule_based(text)
    assert result['intent'] == 'none'
    assert 'camera' in result['message']


@pytest.mark.parametrize('text, command, position', [
    ('close gripper', 'close', 0.0),
    ('open hand', 'open', 1.0),
    ('chiudi la mano', 'close', 0.0),
    ('apri pinza', 'open', 1.0),
])
def test_gripper_now(text, command, position):
    result = ic.parse_intent_rule_based(text)
    assert result['intent'] == 'gripper'
    assert result['command'] == command
    assert result['position'] == position


@pytest.mark.parametrize('text, command', [
    ('save gripper open', 'open'),
    ('save the gripper close', 'close'),
])
def test_save_gripper(text, command):
    result = ic.parse_intent_rule_based(text)
    assert result['intent'] == 'save_gripper'
    assert result['command'] == command


@pytest.mark.parametrize('text, intent', [
    ('execute tasks', 'execute_tasks'),
    ('run', 'execute_tasks'),
    ('esegui i task', 'execute_tasks'),
    ('esegui la sequenza', 'execute_tasks'),
    ('cancella le pose salvate', 'clear_poses'),
    ('clear everything', 'clear_poses'),
    ('clear', 'clear_poses'),
    ('pulisci le pose', 'clear_poses'),
    ('prima cancella le pose', 'clear_poses'),
    ('is everything connected?', 'system_status'),
    ('re-lock the marker', 'relock_marker'),
    ('stop', 'stop'),
    ('ferma tutto', 'stop'),
    ('fermati', 'stop'),
    ('emergency stop', 'stop'),
    ('abort', 'stop'),
    ("don't stop", 'stop'),  # exempt from negation: stopping is the safe reading
])
def test_other_intents(text, intent):
    assert ic.parse_intent_rule_based(text) == {'intent': intent}


@pytest.mark.parametrize('text', [
    'save position relative to amerkl',  # typo on the frame: must not guess mode 0
    'save gripper at 50%',               # needs the LLM
    'handle the box',                    # "hand" must not match inside "handle"
    'unlock the door',                   # lock words need a marker word too
    '',
    '   ',
])
def test_left_to_the_llm(text):
    assert ic.parse_intent_rule_based(text) is None


@pytest.mark.parametrize('text', [
    "don't execute",
    'do not clear the poses',
    'non eseguire',
    'non cancellare le pose',
    'never run it',
    'save the position without the marker',
    'senza salvare',
    'don’t execute',  # typographic apostrophe (speech-to-text, phone keyboards)
])
def test_negated_command_is_refused(text):
    result = ic.parse_intent_rule_based(text)
    assert result['intent'] == 'none'
    assert result['message']


@pytest.mark.parametrize('text, intent', [
    ('salva la posa non relativo al marker', 'save_pose'),
    ('non relativo al marker, salva la posa', 'save_pose'),
    ('no, esegui la sequenza', 'execute_tasks'),
])
def test_no_and_non_away_from_an_action_do_not_negate(text, intent):
    assert ic.parse_intent_rule_based(text)['intent'] == intent


@pytest.mark.parametrize('text', ['no eseguire la sequenza', 'non mi cancellare le pose'])
def test_no_and_non_before_an_action_negate(text):
    assert ic.parse_intent_rule_based(text)['intent'] == 'none'


def test_negated_status_query_is_not_refused():
    # read-only: refusing it would only hide information
    result = ic.parse_intent_rule_based('is the arm not connected?')
    assert result == {'intent': 'system_status'}


@pytest.mark.parametrize('text', [
    'runway', 'running late', 'reset',
    'all clear, you can go',
    'is the camera clear and connected?',
    'I need to run to a meeting',
    'save this pose and then run it',
    'move the hand closer to the marker',
    'bring the hand close to the box',
    'we start the teach demo now',
])
def test_no_destructive_false_positive(text):
    # ordinary speech near the microphone must never move the arm, close the gripper,
    # delete the poses or switch teach mode
    result = ic.parse_intent_rule_based(text)
    assert result is None or result['intent'] not in (
        'execute_tasks', 'clear_poses', 'gripper', 'teach_mode')


@pytest.mark.parametrize('text', [
    "cancella l'ultima posa", 'cancella le ultime due pose', 'cancella la prima posa',
    'cancella la posa 3', 'clear the last pose',
    'delete the last pose', 'delete pose 3',
    "togli l'ultimo punto", "elimina l'ultima posa", 'remove the last point', 'cancella tutte le pose tranne la penultima',
])
def test_a_single_pose_does_not_clear_the_sequence(text):
    result = ic.parse_intent_rule_based(text)
    assert result == {'intent': 'none', 'message': ic._SINGLE_POSE_MESSAGE}


@pytest.mark.parametrize('intent_json, fragment', [
    ({'intent': 'save_pose', 'save_mode': 1}, 'marker-relative'),
    ({'intent': 'save_pose', 'save_mode': 1, 'reference_frame': 'aruco_marker_31'}, 'marker 31'),
    ({'intent': 'save_pose', 'save_mode': 7}, 'mode 7'),
    ({'intent': 'gripper', 'command': 'open', 'gripper_type': 'robotiq'}, 'robotiq'),
    ({'intent': 'save_gripper', 'command': 'close'}, 'close'),
    ({'intent': 'clear_poses'}, 'Clearing'),
    ({'intent': 'execute_tasks'}, 'Executing'),
    ({'intent': 'system_status'}, 'Checking'),
    ({'intent': 'relock_marker'}, 'Re-locking'),
    ({'intent': 'teach_mode', 'enable': True}, 'Enabling teach mode'),
    ({'intent': 'teach_mode', 'enable': False}, 'Disabling teach mode'),
    ({'intent': 'something_else'}, "'something_else'"),
])
def test_describe_intent(intent_json, fragment):
    assert fragment in ic.describe_intent(intent_json)


@pytest.mark.parametrize('text, enable', [
    ('enable teach mode', True),
    ('teach mode on', True),
    ('start hand guiding', True),
    ('attiva la modalità insegnamento', True),
    ('entra in guida manuale', True),
    ('teach mode off', False),
    ('disable teach mode', False),
    ('deactivate hand-guiding', False),
    ('disattiva la guida manuale', False),
    ('esci dalla modalità insegnamento', False),
])
def test_teach_mode(text, enable):
    assert ic.parse_intent_rule_based(text) == {'intent': 'teach_mode', 'enable': enable}


@pytest.mark.parametrize('text', ['teach mode', 'turn teach mode on and off'])
def test_teach_mode_without_a_clear_direction_is_left_to_the_llm(text):
    assert ic.parse_intent_rule_based(text) is None


def test_stop_teach_mode_stays_teach_mode():
    result = ic.parse_intent_rule_based('stop teach mode')
    assert result == {'intent': 'teach_mode', 'enable': False}


def test_negated_teach_mode_is_refused():
    assert ic.parse_intent_rule_based("don't enable teach mode")['intent'] == 'none'


@pytest.mark.parametrize('text, expected', [
    ('{"intent": "save_pose", "save_mode": 0}', {'intent': 'save_pose', 'save_mode': 0}),
    ('  {"intent": "teach_mode", "enable": true} ', {'intent': 'teach_mode', 'enable': True}),
])
def test_structured_intent(text, expected):
    assert ic.parse_structured_intent(text) == expected


@pytest.mark.parametrize('text', [
    'save position',          # plain text goes through the rules as before
    '["intent", "save_pose"]',
    '{"save_mode": 0}',
    '{"intent": 3}',
    '{not json',
    '',
])
def test_not_a_structured_intent(text):
    assert ic.parse_structured_intent(text) is None


@pytest.mark.parametrize('text, expected', [
    ('conferma', True), ('Confermo!', True), (' confirm. ', True),
    ('conferma la sequenza', False), ('no', False), ('', False),
])
def test_is_confirmation(text, expected):
    assert ic.is_confirmation(text) is expected


EXECUTE = {'intent': 'execute_tasks'}


@pytest.mark.parametrize('text, pending, now, expected', [
    ('conferma', (EXECUTE, 100.0), 110.0, EXECUTE),        # confirmed in time
    ('conferma', (EXECUTE, 100.0), 100.0 + ic.CONFIRM_WINDOW_S + 0.1, None),  # too late
    ('apri la pinza', (EXECUTE, 100.0), 101.0, None),      # anything else drops it
    ('conferma', None, 0.0, None),                         # nothing held
])
def test_take_pending(text, pending, now, expected):
    assert ic.take_pending(text, pending, now) == expected


@pytest.mark.parametrize('intent, needed', [
    ('teach_mode', True),
    ('gripper', False), ('save_pose', False), ('system_status', False),
])
def test_destructive_llm_intents_need_confirmation(intent, needed):
    assert ic.needs_confirmation({'intent': intent}) is needed
    if needed:
        request = ic.confirmation_request({'intent': intent, 'enable': True})
        assert request.startswith(f"Not done yet. I understood '{intent}' (enable=True)")
        assert 'conferma' in request


@pytest.mark.parametrize('text, negated', [
    ("don't move the gripper to half", True),   # would otherwise reach the LLM
    ('non spostare la pinza a metà', True),
    ('move the gripper to half', False),
])
def test_is_negated(text, negated):
    assert ic.is_negated(text) is negated
