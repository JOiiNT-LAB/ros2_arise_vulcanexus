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

"""
Turn a per-frame gesture stream into discrete gesture events (no ROS needed).

The detector reports what the hand shows on every frame; a command must fire
once per deliberate gesture. A gesture fires when it has been held for
hold_time_s, then not again until it has been released (another gesture, or no
gesture, for release_time_s). Shorter interruptions - a misclassified frame, a
dropped detection - are ignored. cooldown_s is the minimum time between two
events of any gesture.
"""

NO_GESTURE = None


class GestureFilter:

    def __init__(self, hold_time_s=0.6, release_time_s=0.3, cooldown_s=1.0):
        self.hold_time_s = hold_time_s
        self.release_time_s = release_time_s
        self.cooldown_s = cooldown_s
        self._current = NO_GESTURE
        self._since = 0.0
        self._last_seen = 0.0
        self._fired = False
        self._last_event = float('-inf')

    @property
    def current(self):
        """Return the gesture currently held (None if none)."""
        return self._current

    def update(self, t, name):
        """
        Feed the gesture seen at time t (seconds); return a gesture name to fire, or None.

        name is a gesture name, or None/'OTHER' for no gesture. Call it on every
        frame, and also periodically with None while no frame arrives, so a
        hand that leaves the image counts as a release.
        """
        if name == 'OTHER':
            name = NO_GESTURE
        if name == self._current:
            self._last_seen = t
        elif self._current is not NO_GESTURE and t - self._last_seen < self.release_time_s:
            return None  # short interruption: keep holding the current gesture
        else:
            self._current, self._since, self._last_seen = name, t, t
            self._fired = False
        if (self._current is NO_GESTURE or self._fired
                or t - self._since < self.hold_time_s
                or t - self._last_event < self.cooldown_s):
            return None
        self._fired = True
        self._last_event = t
        return self._current
