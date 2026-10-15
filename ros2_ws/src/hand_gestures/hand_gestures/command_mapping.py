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
Gesture -> llm_app intents, with arm-and-confirm for risky commands (no ROS needed).

The mapping file names, for each gesture, the intents to send to the llm_app
skill (in order; the sequence stops at the first failure). A gesture marked
confirm: true only arms its intents: they run if the confirm gesture follows
within confirm_window_s, and the cancel gesture (or any other gesture, or the
window expiring) drops them. Intents that move the arm on their own or delete
data (REQUIRES_CONFIRM) are refused at load time unless they need confirmation.
"""

from dataclasses import dataclass, field

import yaml

KNOWN_INTENTS = ('save_pose', 'save_gripper', 'gripper', 'clear_poses', 'execute_tasks',
                 'relock_marker', 'system_status', 'teach_mode')
REQUIRES_CONFIRM = ('execute_tasks', 'clear_poses', 'teach_mode')
TOGGLE = 'toggle'


@dataclass
class GestureCommand:
    gesture: str
    intents: list
    confirm: bool = False
    description: str = ''


@dataclass
class Mapping:
    commands: dict
    confirm_gesture: str = 'LOVE'
    cancel_gesture: str = 'OPEN_PALM'
    confirm_window_s: float = 3.0


@dataclass
class Decision:
    """What the commander must do after a gesture or a tick."""

    action: str  # 'run', 'armed', 'cancelled', 'expired' or 'ignored'
    message: str
    intents: list = field(default_factory=list)
    description: str = ''  # of the command to run


def load_mapping(path):
    """Read and validate a mapping YAML file; raise ValueError if it is invalid."""
    with open(path) as f:
        return parse_mapping(yaml.safe_load(f))


def parse_mapping(data):
    """Validate a mapping dict (the YAML content); raise ValueError if it is invalid."""
    if not isinstance(data, dict):
        raise ValueError('The mapping must be a dictionary.')
    unknown = set(data) - {'gestures', 'confirm_gesture', 'cancel_gesture', 'confirm_window_s'}
    if unknown:
        raise ValueError(f'Unknown mapping keys: {sorted(unknown)}.')
    confirm_gesture = data.get('confirm_gesture', 'LOVE')
    cancel_gesture = data.get('cancel_gesture', 'OPEN_PALM')
    for key, value in (('confirm_gesture', confirm_gesture), ('cancel_gesture', cancel_gesture)):
        if not isinstance(value, str) or not value:
            raise ValueError(f'{key} must be a gesture name.')
    if confirm_gesture == cancel_gesture:
        raise ValueError('confirm_gesture and cancel_gesture must differ.')
    window = data.get('confirm_window_s', 3.0)
    if isinstance(window, bool) or not isinstance(window, (int, float)) or window <= 0:
        raise ValueError('confirm_window_s must be a positive number.')

    gestures = data.get('gestures')
    if not isinstance(gestures, dict) or not gestures:
        raise ValueError('gestures must map at least one gesture name to its command.')
    commands = {}
    for gesture, entry in gestures.items():
        if gesture in (confirm_gesture, cancel_gesture):
            raise ValueError(
                f"{gesture} is the confirm or cancel gesture: it can't run a command.")
        commands[gesture] = _parse_command(gesture, entry)
    return Mapping(commands, confirm_gesture, cancel_gesture, float(window))


def _parse_command(gesture, entry):
    if not isinstance(entry, dict):
        raise ValueError(f'{gesture}: the command must be a dictionary.')
    unknown = set(entry) - {'intents', 'confirm', 'description'}
    if unknown:
        raise ValueError(f'{gesture}: unknown keys {sorted(unknown)}.')
    confirm = entry.get('confirm', False)
    if not isinstance(confirm, bool):
        raise ValueError(f'{gesture}: confirm must be true or false.')
    intents = entry.get('intents')
    if not isinstance(intents, list) or not intents:
        raise ValueError(f'{gesture}: intents must be a non-empty list.')
    for intent in intents:
        if not isinstance(intent, dict) or intent.get('intent') not in KNOWN_INTENTS:
            raise ValueError(f'{gesture}: every intent needs "intent" in {list(KNOWN_INTENTS)}.')
        if intent['intent'] in REQUIRES_CONFIRM and not confirm:
            raise ValueError(f"{gesture}: '{intent['intent']}' needs confirm: true.")
        if intent['intent'] == 'teach_mode' and intent.get('enable') not in (True, False, TOGGLE):
            raise ValueError(f'{gesture}: teach_mode needs enable: true, false or {TOGGLE}.')
    description = entry.get('description') or ', '.join(i['intent'] for i in intents)
    return GestureCommand(gesture, intents, confirm, str(description))


def resolve_intent(intent, teach_mode_active):
    """Return the intent to send, with teach_mode enable: toggle made explicit."""
    if intent.get('intent') == 'teach_mode' and intent.get('enable') == TOGGLE:
        return {**intent, 'enable': not teach_mode_active}
    return dict(intent)


class CommandMapper:
    """Arm-and-confirm state machine; times are seconds on any monotonic clock."""

    def __init__(self, mapping):
        self.mapping = mapping
        self._armed = None
        self._armed_at = 0.0

    @property
    def armed(self):
        """Return the armed GestureCommand, or None."""
        return self._armed

    def time_left(self, t):
        """Seconds left to confirm the armed command (0 if nothing is armed)."""
        if self._armed is None:
            return 0.0
        return max(0.0, self.mapping.confirm_window_s - (t - self._armed_at))

    def tick(self, t):
        """Expire the armed command when its window is over."""
        if self._armed is not None and t - self._armed_at > self.mapping.confirm_window_s:
            expired, self._armed = self._armed, None
            return Decision('expired', f'Not confirmed in time: {expired.description}.')
        return None

    def on_gesture(self, name, t):
        """Return the Decision for a gesture event."""
        expired = self.tick(t)
        if name == self.mapping.confirm_gesture:
            if self._armed is None:
                return expired or Decision('ignored', 'Nothing to confirm.')
            command, self._armed = self._armed, None
            return Decision('run', f'Confirmed: {command.description}.', command.intents,
                            command.description)
        if name == self.mapping.cancel_gesture:
            if self._armed is None:
                return expired or Decision('ignored', 'Nothing to cancel.')
            command, self._armed = self._armed, None
            return Decision('cancelled', f'Cancelled: {command.description}.')

        # Any other gesture drops what was armed: arming lasts until the next gesture.
        self._armed = None
        command = self.mapping.commands.get(name)
        if command is None:
            return Decision('ignored', f'No command for {name}.')
        if command.confirm:
            self._armed, self._armed_at = command, t
            return Decision('armed', f'Armed: {command.description}. Confirm with '
                                     f'{self.mapping.confirm_gesture} within '
                                     f'{self.mapping.confirm_window_s:.0f} s.')
        return Decision('run', command.description, command.intents, command.description)
