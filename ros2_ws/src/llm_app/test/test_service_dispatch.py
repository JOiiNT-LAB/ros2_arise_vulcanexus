# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Tests for ServiceDispatcher with fake service clients (needs the ROS msgs)."""

from types import SimpleNamespace

import pytest

pytest.importorskip('generic_arm_interfaces')
pytest.importorskip('std_srvs')

from llm_app.service_dispatch import ServiceDispatcher  # noqa: E402
from llm_app.skills import load_skills  # noqa: E402


class _Logger:
    def info(self, _msg):
        pass

    error = info


# The real declarations, from the installed generic_arm_interfaces and generic_arm_controller
SKILLS = load_skills(_Logger())
DECLARED = ('gripper', 'save_pose', 'execute_tasks', 'clear_poses', 'relock_marker')
if not set(DECLARED) <= set(SKILLS):
    pytest.skip('generic_arm_controller is not installed', allow_module_level=True)


class _FakeClient:
    """Records every request instead of calling a ROS service."""

    def __init__(self, ready=True):
        self.requests = []
        self._ready = ready

    def call_async(self, request):
        self.requests.append(request)
        return request

    def service_is_ready(self):
        return self._ready


class _Status:
    def check(self):
        return 'status report'


def _make(response=None, relock_ready=True, teach_ready=True, stop_ready=True,
          gripper_ready=True):
    """Dispatcher whose wait_future returns `response` (None simulates a timeout)."""
    clients = {name: _FakeClient() for name in (
        'save_pose', 'gripper', 'clear_poses', 'execute_tasks', 'save_gripper')}
    clients['gripper'] = _FakeClient(ready=gripper_ready)
    clients['relock_marker'] = _FakeClient(ready=relock_ready)
    clients['teach_mode'] = _FakeClient(ready=teach_ready)
    clients['stop_sequence'] = _FakeClient(ready=stop_ready)
    dispatcher = ServiceDispatcher(
        skills={name: {**SKILLS[name], 'client': clients[name]}
                for name in DECLARED},
        save_gripper_client=clients['save_gripper'],
        teach_mode_client=clients['teach_mode'],
        stop_sequence_client=clients['stop_sequence'],
        wait_future=lambda future, timeout=None: response,
        status_checker=_Status(),
        logger=_Logger())
    return dispatcher, clients


def _ok(message='done'):
    return SimpleNamespace(success=True, message=message)


def _no_requests(clients):
    return all(not c.requests for c in clients.values())


@pytest.mark.parametrize('intent, client', [
    ('clear_poses', 'clear_poses'),
    ('execute_tasks', 'execute_tasks'),
    ('relock_marker', 'relock_marker'),
    ('stop', 'stop_sequence'),
])
def test_trigger_intents_call_their_service(intent, client):
    dispatcher, clients = _make(_ok('all good'))
    assert dispatcher.dispatch({'intent': intent}) == 'all good'
    assert len(clients[client].requests) == 1


def test_save_pose_fills_the_request():
    dispatcher, clients = _make(_ok())
    dispatcher.dispatch({'intent': 'save_pose', 'save_mode': 1,
                         'task_name': 'pick', 'reference_frame': 'aruco_marker'})
    req = clients['save_pose'].requests[0]
    assert (req.save_mode, req.task_name, req.reference_frame) == (1, 'pick', 'aruco_marker')


@pytest.mark.parametrize('payload', [
    {'save_mode': 1, 'reference_frame': 'base_link'},
    {'save_mode': 1, 'reference_frame': 'aruco_marker_x'},
    {'save_mode': 1, 'reference_frame': 'aruco_marker_31\n'},
    {'save_mode': 1, 'reference_frame': ''},
    {'save_mode': 1},
    {'reference_frame': 'aruco_marker'},
    {'save_mode': 0, 'reference_frame': 'aruco_marker'},
    {'save_mode': 1, 'reference_frame': 5},
])
def test_save_pose_rejects_invalid_or_incoherent_frame(payload):
    dispatcher, clients = _make(_ok())
    assert dispatcher.dispatch({'intent': 'save_pose', **payload}).startswith('Error')
    assert not clients['save_pose'].requests


@pytest.mark.parametrize('name, expected', [
    ('pick_1', 'pick_1'), ('Pick Up', 'voice_saved_pose'), ('a' * 41, 'voice_saved_pose'),
    ('', 'voice_saved_pose'), ('../x', 'voice_saved_pose'), (7, 'voice_saved_pose'),
    (None, 'voice_saved_pose'),
])
def test_save_pose_task_name_is_sanitised(name, expected):
    dispatcher, clients = _make(_ok())
    dispatcher.dispatch({'intent': 'save_pose', 'save_mode': 0, 'reference_frame': '',
                         'task_name': name})
    assert clients['save_pose'].requests[0].task_name == expected


def test_save_pose_marker_number_frame_is_accepted():
    dispatcher, clients = _make(_ok())
    dispatcher.dispatch({'intent': 'save_pose', 'save_mode': 1,
                         'reference_frame': 'aruco_marker_31'})
    assert clients['save_pose'].requests[0].reference_frame == 'aruco_marker_31'


@pytest.mark.parametrize('payload, sent', [
    ({'command': 'close'}, ('close', 0.0)),
    ({'command': 'open', 'position': 1, 'gripper_type': 'auto'}, ('open', 1.0)),
    ({'command': 'move', 'position': 0.5}, ('move', 0.5)),
])
def test_gripper_skill_fills_the_request(payload, sent):
    dispatcher, clients = _make(_ok())
    assert dispatcher.dispatch({'intent': 'gripper', **payload}) == 'done'
    req = clients['gripper'].requests[0]
    assert (req.command, req.position) == sent


