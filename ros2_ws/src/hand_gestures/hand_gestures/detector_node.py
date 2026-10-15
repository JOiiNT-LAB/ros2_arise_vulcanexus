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
Hand gesture detector: camera image -> ros4hri hri_msgs/Gesture.

Runs the MediaPipe Gesture Recognizer (canned model: closed fist, open palm,
pointing up, thumb down/up, victory, "I love you") on an image topic and
publishes, for every processed frame with a hand, the gesture on
/humans/bodies/<body_id>/gesture, plus /humans/bodies/tracked. It only
reports what it sees: turning gestures into commands is gesture_commander's job.
"""

import os
import time

from hri_msgs.msg import Gesture, IdsList
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from hand_gestures import gesture_labels
from hand_gestures.image_conversion import image_to_rgb

# MediaPipe hand skeleton, for the debug image.
_HAND_CONNECTIONS = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
                     (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
                     (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17))


class HandGestureDetector(Node):

    def __init__(self):
        super().__init__('hand_gesture_detector')
        self.declare_parameter('image_topic', '/gesture_camera/image_raw')
        self.declare_parameter('model_path', '/opt/mediapipe/gesture_recognizer.task')
        self.declare_parameter('max_rate_hz', 15.0)
        self.declare_parameter('min_score', 0.7)
        self.declare_parameter('min_hand_confidence', 0.5)
        self.declare_parameter('body_id', 'operator')
        self.declare_parameter('image_is_mirrored', False)
        self.declare_parameter('publish_debug_image', False)

        image_topic = self.get_parameter('image_topic').value
        model_path = self.get_parameter('model_path').value
        self._min_period = 1.0 / max(float(self.get_parameter('max_rate_hz').value), 0.1)
        self._min_score = float(self.get_parameter('min_score').value)
        self._body_id = self.get_parameter('body_id').value
        self._mirrored = bool(self.get_parameter('image_is_mirrored').value)
        self._debug = bool(self.get_parameter('publish_debug_image').value)
        hand_confidence = float(self.get_parameter('min_hand_confidence').value)

        if not os.path.isfile(model_path):
            raise FileNotFoundError(
                f'Gesture model not found: {model_path}. It is downloaded into the image '
                'by the Dockerfile; set model_path if it lives elsewhere.')
        options = vision.GestureRecognizerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=hand_confidence,
            min_hand_presence_confidence=hand_confidence,
            min_tracking_confidence=hand_confidence,
        )
        self._recognizer = vision.GestureRecognizer.create_from_options(options)
        self._t0 = time.monotonic()
        self._last_processed = float('-inf')
        self._last_timestamp_ms = -1
        self._last_error = ''

        self._gesture_pub = self.create_publisher(
            Gesture, f'/humans/bodies/{self._body_id}/gesture', 10)
        self._tracked_pub = self.create_publisher(IdsList, '/humans/bodies/tracked', 10)
        self._debug_pub = (self.create_publisher(Image, '~/debug_image', 1)
                           if self._debug else None)
        self.create_subscription(Image, image_topic, self._on_image, qos_profile_sensor_data)
        self.get_logger().info(
            f'Hand gesture detector on {image_topic} -> '
            f'/humans/bodies/{self._body_id}/gesture (model {model_path})')

    def _on_image(self, msg):
        now = time.monotonic()
        if now - self._last_processed < self._min_period:
            return
        self._last_processed = now
        try:
            rgb = image_to_rgb(msg.width, msg.height, msg.encoding, msg.step, msg.data)
        except ValueError as e:
            if str(e) != self._last_error:  # log each distinct problem once
                self._last_error = str(e)
                self.get_logger().error(str(e))
            return

        # VIDEO mode needs strictly increasing timestamps.
        timestamp_ms = max(int((now - self._t0) * 1000), self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms
        result = self._recognizer.recognize_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp_ms)

        hand_seen = bool(result.hand_landmarks)
        tracked = IdsList(header=msg.header, ids=[self._body_id] if hand_seen else [])
        self._tracked_pub.publish(tracked)
        name = 'OTHER'
        if hand_seen:
            if result.gestures and result.gestures[0]:
                top = result.gestures[0][0]
                name = gesture_labels.from_mediapipe(
                    top.category_name, top.score, self._min_score)
            handedness = gesture_labels.HRI_HANDEDNESS['INDEPENDENT']
            if result.handedness and result.handedness[0]:
                handedness = gesture_labels.handedness_from_mediapipe(
                    result.handedness[0][0].category_name, self._mirrored)
            self._gesture_pub.publish(Gesture(
                header=msg.header, gesture=gesture_labels.to_hri(name),
                handedness=handedness))
        if self._debug_pub is not None:
            self._publish_debug(msg, rgb, result, name)

    def _publish_debug(self, msg, rgb, result, name):
        import cv2  # pip opencv (pulled in by mediapipe), only needed for this image
        img = rgb.copy()
        h, w = img.shape[:2]
        for landmarks in result.hand_landmarks:
            points = [(int(p.x * w), int(p.y * h)) for p in landmarks]
            for a, b in _HAND_CONNECTIONS:
                cv2.line(img, points[a], points[b], (0, 200, 0), 2)
            for p in points:
                cv2.circle(img, p, 4, (255, 0, 0), -1)
        cv2.putText(img, name, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 0), 2)
        out = Image(header=msg.header, height=h, width=w, encoding='rgb8',
                    is_bigendian=0, step=w * 3)
        out.data = img.tobytes()
        self._debug_pub.publish(out)

    def destroy_node(self):
        self._recognizer.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = HandGestureDetector()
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
