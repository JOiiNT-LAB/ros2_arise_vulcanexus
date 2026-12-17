# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Tests for LlmAppSkillImpl.run_skill / goal handling, without starting a ROS node."""

import threading
from types import SimpleNamespace

import pytest

pytest.importorskip('rclpy')
pytest.importorskip('llm_app_skill_msgs')
pytest.importorskip('std_skills')
pytest.importorskip('diagnostic_msgs')

from llm_app import ollama_client  # noqa: E402
from llm_app.skill_impl import LlmAppSkillImpl  # noqa: E402
from std_srvs.srv import Trigger  # noqa: E402


class _Logger:
    def info(self, *a): pass
    warn = warning = error = info


class _Dispatcher:
    def __init__(self):
        self.calls = []

    def dispatch(self, intent_json):
        self.calls.append(intent_json)
        return 'done'


class _StopClient:
    def __init__(self, ready=True):
        self.requests = []
        self._ready = ready

    def service_is_ready(self):
        return self._ready

    def call_async(self, request):
        self.requests.append(request)


class _Goal:
    def __init__(self, text, caller='chat', cancel=False):
        self.request = SimpleNamespace(skill_data=text, meta=SimpleNamespace(caller=caller))
        self.is_cancel_requested = cancel
        self.outcome = None

    def succeed(self): self.outcome = 'succeed'
    def abort(self): self.outcome = 'abort'
    def canceled(self): self.outcome = 'canceled'
    def publish_feedback(self, msg): pass


@pytest.fixture
def skill(monkeypatch):
    """A skill with the ROS parts replaced by fakes (the node's __init__ is not run)."""
    s = object.__new__(LlmAppSkillImpl)
    s.get_logger = lambda: _Logger()
    s._pending = {}
    s._skills = {'lamp': {'id': 'lamp', 'parameters': {'in': [
        {'name': 'on', 'type': 'bool', 'required': True}]}},
        'clear_poses': {'id': 'clear_poses', 'confirm': True},
        'execute_tasks': {'id': 'execute_tasks', 'confirm': True},
        'stop': {'id': 'stop', 'confirm': False, 'srv': Trigger, 'client': _StopClient()}}
    s._lock = threading.Lock()
    s._nb_requests = 0
    s._cancel_event = threading.Event()
    s._dispatcher = _Dispatcher()
    # The LLM resolves everything it is asked to as "clear the poses".
    monkeypatch.setattr(ollama_client, 'ask_ollama',
                        lambda text, logger=None, skills=None: {'intent': 'clear_poses'})
    return s


def test_llm_destructive_intent_waits_for_confirmation(skill):
    reply = skill.run_skill('wipe the lot please', caller='chat')
    assert 'conferma' in reply and not skill._dispatcher.calls
    assert skill.run_skill('conferma', caller='chat') == 'done'
    assert skill._dispatcher.calls == [{'intent': 'clear_poses'}]


def test_llm_skill_without_declared_risk_waits_for_confirmation(skill, monkeypatch):
    monkeypatch.setattr(ollama_client, 'ask_ollama', lambda text, logger=None, skills=None: {
        'intent': 'lamp', 'on': True, 'task_name': 'noise'})
    reply = skill.run_skill('let there be light', caller='chat')
    assert 'on=True' in reply and 'noise' not in reply and not skill._dispatcher.calls
    assert skill.run_skill('conferma', caller='chat') == 'done'
    assert skill._dispatcher.calls == [{'intent': 'lamp', 'on': True}]
    skill._skills['lamp']['confirm'] = False
    assert skill.run_skill('let there be light', caller='chat') == 'done'


def test_rules_that_do_not_fit_the_declared_skill_go_to_the_llm(skill, monkeypatch):
    skill._skills = {'gripper': {**skill._skills['lamp'], 'id': 'gripper', 'confirm': False}}
    monkeypatch.setattr(ollama_client, 'ask_ollama', lambda text, logger=None, skills=None: {
        'intent': 'gripper', 'on': False})
    assert skill.run_skill('open the gripper') == 'done'
    assert skill._dispatcher.calls == [{'intent': 'gripper', 'on': False}]


