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

"""Tests for the gesture names (no ROS needed, except the hri_msgs cross-check)."""

from hand_gestures import gesture_labels as gl
import pytest


@pytest.mark.parametrize('category, name', [
    ('Closed_Fist', 'CLOSED_FIST'),
    ('Open_Palm', 'OPEN_PALM'),
    ('Pointing_Up', 'POINTING_UP'),
    ('Thumb_Down', 'THUMB_DOWN'),
    ('Thumb_Up', 'THUMB_UP'),
    ('Victory', 'VICTORY'),
    ('ILoveYou', 'LOVE'),
    ('None', 'OTHER'),
    ('Something_New', 'OTHER'),
])
def test_mediapipe_categories(category, name):
    assert gl.from_mediapipe(category, 0.9, 0.7) == name


def test_weak_classification_is_no_gesture():
    assert gl.from_mediapipe('Thumb_Up', 0.69, 0.7) == 'OTHER'


@pytest.mark.parametrize('label, mirrored, value', [
    ('Left', True, gl.HRI_HANDEDNESS['LEFT']),
    ('Right', True, gl.HRI_HANDEDNESS['RIGHT']),
    ('Left', False, gl.HRI_HANDEDNESS['RIGHT']),   # MediaPipe assumes a mirrored image
    ('Right', False, gl.HRI_HANDEDNESS['LEFT']),
    ('', False, gl.HRI_HANDEDNESS['INDEPENDENT']),
])
def test_handedness(label, mirrored, value):
    assert gl.handedness_from_mediapipe(label, mirrored) == value


def test_round_trip():
    for name, value in gl.HRI_GESTURES.items():
        assert gl.to_hri(name) == value and gl.from_hri(value) == name
    assert gl.from_hri(99) == 'OTHER'


def test_constants_match_hri_msgs():
    msg = pytest.importorskip('hri_msgs.msg')
    for name, value in gl.HRI_GESTURES.items():
        assert getattr(msg.Gesture, name) == value
    for name, value in gl.HRI_HANDEDNESS.items():
        assert getattr(msg.Gesture, name) == value
