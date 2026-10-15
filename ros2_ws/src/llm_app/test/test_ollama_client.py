# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Tests for the Ollama fallback client (HTTP layer mocked, no server needed)."""

import json
from unittest import mock

import pytest

from llm_app import ollama_client


class _FakeResponse:
    """Streams the given text as Ollama-style JSON lines, one chunk each."""

    def __init__(self, chunks):
        self._lines = [json.dumps({'response': c}).encode('utf-8') for c in chunks]

    def iter_lines(self):
        return iter(self._lines)


def _ask(chunks):
    with mock.patch.object(ollama_client.requests, 'post',
                           return_value=_FakeResponse(chunks)):
        return ollama_client.ask_ollama('anything')


def test_valid_json_split_across_chunks():
    assert _ask(['{"intent": "clear_', 'poses"}']) == {'intent': 'clear_poses'}


def test_json_surrounded_by_text():
    chunks = ['Sure! ', '{"intent": "execute_tasks"}', ' Done.']
    assert _ask(chunks) == {'intent': 'execute_tasks'}


@pytest.mark.parametrize('chunks', [
    ['no json here'],
    [],
    ['{"intent": '],  # truncated JSON
])
def test_unusable_output_returns_none(chunks):
    assert _ask(chunks) is None


def test_network_error_returns_none():
    with mock.patch.object(ollama_client.requests, 'post',
                           side_effect=ConnectionError('refused')):
        assert ollama_client.ask_ollama('anything') is None


def test_user_text_goes_into_the_prompt():
    with mock.patch.object(ollama_client.requests, 'post',
                           return_value=_FakeResponse(['{}'])) as post:
        ollama_client.ask_ollama('please do a thing')
    prompt = post.call_args.kwargs['json']['prompt']
    assert 'please do a thing' in prompt
    assert '{USER_COMMAND}' not in prompt
