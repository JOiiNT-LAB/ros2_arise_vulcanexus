"""
Sunrise -> ARISE demo adapter (runs in the Sunrise Jazzy container).

Listens to the events Sunrise publishes (sunrise_msgs, unchanged) and republishes
each one as a name on /sunrise/events (std_msgs/String), which this project's
gesture_commander maps to robot commands (hand_gestures/config/sunrise_mapping.yaml):

  Gesture HAND  "twist"                -> sunrise:twist
  Gesture TOUCH "SINGLE_TAP"           -> sunrise:touch:SINGLE_TAP
  Transcription path [run, job, one]   -> sunrise:voice:run_job_one   (final phrases only)

std_msgs/String is identical in Jazzy and Humble, so only standard types cross
the distribution boundary.
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import String
from sunrise_msgs.msg import Gesture, Transcription


class SunriseAdapter(Node):

    def __init__(self):
        super().__init__('sunrise_adapter')
        self._pub = self.create_publisher(String, '/sunrise/events', 10)
        self.create_subscription(Gesture, '/human/body/person1/gesture',
                                 self._on_gesture, qos_profile_sensor_data)
        self.create_subscription(Transcription, '/human/voices/person1/livespeech',
                                 self._on_speech, qos_profile_sensor_data)
        self.get_logger().info('Sunrise adapter: sunrise_msgs -> /sunrise/events')

    def _on_gesture(self, msg):
        payload = msg.payload.strip()
        if not payload:
            return
        prefix = 'sunrise:touch:' if msg.type == Gesture.TOUCH else 'sunrise:'
        self._send(prefix + payload)

    def _on_speech(self, msg):
        if msg.timeout or not msg.transcription.strip():
            return  # partial text or no phrase recognized
        words = list(msg.path) or msg.transcription.split()
        self._send('sunrise:voice:' + '_'.join(w.strip().lower() for w in words if w.strip()))

    def _send(self, name):
        self.get_logger().info(f'-> {name}')
        self._pub.publish(String(data=name))


def main():
    rclpy.init()
    rclpy.spin(SunriseAdapter())


if __name__ == '__main__':
    main()
