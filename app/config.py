"""Central configuration. Every value can be overridden with an environment variable."""
import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    # Model
    model_path: Path = Path(_env("MODEL_PATH", str(BASE_DIR / "models" / "model.joblib")))
    metrics_path: Path = Path(_env("METRICS_PATH", str(BASE_DIR / "models" / "metrics.json")))

    # Simulated stream (1 tick = 1 simulated hour)
    num_machines: int = int(_env("SIM_MACHINES", "6"))
    tick_seconds: float = float(_env("TICK_SECONDS", "1.0"))

    # Alerting
    alert_threshold: float = float(_env("ALERT_THRESHOLD", "0.7"))
    alert_clear_ratio: float = float(_env("ALERT_CLEAR_RATIO", "0.5"))  # re-arm below threshold * ratio
    alert_cooldown_hours: int = int(_env("ALERT_COOLDOWN_HOURS", "12"))  # min gap between alerts per machine
    alert_log_path: Path = Path(_env("ALERT_LOG_PATH", str(BASE_DIR / "logs" / "alerts.jsonl")))
    webhook_url: str = _env("ALERT_WEBHOOK_URL", "")
    smtp_host: str = _env("SMTP_HOST", "")
    smtp_port: int = int(_env("SMTP_PORT", "587"))
    smtp_user: str = _env("SMTP_USER", "")
    smtp_password: str = _env("SMTP_PASSWORD", "")
    email_from: str = _env("ALERT_EMAIL_FROM", "")
    email_to: str = _env("ALERT_EMAIL_TO", "")

    # Server
    port: int = int(_env("PORT", "8000"))


settings = Settings()
