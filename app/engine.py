"""Streaming engine.

    producer thread  --(queue = "sensor-readings" topic)-->  consumer thread
    (simulated sensors)                                      (features -> model -> alerts -> state)

The queue stands in for a Kafka topic. To use real Kafka, replace `queue.put/get`
with a KafkaProducer/KafkaConsumer; nothing else in the pipeline changes.
"""
import queue
import threading
import time
from collections import deque

import joblib

from .alerts import AlertManager
from .config import Settings
from .features import FeatureWindow
from .simulator import SENSORS, MachineSimulator

WARNING_LEVEL = 0.4
HISTORY_LENGTH = 90


class MonitoringEngine:
    def __init__(self, cfg: Settings, alerts: AlertManager):
        self.cfg = cfg
        self.alerts = alerts
        self.model = joblib.load(cfg.model_path)
        self.sims = {f"M{i + 1:02d}": MachineSimulator(f"M{i + 1:02d}", seed=i + 1)
                     for i in range(cfg.num_machines)}
        self.windows = {mid: FeatureWindow() for mid in self.sims}
        self.state = {mid: self._empty_state(mid) for mid in self.sims}
        self.topic: queue.Queue = queue.Queue(maxsize=1000)
        self.tick = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()

    @staticmethod
    def _empty_state(machine_id: str) -> dict:
        return {"machine_id": machine_id, "status": "STARTING", "probability": 0.0,
                "readings": {}, "missing_total": 0, "hour": 0,
                "history": deque(maxlen=HISTORY_LENGTH)}

    # ---------------- lifecycle ----------------

    def start(self) -> None:
        threading.Thread(target=self._produce, name="producer", daemon=True).start()
        threading.Thread(target=self._consume, name="consumer", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    # ---------------- stream ----------------

    def _produce(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            for sim in self.sims.values():
                self.topic.put(sim.step())
            self.tick += 1
            time.sleep(max(0.0, self.cfg.tick_seconds - (time.monotonic() - started)))

    def _consume(self) -> None:
        while not self._stop.is_set():
            try:
                reading = self.topic.get(timeout=1)
            except queue.Empty:
                continue
            self.process(reading)

    def process(self, reading: dict) -> None:
        """Handle one sensor reading: features -> prediction -> alert -> state update."""
        machine_id = reading["machine_id"]
        features = self.windows[machine_id].push(reading)
        probability = float(self.model.predict_proba(features.reshape(1, -1))[0, 1])

        sensor_values = {s: reading[s] for s in SENSORS}
        missing = sum(v is None for v in sensor_values.values())

        if reading["failed"]:
            status, probability = "FAILED", 1.0
            self.alerts.reset(machine_id)
            self.windows[machine_id] = FeatureWindow()   # fresh component after repair
        else:
            self.alerts.evaluate(machine_id, probability, sensor_values, reading["hour"])
            if probability >= self.cfg.alert_threshold:
                status = "ALERT"
            elif probability >= WARNING_LEVEL:
                status = "WARNING"
            else:
                status = "HEALTHY"

        with self._lock:
            entry = self.state[machine_id]
            entry.update(status=status, probability=round(probability, 4),
                         readings=sensor_values, hour=reading["hour"],
                         timestamp=reading["timestamp"])
            entry["missing_total"] += missing
            entry["history"].append(round(probability, 4))

    # ---------------- API helpers ----------------

    def snapshot(self) -> dict:
        with self._lock:
            machines = [{**m, "history": list(m["history"])} for m in self.state.values()]
        return {
            "tick": self.tick,
            "threshold": self.cfg.alert_threshold,
            "sensors": SENSORS,
            "machines": machines,
            "summary": {
                "total": len(machines),
                "alerts": sum(m["status"] == "ALERT" for m in machines),
                "warnings": sum(m["status"] == "WARNING" for m in machines),
                "failed": sum(m["status"] == "FAILED" for m in machines),
            },
        }

    def inject_fault(self, machine_id: str) -> bool:
        sim = self.sims.get(machine_id)
        if sim is None:
            return False
        sim.accelerate_wear()
        return True
