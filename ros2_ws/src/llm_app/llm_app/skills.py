# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""
Robot skills declared by the installed packages, in the ROS4HRI format.

An interface package defines a skill in its package.xml (<skill>), the package that serves it
declares <implements type="skill" package=... id=...>. The schema is ros4hri/architecture_schemas;
"values", "range", "pattern", "required_if", "only_if", "fallback", "field", "confirm",
"timeout_s" and "examples" are ours.
"""

import json
import os
import re
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_packages_with_prefixes
from rosidl_runtime_py.utilities import get_service
import yaml

_TYPES = {'string': str, 'bool': bool, 'int': int, 'float': (int, float)}


def _inputs(skill):
    return skill.get('parameters', {}).get('in', [])


def _load(text):
    """Parse and check one definition; raise if the app could not call it."""
    skill = yaml.safe_load(text)
    srv = skill['srv'] = get_service(skill['datatype'])
    fields = srv.Request.get_fields_and_field_types()
    for p in _inputs(skill):
        if p.get('field', p['name']) not in fields or p['type'] not in _TYPES:
            raise ValueError(f"parameter {p['name']} ({p['type']}) not usable with {srv}")
        re.compile(p.get('pattern', ''))
    if not {'success', 'message'} <= set(srv.Response.get_fields_and_field_types()):
        raise ValueError(f"{srv} does not answer with success and message")
    skill['description'], skill['default_interface_path']  # KeyError if missing
    return skill


def load_skills(logger):
    """Return {id: definition} of the skills some installed package implements."""
    defined, implemented = {}, set()
    for package, prefix in get_packages_with_prefixes().items():
        path = os.path.join(prefix, 'share', package, 'package.xml')
        if not os.path.isfile(path):
            continue
        root = ET.parse(path).getroot()
        defined[package] = [e.text for e in root.iterfind('export/skill')]
        implemented |= {(e.get('package'), e.get('id'))
                        for e in root.iterfind("export/implements[@type='skill']")}
    skills = {}
    for package, skill_id in sorted(implemented):
        for text in defined.get(package, []):
            try:
                header = yaml.safe_load(text)
                # shortcut: services only, add actions when a robot offers one (e.g. hand_grasp)
                if header['id'] != skill_id or header['interface'] != 'service':
                    continue
                if skill_id in skills:
                    raise ValueError('already defined by another package')
                skills[skill_id] = _load(text)
            except Exception as e:  # one bad manifest must not stop the other skills
                logger.error(f'Skill {skill_id} of {package} ignored: {e!r}')
    return skills


def _is_valid(p, value):
    low, high = p.get('range', (None, None))
    return (isinstance(value, _TYPES[p['type']])
            and isinstance(value, bool) == (p['type'] == 'bool')  # bool is an int subclass
            and value in p.get('values', [value])
            and (low is None or low <= value <= high)  # also rejects NaN
            and ('pattern' not in p or re.fullmatch(p['pattern'], value) is not None))


def read_fields(skill, data):
    """Return (declared fields of `data`, None), or (None, error) if one is missing or invalid."""
    values = {}
    for p in _inputs(skill):
        name, value = p['name'], data.get(p['name'])
        if 'fallback' in p and not _is_valid(p, value):
            value = p['fallback']
        if value is None or value == '':  # the rules and the LLM write "" for "not given"
            if p.get('required') or any(data.get(k) == v
                                        for k, v in p.get('required_if', {}).items()):
                return None, f"Error: {skill['id']} needs '{name}'."
            continue
        if not _is_valid(p, value):
            return None, f"Error: invalid {skill['id']} {name} {value!r}."
        for k, v in p.get('only_if', {}).items():
            if data.get(k) != v:
                return None, f"Error: {skill['id']} takes '{name}' only with {k} {v}."
        values[name] = float(value) if p['type'] == 'float' else value
    return values, None


def make_request(skill, values):
    """Build the service request from the values of read_fields()."""
    field = {p['name']: p.get('field', p['name']) for p in _inputs(skill)}
    return skill['srv'].Request(**{field[name]: value for name, value in values.items()})


def prompt_rules(skills):
    """Describe the skills to the LLM, one rule each."""
    lines = []
    for skill in skills.values():
        lines.append(f"   * \"{skill['id']}\": {skill['description']}")
        shape, notes = [f'"intent": "{skill["id"]}"'], []
        for p in _inputs(skill):
            kind = ' | '.join(json.dumps(v) for v in p['values']) if 'values' in p else p['type']
            if 'range' in p:
                kind += ' from {} to {}'.format(*p['range'])
            shape.append(f'"{p["name"]}": <{kind}>')
            if 'description' in p:
                notes.append(f"     - \"{p['name']}\": {p['description']}")
        lines += [f"     JSON: {{{', '.join(shape)}}}", *notes]
        lines += [f'     - e.g. {example}' for example in skill.get('examples', [])]
    return '\n'.join(lines)
