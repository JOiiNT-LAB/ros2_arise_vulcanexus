# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Tests for SystemStatusChecker with a fake node and gripper client."""

import pytest

pytest.importorskip('sensor_msgs')

from llm_app import system_status  # noqa: E402
from llm_app.system_status import SystemStatusChecker  # noqa: E402


class _Node:
    def __init__(self, publishers=1):
        self.publishers = publishers

    def create_subscription(self, *args, **kwargs):
        pass

    def count_publishers(self, topic):
        return self.publishers


class _Gripper:
    srv_name = '/gripper/command'

    def __init__(self, ready=True):
        self._ready = ready

    def service_is_ready(self):
        return self._ready


def _checker(publishers=1, gripper_ready=True):
    return SystemStatusChecker(_Node(publishers), '/joint_states', '/camera/image',
                               _Gripper(gripper_ready), None)


def test_everything_down():
    report = _checker(publishers=0, gripper_ready=False).check()
    assert report.count('[FAIL]') == 3
    assert 'no recent messages on /joint_states' in report
    assert 'no publisher on /camera/image' in report


def test_robot_without_a_gripper_skill():
    checker = SystemStatusChecker(_Node(), '/joint_states', '/camera/image', None, None)
    assert '[FAIL] Gripper — no gripper skill declared' in checker.check()


def test_everything_up():
    checker = _checker()
    checker._on_joint_states(None)
    report = checker.check()
    assert report.count('[OK]') == 3 and '[FAIL]' not in report


def test_joint_states_go_stale(monkeypatch):
    checker = _checker()
    monkeypatch.setattr(system_status.time, 'time', lambda: 1000.0)
    checker._on_joint_states(None)
    monkeypatch.setattr(system_status.time, 'time',
                        lambda: 1000.0 + system_status.STALE_AFTER_SEC + 1)
    assert '[FAIL] Arm' in checker.check()


def test_each_check_is_independent():
    checker = _checker(publishers=0)
    checker._on_joint_states(None)
    report = checker.check()
    assert '[OK]   Arm' in report and '[OK]   Gripper' in report and '[FAIL] Camera' in report
