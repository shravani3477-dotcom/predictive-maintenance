"""Feature engineering shared by training and live serving.

Using ONE implementation for both guarantees there is no train/serve skew.
Per sensor we build: latest value, rolling mean, rolling std and change across the window.
The change and std features are relative, so they stay informative under slow sensor drift.
"""
import warnings
from collections import deque

import numpy as np

from .simulator import SENSORS

WINDOW = 6
FEATURE_NAMES = (
    [f"{s}_value" for s in SENSORS]
    + [f"{s}_mean" for s in SENSORS]
    + [f"{s}_std" for s in SENSORS]
    + [f"{s}_delta" for s in SENSORS]
)


class FeatureWindow:
    """Keeps the last WINDOW readings of one machine and turns them into a feature vector."""

    def __init__(self, size: int = WINDOW):
        self._buffer: deque = deque(maxlen=size)
        self._last_known = [np.nan] * len(SENSORS)

    def push(self, reading: dict) -> np.ndarray:
        row = []
        for i, sensor in enumerate(SENSORS):
            value = reading.get(sensor)
            if value is None or value != value:      # missing -> forward fill
                value = self._last_known[i]
            self._last_known[i] = value
            row.append(value)
        self._buffer.append(row)

        window = np.array(self._buffer, dtype=float)
        with warnings.catch_warnings():              # all-NaN column at start-up is expected
            warnings.simplefilter("ignore", RuntimeWarning)
            mean = np.nanmean(window, axis=0)
            std = np.nanstd(window, axis=0)
        delta = window[-1] - window[0]
        return np.concatenate([window[-1], mean, std, delta])
