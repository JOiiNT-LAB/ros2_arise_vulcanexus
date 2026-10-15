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
    ('clear', 'clear_poses'),
    ('pulisci le pose', 'clear_poses'),
    ('is everything connected?', 'system_status'),
    ('re-lock the marker', 'relock_marker'),
])
def test_other_intents(text, intent):
    assert ic.parse_intent_rule_based(text) == {'intent': intent}


@pytest.mark.parametrize('text', [
    'save position relative to amerkl',  # typo on the frame: must not guess mode 0
    'save gripper at 50%',               # needs the LLM
    'handle the box',                    # "hand" must not match inside "handle"
    'unlock the door',                   # lock words need a marker word too
    'stop',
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


def test_negated_status_query_is_not_refused():
    # read-only: refusing it would only hide information
    result = ic.parse_intent_rule_based('is the arm not connected?')
    assert result == {'intent': 'system_status'}


@pytest.mark.parametrize('text', ['runway', 'running late', 'reset'])
def test_no_destructive_false_positive(text):
    result = ic.parse_intent_rule_based(text)
    assert result is None or result['intent'] not in ('execute_tasks', 'clear_poses')


@pytest.mark.parametrize('intent_json, fragment', [
    ({'intent': 'save_pose', 'save_mode': 1}, 'marker-relative'),
    ({'intent': 'save_pose', 'save_mode': 7}, 'mode 7'),
    ({'intent': 'gripper', 'command': 'open', 'gripper_type': 'robotiq'}, 'robotiq'),
    ({'intent': 'save_gripper', 'command': 'close'}, 'close'),
    ({'intent': 'clear_poses'}, 'Clearing'),
    ({'intent': 'execute_tasks'}, 'Executing'),
    ({'intent': 'system_status'}, 'Checking'),
    ({'intent': 'relock_marker'}, 'Re-locking'),
    ({'intent': 'something_else'}, "'something_else'"),
])
def test_describe_intent(intent_json, fragment):
    assert fragment in ic.describe_intent(intent_json)
