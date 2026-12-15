# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""A robot with another gripper is commanded by declaring it, with no change to llm_app."""

import pytest

pytest.importorskip('rosidl_runtime_py')
pytest.importorskip('std_srvs')

from llm_app import ollama_client  # noqa: E402
from llm_app.skills import load_skills, prompt_rules, read_fields  # noqa: E402

VACUUM = """
      id: gripper
      description: Turn the suction cup on or off.
      interface: service
      default_interface_path: /vacuum/set
      datatype: std_srvs/srv/SetBool
      parameters:
        in:
          - {name: data, type: bool, required: true, description: true sucks}
"""


class _Logger:
    def __init__(self):
        self.errors = []

    def error(self, msg):
        self.errors.append(msg)


@pytest.fixture
def declare(tmp_path, monkeypatch):
    """Install packages made of a package.xml only, as the whole ament index."""
    monkeypatch.setenv('AMENT_PREFIX_PATH', str(tmp_path))

    def _declare(package, export):
        index = tmp_path / 'share/ament_index/resource_index/packages'
        index.mkdir(parents=True, exist_ok=True)
        (index / package).touch()
        (tmp_path / 'share' / package).mkdir()
        (tmp_path / 'share' / package / 'package.xml').write_text(
            f'<package><name>{package}</name><export>{export}</export></package>')
    return _declare


def _skill(text):
    return f'<skill content-type="yaml">{text}</skill>'


IMPLEMENTS = '<implements type="skill" package="vacuum_msgs" id="gripper"/>'


def test_another_gripper_needs_only_its_declaration(declare):
    declare('vacuum_msgs', _skill(VACUUM))
    declare('vacuum_driver', IMPLEMENTS)
    logger = _Logger()
    skill = load_skills(logger)['gripper']
    assert not logger.errors
    fields, error = read_fields(skill, {'intent': 'gripper', 'data': True, 'position': 0.5})
    assert error is None and skill['srv'].Request(**fields).data is True
    # what the rules answer to "open the gripper" does not fit: the app then asks the LLM
    assert read_fields(skill, {'intent': 'gripper', 'command': 'open', 'position': 1.0})[1]
    assert 'suction cup' in prompt_rules({'gripper': skill})


def test_a_definition_nobody_implements_is_not_offered(declare):
    declare('vacuum_msgs', _skill(VACUUM))
    assert load_skills(_Logger()) == {}


@pytest.mark.parametrize('old, new', [
    ('std_srvs/srv/SetBool', 'no_such_pkg/srv/Nope'),
    ('name: data', 'name: not_a_field'),
    ('type: bool', 'type: quaternion'),
    ('type: bool', "type: bool, pattern: '('"),
    ('description: Turn the suction cup on or off.', ''),
    ('id: gripper', 'id: [gripper'),
])
def test_a_bad_definition_is_refused_with_the_reason(declare, old, new):
    declare('vacuum_msgs', _skill(VACUUM.replace(old, new)))
    declare('vacuum_driver', IMPLEMENTS)
    logger = _Logger()
    assert load_skills(logger) == {}
    assert len(logger.errors) == 1 and 'gripper' in logger.errors[0]


def test_two_definitions_of_one_skill_are_reported(declare):
    declare('vacuum_msgs', _skill(VACUUM))
    declare('other_msgs', _skill(VACUUM))
    declare('driver', IMPLEMENTS + IMPLEMENTS.replace('vacuum_msgs', 'other_msgs'))
    logger = _Logger()
    assert len(load_skills(logger)) == 1 and len(logger.errors) == 1


def test_prompt_has_no_placeholder_left(monkeypatch):
    sent = {}

    def post(url, json, **kwargs):
        sent.update(json)
        raise ConnectionError
    monkeypatch.setattr(ollama_client.requests, 'post', post)
    ollama_client.ask_ollama('hello', skills={'lamp': {'id': 'lamp', 'description': 'Light.'}})
    assert '"lamp" | ' in sent['prompt'] and 'Light.' in sent['prompt']
    assert not any(p in sent['prompt'] for p in ('{SKILL_IDS}', '{SKILLS}', '{USER_COMMAND}'))
