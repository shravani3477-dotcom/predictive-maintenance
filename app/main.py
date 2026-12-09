"""Flask application: REST API + dashboard.

Run locally:   python -m app.main
Production:    waitress-serve --port=8000 app.main:app
"""
import json
import logging

from flask import Flask, jsonify, send_from_directory

from .alerts import AlertManager
from .config import BASE_DIR, settings
from .engine import MonitoringEngine
from .train_model import train

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("predictive-maintenance")

STATIC_DIR = BASE_DIR / "app" / "static"


def create_app() -> Flask:
    if not settings.model_path.exists():
        log.info("No trained model found - training one now (about a minute)...")
        train()

    alerts = AlertManager(settings)
    engine = MonitoringEngine(settings, alerts)
    engine.start()

    app = Flask(__name__)

    @app.get("/")
    def dashboard():
        return send_from_directory(STATIC_DIR, "dashboard.html")

    @app.get("/health")
    def health():
        return jsonify(status="ok", tick=engine.tick)

    @app.get("/api/state")
    def state():
        return jsonify(engine.snapshot())

    @app.get("/api/alerts")
    def recent_alerts():
        return jsonify(alerts.recent())

    @app.get("/api/model")
    def model_info():
        return jsonify(json.loads(settings.metrics_path.read_text()))

    @app.post("/api/inject_fault/<machine_id>")
    def inject_fault(machine_id: str):
        if not engine.inject_fault(machine_id):
            return jsonify(error=f"unknown machine {machine_id}"), 404
        return jsonify(status="fault injected", machine_id=machine_id)

    return app


app = create_app()

if __name__ == "__main__":
    try:
        from waitress import serve
        log.info("Dashboard at http://localhost:%s", settings.port)
        serve(app, host="0.0.0.0", port=settings.port, threads=4)
    except ImportError:
        app.run(host="0.0.0.0", port=settings.port, threaded=True)
