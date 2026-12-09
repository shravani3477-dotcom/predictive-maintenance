# Runbook: Predictive Maintenance Service

## 1. What runs
One container (`maintenance`) runs the sensor simulator, model inference, alerting, REST API and
dashboard in a single process. A second container (`webhook`) is a demo alert receiver.

## 2. Prerequisites
- Docker Desktop (or Docker Engine + Compose v2), **or** Python 3.10+ for the local option.
- Free ports 8000 (dashboard) and, with Docker, nothing else needs to be exposed.

## 3. Deploy with Docker
```
docker compose up --build -d
docker compose ps                  # both services should be "Up", maintenance "healthy"
```
Open http://localhost:8000.

## 4. Deploy without Docker (Windows)
Double-click `run_local.bat`. Manual equivalent:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m app.main
```

## 5. Verify the deployment
| Check | Command | Expected |
|---|---|---|
| Health | `curl http://localhost:8000/health` | `{"status":"ok","tick":...}` |
| Live data | open `/` | 6 machine cards updating every second |
| Alert path | click **Inject fault** on M01, wait 10-30 s | M01 turns red, banner appears, row in alert log |
| Webhook | `docker compose logs webhook` | `WEBHOOK RECEIVED: {...M01...}` |
| Alert file | `docker compose exec maintenance cat logs/alerts.jsonl` | one JSON line per alert |

## 6. Configuration (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `ALERT_THRESHOLD` | 0.7 | Probability that triggers an alert |
| `ALERT_CLEAR_RATIO` | 0.5 | Re-arm when probability < threshold x ratio |
| `ALERT_COOLDOWN_HOURS` | 12 | Minimum simulated hours between alerts per machine |
| `ALERT_WEBHOOK_URL` | empty | POST target for alerts (Slack, Teams, PagerDuty adapter) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | empty | Email alerts (STARTTLS) |
| `SIM_MACHINES` | 6 | Number of simulated machines |
| `TICK_SECONDS` | 1.0 | Real seconds per simulated hour |
| `PORT` | 8000 | HTTP port (local run) |

Edit `docker-compose.yml`, then `docker compose up -d` to apply.

## 7. Operations
- **Logs:** `docker compose logs -f maintenance`
- **Restart:** `docker compose restart maintenance`
- **Stop:** `docker compose down` (add `-v` to delete stored alert logs)
- **Retrain the model:** `docker compose exec maintenance python -m app.train_model`, then restart.
  Retrain on a schedule (for example monthly) and after any sensor replacement or recalibration.
- **Drift check:** compare recent sensor means with `models/metrics.json`/training ranges; sustained
  shifts mean the model should be retrained on fresh labelled data.

## 8. Troubleshooting
| Symptom | Cause / fix |
|---|---|
| Dashboard blank, first start is slow | Model is training (about 30-60 s). Wait, refresh. |
| `port is already allocated` | Change the left side of `"8000:8000"` in `docker-compose.yml`. |
| No alerts appear | Machines need time to degrade; click **Inject fault**. Check threshold. |
| Webhook shows `failed: ...` | Wrong `ALERT_WEBHOOK_URL` or receiver down. Alerts still go to the log file. |
| Email shows `failed: ...` | Check SMTP host/port/credentials; Gmail needs an app password. |
| `docker` not recognised | Install Docker Desktop, or use the local option (section 4). |

## 9. Moving to production
- Replace the in-process queue in `app/engine.py` with a Kafka producer/consumer; the rest is unchanged.
- Replace the simulator with real sensor gateways (MQTT/OPC-UA -> Kafka).
- Store history in a time-series database and run several consumers (one per partition) for scale.
- Keep secrets (SMTP password) in Docker secrets or a vault, not in `docker-compose.yml`.
