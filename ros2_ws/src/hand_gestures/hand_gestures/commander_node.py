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
Gesture commander: hri_msgs/Gesture -> llm_app skill requests.

Debounces the per-frame gestures (gesture_filter), maps each gesture event to
its intents with arm-and-confirm for risky ones (command_mapping), and sends
the intents one by one as JSON goals to the /skill/llm_app action, which
dispatches them to the controller services like typed or spoken commands. One
command at a time: gestures shown while a command runs are ignored.

It can also listen directly to Sunrise (ARISE FSTP experiment): with
sunrise_gesture_topic / sunrise_speech_topic set, the sunrise_msgs that Sunrise
publishes are translated to gesture names (sunrise_events) and go through the same
mapping and arm-and-confirm, without the debounce (they are already discrete).
"""

import json
import os
import time

from ament_index_python.packages import get_package_share_directory
from hri_msgs.msg import Gesture
from llm_app_skill_msgs.action import LlmApp
import rclpy
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data, QoSProfile, ReliabilityPolicy
from std_msgs.msg import Bool, String
from std_skills.msg import Meta, Result as SkillResult

from hand_gestures import gesture_labels, sunrise_events
from hand_gestures.command_mapping import CommandMapper, load_mapping, resolve_intent
from hand_gestures.gesture_filter import GestureFilter

try:  # Sunrise's messages, built from its repository; only needed for the Sunrise input
    from sunrise_msgs.msg import Gesture as SunriseGesture, Transcription as SunriseTranscription
except ImportError:
    SunriseGesture = SunriseTranscription = None


class GestureCommander(Node):

    def __init__(self):
        super().__init__('gesture_commander')
        default_mapping = os.path.join(
            get_package_share_directory('hand_gestures'), 'config', 'gesture_mapping.yaml')
        self.declare_parameter('gesture_topic', '/humans/bodies/operator/gesture')
        # Sunrise input (empty: off), e.g. /human/body/person1/gesture
        self.declare_parameter('sunrise_gesture_topic', '')
        self.declare_parameter('sunrise_speech_topic', '')
        self.declare_parameter('mapping_file', default_mapping)
        self.declare_parameter('skill_action', '/skill/llm_app')
        self.declare_parameter('hold_time_s', 0.6)
        self.declare_parameter('release_time_s', 0.3)
        self.declare_parameter('cooldown_s', 1.0)
        self.declare_parameter('stale_after_s', 0.3)
        self.declare_parameter('busy_timeout_s', 660.0)  # > execute_tasks' 600 s
        self.declare_parameter('dry_run', False)

        mapping_file = self.get_parameter('mapping_file').value
        self._mapper = CommandMapper(load_mapping(mapping_file))
        self._filter = GestureFilter(
            hold_time_s=float(self.get_parameter('hold_time_s').value),
            release_time_s=float(self.get_parameter('release_time_s').value),
            cooldown_s=float(self.get_parameter('cooldown_s').value))
        self._stale_after_s = float(self.get_parameter('stale_after_s').value)
        self._busy_timeout_s = float(self.get_parameter('busy_timeout_s').value)
        self._dry_run = bool(self.get_parameter('dry_run').value)
        gesture_topic = self.get_parameter('gesture_topic').value
        sunrise_gesture_topic = self.get_parameter('sunrise_gesture_topic').value
        sunrise_speech_topic = self.get_parameter('sunrise_speech_topic').value
        skill_action = self.get_parameter('skill_action').value

        self._last_gesture_t = float('-inf')
        self._teach_mode_active = False
        self._queue = []
        self._sequence = 0  # tells late answers of an abandoned command apart
        self._busy_since = None
        self._busy_label = ''
        self._last_result = ''
        self._state = None

        self._client = ActionClient(self, LlmApp, skill_action)
        self._state_pub = self.create_publisher(
            String, '~/state',
            QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL))
        if gesture_topic:
            self.create_subscription(Gesture, gesture_topic, self._on_gesture, 10)
        if (sunrise_gesture_topic or sunrise_speech_topic) and SunriseGesture is None:
            raise RuntimeError('sunrise_msgs is not installed: build it from the Sunrise '
                               'repository (see the Dockerfile) to use the Sunrise input.')
        sensor_qos = qos_profile_sensor_data  # what Sunrise publishes with
        if sunrise_gesture_topic:
            self.create_subscription(SunriseGesture, sunrise_gesture_topic,
                                     self._on_sunrise_gesture, sensor_qos)
        if sunrise_speech_topic:
            self.create_subscription(SunriseTranscription, sunrise_speech_topic,
                                     self._on_sunrise_speech, sensor_qos)
        inputs = [t for t in (gesture_topic, sunrise_gesture_topic, sunrise_speech_topic) if t]
        self.create_subscription(
            Bool, '/teach_mode', self._on_teach_mode,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.create_timer(0.1, self._on_timer)
        self._publish_state('idle')
        mapping = self._mapper.mapping
        self.get_logger().info(
            f'Gesture commander on {" + ".join(inputs)}'
            f' -> {skill_action}'
            f'{" (DRY RUN: nothing is sent)" if self._dry_run else ""}. Mapping {mapping_file}: '
            + ', '.join(f'{g} = {c.description}{" (confirm)" if c.confirm else ""}'
                        for g, c in mapping.commands.items())
            + f'; confirm with {mapping.confirm_gesture}, cancel with {mapping.cancel_gesture}.')

    # ------------------------------------------------------------------
    # Inputs
    # ------------------------------------------------------------------

    def _on_teach_mode(self, msg):
        self._teach_mode_active = msg.data

    def _on_gesture(self, msg):
        now = time.monotonic()
        self._last_gesture_t = now
        self._handle_event(self._filter.update(now, gesture_labels.from_hri(msg.gesture)), now)

    def _on_sunrise_gesture(self, msg):
        self._handle_event(sunrise_events.gesture_event(msg.type, msg.payload), time.monotonic())

    def _on_sunrise_speech(self, msg):
        self._handle_event(
            sunrise_events.speech_event(msg.transcription, msg.path, msg.timeout),
            time.monotonic())

    def _on_timer(self):
        now = time.monotonic()
        if now - self._last_gesture_t > self._stale_after_s:
            self._handle_event(self._filter.update(now, None), now)  # hand gone
        expired = self._mapper.tick(now)
        if expired:
            self._report(expired.message)
        if self._busy_since is not None and now - self._busy_since > self._busy_timeout_s:
            self._finish(False, f'no answer from the skill after {self._busy_timeout_s:.0f} s')
        self._refresh_state(now)

    def _handle_event(self, gesture, now):
        if gesture is None:
            return
        if self._busy_since is not None:
            self.get_logger().info(f'{gesture} ignored: still running "{self._busy_label}".')
            return
        decision = self._mapper.on_gesture(gesture, now)
        self.get_logger().info(f'{gesture}: {decision.message}')
        if decision.action == 'run':
            self._start(decision.description, decision.intents)
        elif decision.action in ('cancelled', 'expired'):
            self._publish_state(decision.message)  # already logged above
        self._refresh_state(now)

    # ------------------------------------------------------------------
    # Sending the intents to the skill, one goal at a time
    # ------------------------------------------------------------------

    def _start(self, label, intents):
        self._sequence += 1
        self._busy_since = time.monotonic()
        self._busy_label = label
        self._queue = list(intents)
        self._last_result = ''
        self._send_next()

    def _send_next(self):
        if self._busy_since is None:
            return  # finished meanwhile (timeout)
        if not self._queue:
            self._finish(True, self._last_result or 'done')
            return
        intent = resolve_intent(self._queue.pop(0), self._teach_mode_active)
        skill_data = json.dumps(intent)
        if self._dry_run:
            self.get_logger().info(f'[dry run] would send: {skill_data}')
            self._last_result = 'dry run'
            self._send_next()
            return
        if not self._client.server_is_ready():
            self._finish(False, 'llm_app skill not available (is llm_app running?)')
            return
        goal = LlmApp.Goal(skill_data=skill_data)
        goal.meta = Meta(caller=self.get_name(), priority=Meta.NORMAL_PRIORITY)
        self.get_logger().info(f'Sending: {skill_data}')
        sequence = self._sequence
        self._client.send_goal_async(goal).add_done_callback(
            lambda future: self._on_goal_response(future, sequence))

    def _on_goal_response(self, future, sequence):
        if sequence != self._sequence or self._busy_since is None:
            return  # the command was abandoned (busy timeout)
        handle = future.result()
        if not handle.accepted:
            self._finish(False, 'goal rejected by the skill (not active yet?)')
            return
        handle.get_result_async().add_done_callback(
            lambda result_future: self._on_result(result_future, sequence))

    def _on_result(self, future, sequence):
        if sequence != self._sequence or self._busy_since is None:
            return  # the command was abandoned (busy timeout)
        result = future.result().result
        if result.result.error_code != SkillResult.ROS_ENOERR:
            self._finish(False, result.value)
            return
        self._last_result = result.value
        self._send_next()

    def _finish(self, ok, message):
        if self._busy_since is None:
            return
        label = self._busy_label
        self._busy_since = None
        self._queue = []
        self._report(f'{"done" if ok else "FAILED"}: {label} -> {message}', error=not ok)
        self._refresh_state(time.monotonic())

    # ------------------------------------------------------------------
    # Operator feedback on ~/state
    # ------------------------------------------------------------------

    def _report(self, text, error=False):
        # Two separate calls: rclpy refuses to log from one call site at two severities.
        if error:
            self.get_logger().warn(text)
        else:
            self.get_logger().info(text)
        self._publish_state(text)

    def _refresh_state(self, now):
        """Publish busy/armed while they last; when idle the last report stays visible."""
        if self._busy_since is not None:
            state = f'busy: {self._busy_label}'
        elif self._mapper.armed is not None:
            state = (f'armed: {self._mapper.armed.description} - '
                     f'{self._mapper.mapping.confirm_gesture} to confirm '
                     f'({self._mapper.time_left(now):.0f} s)')
        else:
            return
        if state != self._state:
            self._publish_state(state)

    def _publish_state(self, text):
        self._state = text
        self._state_pub.publish(String(data=text))


def main(args=None):
    rclpy.init(args=args)
    node = GestureCommander()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        try:
            node.destroy_node()
            rclpy.try_shutdown()
        except KeyboardInterrupt:
            pass  # second Ctrl-C: the terminal and ros2 launch both send SIGINT


if __name__ == '__main__':
    main()
