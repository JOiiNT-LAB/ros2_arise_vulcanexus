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

"""Tests for the Sunrise message translation (no ROS needed)."""

from hand_gestures.sunrise_events import gesture_event, HAND, speech_event, TOUCH
import pytest


@pytest.mark.parametrize('gesture_type, payload, name', [
    (HAND, 'pull', 'sunrise:pull'),
    (HAND, ' twist ', 'sunrise:twist'),
    (TOUCH, 'SINGLE_TAP', 'sunrise:touch:SINGLE_TAP'),
    (HAND, '', None),
    (TOUCH, '  ', None),
])
def test_gesture_event(gesture_type, payload, name):
    assert gesture_event(gesture_type, payload) == name


@pytest.mark.parametrize('transcription, path, timeout, name', [
    ('run job one', ['run', 'job', 'one'], False, 'sunrise:voice:run_job_one'),
    ('Run Job One', [], False, 'sunrise:voice:run_job_one'),
    ('run job one', ['run', 'job', 'one'], True, None),
    ('', [], False, None),
])
def test_speech_event(transcription, path, timeout, name):
    assert speech_event(transcription, path, timeout) == name


def test_constants_match_sunrise_msgs():
    msg = pytest.importorskip('sunrise_msgs.msg')
    assert (msg.Gesture.HAND, msg.Gesture.TOUCH) == (HAND, TOUCH)
