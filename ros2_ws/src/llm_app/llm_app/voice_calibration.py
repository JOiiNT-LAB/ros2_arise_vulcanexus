"""Speech threshold from the background noise measured at startup (pure Python, no ROS)."""


def threshold_from_noise(levels, factor: float, floor: float) -> float:
    """
    Return the RMS above which a chunk counts as speech.

    levels are the RMS of chunks recorded while nobody speaks. The threshold is `factor`
    times their mean, never below `floor` (a silent room must not make every breath speech).
    """
    if not levels:
        return floor
    return max(floor, factor * sum(levels) / len(levels))
