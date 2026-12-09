"""Simulated sensor stream for industrial machines.

Each machine wears out over a random lifetime. As wear grows, five sensor metrics
degrade. The generator also injects realistic data problems:
  * missing readings (random dropouts)
  * slow sensor drift on the temperature probe
  * Gaussian measurement noise
"""
from datetime import datetime, timezone

import numpy as np

SENSORS = ["temperature", "vibration", "pressure", "rpm", "current"]
HORIZON_HOURS = 24  # failure prediction window


class MachineSimulator:
    """Produces one reading per call to step(); one step equals one simulated hour."""

    def __init__(self, machine_id: str, seed: int | None = None,
                 missing_rate: float = 0.03, drift_per_hour: float = 0.002):
        self.machine_id = machine_id
        self.rng = np.random.default_rng(seed)
        self.missing_rate = missing_rate
        self.drift_per_hour = drift_per_hour
        self.hour = 0
        self._start_new_cycle()

    def _start_new_cycle(self) -> None:
        self.lifetime = int(self.rng.integers(100, 251))
        self.age = 0
        self._needs_reset = False

    def accelerate_wear(self, fraction: float = 0.85) -> None:
        """Demo helper: push the machine close to failure."""
        self.age = max(self.age, int(self.lifetime * fraction))

    def step(self) -> dict:
        if self._needs_reset:
            self._start_new_cycle()
        self.age += 1
        self.hour += 1

        wear = min(self.age / self.lifetime, 1.0)
        degradation = wear ** 2
        noise = self.rng.normal
        drift = self.drift_per_hour * self.hour

        values = {
            "temperature": 65 + 30 * degradation + drift + noise(0, 1.2),
            "vibration":   2.0 + 6.0 * degradation + noise(0, 0.25),
            "pressure":    100 - 25 * degradation + noise(0, 1.5),
            "rpm":         1500 - 220 * degradation + noise(0, 12),
            "current":     10 + 6 * degradation + noise(0, 0.4),
        }
        for sensor in SENSORS:
            if self.rng.random() < self.missing_rate:
                values[sensor] = None  # sensor dropout
            else:
                values[sensor] = round(float(values[sensor]), 3)

        failed = self.age >= self.lifetime
        self._needs_reset = failed  # maintenance happens before the next reading
        return {
            "machine_id": self.machine_id,
            "hour": self.hour,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **values,
            "failed": failed,
            # ground truth, used only to label training data; never given to the model
            "hours_to_failure": self.lifetime - self.age,
        }