def test_execute_waits_for_the_whole_sequence_and_asks_confirmation():
    dispatcher, _ = _make()
    waited = []
    dispatcher._wait_future = lambda future, timeout: waited.append(timeout)
    assert 'may still be running' in dispatcher.dispatch({'intent': 'execute_tasks'})
    assert waited == [600.0] and SKILLS['execute_tasks']['confirm'] is True


def test_clear_asks_confirmation_and_relock_does_not():
    assert SKILLS['clear_poses']['confirm'] is True
    assert SKILLS['relock_marker']['confirm'] is False


def test_skill_when_service_missing():
    dispatcher, clients = _make(_ok(), gripper_ready=False)
    assert dispatcher.dispatch({'intent': 'gripper', 'command': 'open'}) == \
        'Error: /gripper/command not available.'
    assert not clients['gripper'].requests


def test_save_gripper_uses_its_own_client():
    dispatcher, clients = _make(_ok())
    dispatcher.dispatch({'intent': 'save_gripper', 'command': 'open', 'position': 1.0})
    assert len(clients['save_gripper'].requests) == 1
    assert not clients['gripper'].requests


@pytest.mark.parametrize('intent', [
    'save_pose', 'gripper', 'clear_poses', 'execute_tasks', 'save_gripper', 'relock_marker',
])
def test_timeout_is_reported(intent):
    dispatcher, _ = _make(response=None)
    assert dispatcher.dispatch(
        {'intent': intent, 'command': 'open', 'save_mode': 0}).startswith('Error: Timeout')


def test_service_failure_is_reported():
    dispatcher, _ = _make(SimpleNamespace(success=False, message='boom'))
    result = dispatcher.dispatch({'intent': 'clear_poses'})
    assert 'Error' in result and 'boom' in result


def test_stop_when_service_missing():
    dispatcher, clients = _make(_ok(), stop_ready=False)
    assert dispatcher.dispatch({'intent': 'stop'}) == 'Error: /stop_sequence not available.'
    assert not clients['stop_sequence'].requests


def test_relock_when_service_missing():
    dispatcher, clients = _make(_ok(), relock_ready=False)
    assert dispatcher.dispatch({'intent': 'relock_marker'}) == \
        'Error: /relock_marker not available.'
    assert not clients['relock_marker'].requests


def test_system_status_does_not_call_a_service():
    dispatcher, clients = _make(_ok())
    assert dispatcher.dispatch({'intent': 'system_status'}) == 'status report'
    assert _no_requests(clients)


@pytest.mark.parametrize('payload', [
    ['intent', 'save_pose'],
    'save_pose',
    None,
    {'intent': 'launch_missiles'},
    {},
    {'intent': 'save_pose'},  # no mode: must not default to the robot base
    {'intent': 'save_pose', 'save_mode': '1'},
    {'intent': 'save_pose', 'save_mode': 2},
    {'intent': 'save_pose', 'save_mode': 5},
    {'intent': 'save_pose', 'save_mode': True},
    {'intent': 'gripper', 'command': 'open', 'position': 'abc'},
    {'intent': 'gripper', 'command': 'open', 'position': 2.0},
    {'intent': 'gripper', 'command': 'open', 'position': float('nan')},
    {'intent': 'gripper', 'command': ['open']},
    {'intent': 'gripper', 'command': 'move'},  # no position: must not default to closed
    {'intent': 'save_gripper'},  # no command: must not default to open
    {'intent': 'save_gripper', 'command': 'move'},
    {'intent': 'save_gripper', 'command': 'open', 'position': -0.1},
    {'intent': 'gripper'},
    {'intent': 'gripper', 'command': 'crush'},
    {'intent': ['gripper']},
    {'intent': 'teach_mode'},
    {'intent': 'teach_mode', 'enable': 'true'},
    {'intent': 'teach_mode', 'enable': 1},
])
def test_invalid_payload_is_rejected_without_calling_anything(payload):
    dispatcher, clients = _make(_ok())
    assert dispatcher.dispatch(payload).startswith('Error')
    assert _no_requests(clients)


@pytest.mark.parametrize('enable', [True, False])
def test_teach_mode_sends_the_requested_state(enable):
    dispatcher, clients = _make(_ok('teach mode updated'))
    assert dispatcher.dispatch({'intent': 'teach_mode', 'enable': enable}) == 'teach mode updated'
    assert [r.data for r in clients['teach_mode'].requests] == [enable]


def test_teach_mode_when_service_missing():
    dispatcher, clients = _make(_ok(), teach_ready=False)
    assert dispatcher.dispatch({'intent': 'teach_mode', 'enable': True}).startswith('Error')
    assert not clients['teach_mode'].requests


def test_teach_mode_without_client_is_reported():
    dispatcher, _ = _make(_ok())
    dispatcher._teach_mode_client = None  # dispatcher built by an older caller
    assert dispatcher.dispatch({'intent': 'teach_mode', 'enable': True}).startswith('Error')


def test_teach_mode_timeout_and_failure_are_reported():
    dispatcher, _ = _make(response=None)
    result = dispatcher.dispatch({'intent': 'teach_mode', 'enable': True})
    assert result.startswith('Error: Timeout')
    dispatcher, _ = _make(SimpleNamespace(success=False, message='executing'))
    result = dispatcher.dispatch({'intent': 'teach_mode', 'enable': True})
    assert result.startswith('Error') and 'executing' in result
