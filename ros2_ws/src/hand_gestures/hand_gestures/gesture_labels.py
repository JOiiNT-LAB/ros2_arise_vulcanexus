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
Gesture names shared by the detector and the commander (no ROS needed).

Gestures travel as hri_msgs/Gesture (ros4hri); inside this package they are
named by the hri_msgs constant names ('THUMB_UP', ...), which is also what the
mapping file uses. The seven MediaPipe canned gestures match the ros4hri
constants 7-13 one to one.
"""

# hri_msgs/Gesture constants, duplicated so this module needs no ROS;
# test_gesture_labels checks them against hri_msgs.
HRI_GESTURES = {
    'OTHER': 0,
    'HANDS_ON_FACE': 1,
    'ARMS_CROSSED': 2,
    'LEFT_HAND_RAISED': 3,
    'RIGHT_HAND_RAISED': 4,
    'BOTH_HANDS_RAISED': 5,
    'WAVING': 6,
    'CLOSED_FIST': 7,
    'OPEN_PALM': 8,
    'POINTING_UP': 9,
    'THUMB_DOWN': 10,
    'THUMB_UP': 11,
    'VICTORY': 12,
    'LOVE': 13,
}
HRI_HANDEDNESS = {'INDEPENDENT': 0, 'RIGHT': 1, 'LEFT': 2}

_MEDIAPIPE_TO_HRI = {
    'Closed_Fist': 'CLOSED_FIST',
    'Open_Palm': 'OPEN_PALM',
    'Pointing_Up': 'POINTING_UP',
    'Thumb_Down': 'THUMB_DOWN',
    'Thumb_Up': 'THUMB_UP',
    'Victory': 'VICTORY',
    'ILoveYou': 'LOVE',
}
_NAMES_BY_VALUE = {value: name for name, value in HRI_GESTURES.items()}


def from_mediapipe(category_name, score, min_score):
    """Return the gesture name for a MediaPipe category, 'OTHER' if unknown or weak."""
    if score < min_score:
        return 'OTHER'
    return _MEDIAPIPE_TO_HRI.get(category_name, 'OTHER')


def handedness_from_mediapipe(label, image_is_mirrored):
    """
    Return the hri_msgs handedness value for a MediaPipe 'Left'/'Right' label.

    MediaPipe labels hands as if the image were mirrored (selfie view), so on a
    camera image that is not mirrored the label is swapped.
    """
    if label not in ('Left', 'Right'):
        return HRI_HANDEDNESS['INDEPENDENT']
    if not image_is_mirrored:
        label = 'Right' if label == 'Left' else 'Left'
    return HRI_HANDEDNESS['LEFT' if label == 'Left' else 'RIGHT']


def to_hri(name):
    """Return the hri_msgs/Gesture value of a gesture name."""
    return HRI_GESTURES[name]


def from_hri(value):
    """Return the gesture name of an hri_msgs/Gesture value ('OTHER' if unknown)."""
    return _NAMES_BY_VALUE.get(value, 'OTHER')
