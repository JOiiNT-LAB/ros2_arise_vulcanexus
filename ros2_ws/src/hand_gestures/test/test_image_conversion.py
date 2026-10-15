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

"""Tests for the Image -> RGB conversion (no ROS needed)."""

import array

from hand_gestures.image_conversion import image_to_rgb
import numpy as np
import pytest


def _pixels():
    # 2x2 image, values chosen so the channel order is visible.
    return np.array([[[1, 2, 3], [4, 5, 6]],
                     [[7, 8, 9], [10, 11, 12]]], dtype=np.uint8)


def test_rgb8_is_returned_as_is():
    rgb = image_to_rgb(2, 2, 'rgb8', 6, _pixels().tobytes())
    assert rgb.shape == (2, 2, 3) and rgb.flags['C_CONTIGUOUS']
    assert (rgb == _pixels()).all()


def test_bgr8_is_swapped_to_rgb():
    rgb = image_to_rgb(2, 2, 'bgr8', 6, _pixels().tobytes())
    assert (rgb == _pixels()[:, :, ::-1]).all()


def test_padded_rows_are_cropped():
    padded = np.zeros((2, 8), dtype=np.uint8)
    padded[:, :6] = _pixels().reshape(2, 6)
    padded[:, 6:] = 255  # padding bytes must not leak into the image
    rgb = image_to_rgb(2, 2, 'rgb8', 8, padded.tobytes())
    assert (rgb == _pixels()).all()


def test_accepts_array_data():
    data = array.array('B', _pixels().tobytes())  # what rclpy gives for uint8[]
    assert (image_to_rgb(2, 2, 'rgb8', 6, data) == _pixels()).all()


@pytest.mark.parametrize('width, height, encoding, step, size', [
    (2, 2, 'mono8', 2, 4),        # unsupported encoding
    (2, 2, 'yuv422_yuy2', 4, 8),
    (2, 2, 'rgb8', 5, 12),        # step shorter than a row
    (0, 2, 'rgb8', 0, 0),
    (2, 2, 'rgb8', 6, 11),        # data too short
])
def test_bad_images_are_refused(width, height, encoding, step, size):
    with pytest.raises(ValueError):
        image_to_rgb(width, height, encoding, step, bytes(size))