def test_rules_for_an_undeclared_skill_go_to_the_llm(skill, monkeypatch):
    skill._skills['lamp']['confirm'] = False
    monkeypatch.setattr(ollama_client, 'ask_ollama', lambda text, logger=None, skills=None: {
        'intent': 'lamp', 'on': True})
    assert skill.run_skill('open the gripper') == 'done'
    assert skill._dispatcher.calls == [{'intent': 'lamp', 'on': True}]


def test_undeclared_stop_never_reaches_the_llm(skill):
    del skill._skills['stop']  # the fixture's LLM would answer clear_poses
    skill.run_skill('stop')
    assert skill._dispatcher.calls == [{'intent': 'stop'}]


def test_confirmation_from_another_caller_does_not_count(skill):
    skill.run_skill('wipe the lot please', caller='chat')
    assert skill.run_skill('conferma', caller='voice').startswith('Nothing to confirm')
    assert not skill._dispatcher.calls
    # the other source did not consume the chat's pending command
    assert skill.run_skill('conferma', caller='chat') == 'done'


def test_any_message_consumes_the_pending_command(skill):
    skill.run_skill('wipe the lot please', caller='chat')
    skill.run_skill('status', caller='chat')
    assert skill.run_skill('conferma', caller='chat').startswith('Nothing to confirm')


def test_voice_needs_confirmation_even_for_rules(skill):
    reply = skill.run_skill('execute the sequence', caller='voice')
    assert 'conferma' in reply and not skill._dispatcher.calls
    assert skill.run_skill('conferma', caller='voice') == 'done'
    assert skill._dispatcher.calls == [{'intent': 'execute_tasks'}]


def test_typed_rules_run_without_confirmation(skill):
    assert skill.run_skill('execute the sequence', caller='chat') == 'done'


def test_structured_intent_from_voice_is_not_held(skill):
    assert skill.run_skill('{"intent": "clear_poses"}', caller='voice') == 'done'


def test_request_counter_is_thread_safe(skill):
    threads = [threading.Thread(target=lambda: [skill._dispatch({'intent': 'stop'}, None)
                                                for _ in range(200)])
               for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert skill._nb_requests == 1600


def test_cancel_stops_the_sequence_and_the_wait(skill):
    assert skill.on_cancel(_Goal('x')).name == 'ACCEPT'
    assert skill._cancel_event.is_set()
    assert len(skill._skills['stop']['client'].requests) == 1
    future = SimpleNamespace(done=lambda: False)
    assert skill._wait_future(future, timeout=5.0) is None


def test_cancel_without_stop_service_still_accepts(skill):
    skill._skills['stop']['client'] = client = _StopClient(ready=False)
    assert skill.on_cancel(_Goal('x')).name == 'ACCEPT'
    assert not client.requests
    del skill._skills['stop']
    assert skill.on_cancel(_Goal('x')).name == 'ACCEPT'


@pytest.mark.parametrize('text, cancel, outcome', [
    ('execute the sequence', False, 'succeed'),
    ('execute the sequence', True, 'canceled'),
])
def test_goal_outcome(skill, text, cancel, outcome):
    goal = _Goal(text, cancel=cancel)
    skill.on_request_exec(goal)
    assert goal.outcome == outcome


def test_failed_command_aborts_and_sets_the_error_code(skill):
    skill._dispatcher.dispatch = lambda intent_json: 'Error in clear_poses: boom'
    goal = _Goal('execute the sequence')
    result = skill.on_request_exec(goal)
    assert goal.outcome == 'abort'
    assert result.result.error_msg == 'Error in clear_poses: boom'
    assert result.result.error_code != 0
