"""Alerting: fires once when failure probability crosses the threshold.

Channels: JSON log file (always), webhook (ALERT_WEBHOOK_URL) and email (SMTP_*).
Two guards prevent alert storms from a noisy probability near the threshold:
  * hysteresis - a machine is re-armed only after its probability falls below
    threshold * clear_ratio (or after a failure / maintenance)
  * cooldown   - at least `alert_cooldown_hours` simulated hours between alerts per machine
"""
import json
import smtplib
import threading
import urllib.request
from collections import deque
from datetime import datetime, timezone
from email.message import EmailMessage
from itertools import count

from .config import Settings


class AlertManager:
    def __init__(self, cfg: Settings, max_history: int = 200):
        self.cfg = cfg
        self.history: deque = deque(maxlen=max_history)
        self._active: set = set()
        self._last_hour: dict = {}
        self._ids = count(1)
        self._lock = threading.Lock()

    # ---------------- decision logic ----------------

    def evaluate(self, machine_id: str, probability: float, readings: dict, hour: int = 0) -> dict | None:
        """Return a new alert if this reading triggers one, otherwise None."""
        with self._lock:
            if machine_id in self._active:
                if probability < self.cfg.alert_threshold * self.cfg.alert_clear_ratio:
                    self._active.discard(machine_id)
                return None
            if probability < self.cfg.alert_threshold:
                return None
            last = self._last_hour.get(machine_id)
            if last is not None and hour - last < self.cfg.alert_cooldown_hours:
                return None

            self._active.add(machine_id)
            self._last_hour[machine_id] = hour
            alert = {
                "id": next(self._ids),
                "machine_id": machine_id,
                "probability": round(probability, 3),
                "threshold": self.cfg.alert_threshold,
                "message": (f"{machine_id}: failure probability {probability:.0%} within 24h "
                            f"(threshold {self.cfg.alert_threshold:.0%})"),
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "readings": readings,
                "delivery": {},
            }
            self.history.appendleft(alert)
        threading.Thread(target=self._dispatch, args=(alert,), daemon=True).start()
        return alert

    def reset(self, machine_id: str) -> None:
        """Re-arm a machine after failure / maintenance."""
        with self._lock:
            self._active.discard(machine_id)
            self._last_hour.pop(machine_id, None)

    def recent(self, limit: int = 50) -> list:
        with self._lock:
            return list(self.history)[:limit]

    # ---------------- delivery ----------------

    def _dispatch(self, alert: dict) -> None:
        """Runs in a background thread so a slow webhook never blocks the stream."""
        self._write_log(alert)
        self._send_webhook(alert)
        self._send_email(alert)

    def _write_log(self, alert: dict) -> None:
        try:
            self.cfg.alert_log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cfg.alert_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(alert) + "\n")
            alert["delivery"]["log"] = "ok"
        except OSError as exc:
            alert["delivery"]["log"] = f"failed: {exc}"

    def _send_webhook(self, alert: dict) -> None:
        if not self.cfg.webhook_url:
            alert["delivery"]["webhook"] = "not configured"
            return
        try:
            body = json.dumps({"text": alert["message"], **alert}).encode()
            request = urllib.request.Request(
                self.cfg.webhook_url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=5) as response:
                alert["delivery"]["webhook"] = f"ok ({response.status})"
        except Exception as exc:  # network errors must never crash the pipeline
            alert["delivery"]["webhook"] = f"failed: {exc}"

    def _send_email(self, alert: dict) -> None:
        cfg = self.cfg
        if not (cfg.smtp_host and cfg.email_to):
            alert["delivery"]["email"] = "not configured"
            return
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[ALERT] {alert['machine_id']} likely to fail within 24h"
            msg["From"] = cfg.email_from or cfg.smtp_user
            msg["To"] = cfg.email_to
            msg.set_content(alert["message"] + "\n\nLatest readings:\n"
                            + "\n".join(f"  {k}: {v}" for k, v in alert["readings"].items()))
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as server:
                server.starttls()
                if cfg.smtp_user:
                    server.login(cfg.smtp_user, cfg.smtp_password)
                server.send_message(msg)
            alert["delivery"]["email"] = "ok"
        except Exception as exc:
            alert["delivery"]["email"] = f"failed: {exc}"
