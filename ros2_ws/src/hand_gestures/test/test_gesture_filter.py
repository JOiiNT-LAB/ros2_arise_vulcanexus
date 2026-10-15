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

"""Tests for the gesture debouncing (no ROS needed)."""

from hand_gestures.gesture_filter import GestureFilter


def _feed(f, samples):
    """Feed (t, name) samples; return the (t, event) pairs that fired."""
    events = []
    for t, name in samples:
        event = f.update(t, name)
        if event:
            events.append((t, event))
    return events


def _frames(name, start, end, dt=0.1):
    n = round((end - start) / dt)
    return [(round(start + i * dt, 3), name) for i in range(n + 1)]


def test_fires_once_after_hold_time():
    f = GestureFilter(hold_time_s=0.6, release_time_s=0.3, cooldown_s=1.0)
    assert _feed(f, _frames('THUMB_UP', 0.0, 3.0)) == [(0.6, 'THUMB_UP')]


def test_short_gesture_does_not_fire():
    f = GestureFilter(hold_time_s=0.6)
    assert _feed(f, _frames('THUMB_UP', 0.0, 0.5) + _frames(None, 0.6, 2.0)) == []


def test_flicker_does_not_reset_the_hold():
    f = GestureFilter(hold_time_s=0.6, release_time_s=0.3)
    samples = (_frames('THUMB_UP', 0.0, 0.3) + [(0.4, 'VICTORY')]
               + _frames('THUMB_UP', 0.5, 1.0))
    assert _feed(f, samples) == [(0.6, 'THUMB_UP')]


def test_fires_again_after_release():
    f = GestureFilter(hold_time_s=0.6, release_time_s=0.3, cooldown_s=1.0)
    samples = (_frames('THUMB_UP', 0.0, 1.0) + _frames(None, 1.1, 1.6)
               + _frames('THUMB_UP', 1.7, 3.0))
    assert [e for _, e in _feed(f, samples)] == ['THUMB_UP', 'THUMB_UP']


def test_cooldown_delays_the_next_event():
    f = GestureFilter(hold_time_s=0.2, release_time_s=0.1, cooldown_s=2.0)
    events = _feed(f, _frames('THUMB_UP', 0.0, 0.3) + _frames('VICTORY', 0.4, 3.0))
    assert events[0] == (0.2, 'THUMB_UP')
    assert events[1][1] == 'VICTORY' and events[1][0] >= 2.2


def test_other_counts_as_no_gesture():
    f = GestureFilter(hold_time_s=0.2)
    assert _feed(f, _frames('OTHER', 0.0, 2.0)) == []
    assert f.current is None
