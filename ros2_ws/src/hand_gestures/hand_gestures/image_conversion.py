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
sensor_msgs/Image -> NumPy RGB array, without cv_bridge (no ROS needed).

The system cv_bridge and cv2 are built against NumPy 1.x and cannot be imported
next to the NumPy 2.x that the controller's Pinocchio needs, so the few
encodings a camera driver can be asked for are decoded here.
"""

import numpy as np

SUPPORTED_ENCODINGS = ('rgb8', 'bgr8')


def image_to_rgb(width, height, encoding, step, data):
    """
    Return the image as a contiguous height x width x 3 uint8 RGB array.

    Arguments are the fields of a sensor_msgs/Image. Rows may be padded
    (step > 3 * width). Raise ValueError for an unsupported encoding or
    inconsistent sizes.
    """
    if encoding not in SUPPORTED_ENCODINGS:
        raise ValueError(f"Unsupported image encoding '{encoding}': "
                         f"configure the camera for {' or '.join(SUPPORTED_ENCODINGS)}.")
    row_bytes = width * 3
    if width <= 0 or height <= 0 or step < row_bytes:
        raise ValueError(f'Inconsistent image size: {width}x{height}, step {step}.')
    buf = np.frombuffer(data, dtype=np.uint8)
    if buf.size < step * height:
        raise ValueError(f'Image data has {buf.size} bytes, expected {step * height}.')
    rgb = buf[:step * height].reshape(height, step)[:, :row_bytes].reshape(height, width, 3)
    if encoding == 'bgr8':
        rgb = rgb[:, :, ::-1]
    return np.ascontiguousarray(rgb)
