# Predictive Maintenance Dashboard with Real-Time Alerts

An end-to-end pipeline: simulated sensor stream -> feature engineering -> Random Forest failure
prediction (next 24 hours) -> live web dashboard -> automatic alerts (webhook, email, log file).
Containerised with Docker. See `RUNBOOK.md` for deployment and operations.

## Architecture

```
 Sensor simulator            "sensor-readings" topic          Consumer
 (6 machines x 5 sensors) -> (queue; Kafka-ready)  ->  features -> RandomForest -> probability
 producer thread                                              |                        |
                                                              v                        v
                                                       Alert manager           Live state (in memory)
                                                  (log + webhook + email)              |
                                                              |                        v
                                                              +------> Flask REST API + HTML dashboard
```

## Requirement checklist

| Requirement | Where |
|---|---|
| Streaming ingestion, 5+ sensor metrics | `app/simulator.py` (temperature, vibration, pressure, rpm, current), `app/engine.py` (producer -> queue -> consumer) |
| Binary classifier, failure within 24 h | `app/train_model.py` (Random Forest, label = fails within 24 h) |
| Live dashboard (values, probability, alert triggers) | `app/static/dashboard.html`, served by `app/main.py` |
| Alert above threshold (0.7) | `app/alerts.py` (webhook, SMTP email, JSON log) |
| Docker + runbook | `Dockerfile`, `docker-compose.yml`, `RUNBOOK.md` |
| Missing data, sensor drift, high velocity | see "Robustness" below |

## Quick start

**Windows, no Docker:** double-click `run_local.bat`, then open http://localhost:8000
(needs Python 3.10+; the first start trains the model in about a minute).

**Docker:** `docker compose up --build`, then open http://localhost:8000

Press **Inject fault** on any machine card to push it towards failure and watch the probability
climb, the card turn red and an alert fire.

## Model results (held-out machines, threshold 0.7)

ROC-AUC 0.99, precision 0.93, recall 0.84, F1 0.88 (about 14% of rows are positive).
Training splits by machine, so the test machines are never seen during training.
Exact numbers are written to `models/metrics.json` after each training run and shown on the dashboard.

## Robustness

- **Missing data:** 3% of readings are dropped by the simulator. Missing values are forward-filled
  from the machine's last known reading; a median imputer in the model pipeline is a second safety net.
  The dashboard shows the count of missing readings per machine.
- **Sensor drift:** the temperature probe drifts upward over time. Features include rolling std and
  the change across the window, which depend on relative movement rather than absolute level.
  In production, retrain on a schedule and monitor feature distributions (see runbook).
- **High velocity:** the producer and consumer are decoupled by a bounded queue (back-pressure),
  alert delivery runs in background threads so a slow webhook never blocks the stream, and
  inference uses a single-row path (`n_jobs=1`) for low latency.
- **Alert storms:** hysteresis plus a per-machine cooldown stop repeated alerts for one episode.
- **No train/serve skew:** training and serving share one `FeatureWindow` implementation.

## Tests

```
python -m unittest discover -s tests -v
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /` | Dashboard |
| `GET /api/state` | Live readings, probabilities, status per machine |
| `GET /api/alerts` | Recent alerts with delivery status |
| `GET /api/model` | Model metrics and top features |
| `POST /api/inject_fault/<id>` | Demo: push a machine towards failure |
| `GET /health` | Health check used by Docker |
