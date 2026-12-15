"""Tests for the speech threshold calibration (pure Python, no ROS needed)."""

import pytest

from llm_app.voice_calibration import threshold_from_noise


@pytest.mark.parametrize('levels, expected', [
    ([200.0, 400.0], 900.0),   # 3 x mean(300)
    ([10.0, 20.0], 100.0),     # quiet room: the floor
    ([], 100.0),               # nothing measured: the floor
])
def test_threshold_from_noise(levels, expected):
    assert threshold_from_noise(levels, 3.0, 100.0) == expected
