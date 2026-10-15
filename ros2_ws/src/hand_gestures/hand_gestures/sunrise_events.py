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
Sunrise (ARISE FSTP experiment) messages -> gesture names of the mapping (no ROS needed).

The commander subscribes directly to the topics Sunrise publishes (sunrise_msgs, built
unmodified from the Sunrise repository) and translates each message here:

  Gesture HAND  "pull"                 -> sunrise:pull
  Gesture TOUCH "SINGLE_TAP"           -> sunrise:touch:SINGLE_TAP
  Transcription path [run, job, one]   -> sunrise:voice:run_job_one   (final phrases only)
"""

HAND = 0   # sunrise_msgs/Gesture.HAND
TOUCH = 1  # sunrise_msgs/Gesture.TOUCH


def gesture_event(gesture_type, payload):
    """Return the event name of a sunrise_msgs/Gesture, or None if it carries nothing."""
    payload = payload.strip()
    if not payload:
        return None
    if gesture_type == TOUCH:
        return f'sunrise:touch:{payload}'
    return f'sunrise:{payload}'


def speech_event(transcription, path, timeout):
    """Return the event name of a final sunrise_msgs/Transcription, or None."""
    if timeout or not transcription.strip():
        return None  # partial text, or no phrase recognized
    words = [w.strip().lower() for w in (list(path) or transcription.split()) if w.strip()]
    return 'sunrise:voice:' + '_'.join(words) if words else None
