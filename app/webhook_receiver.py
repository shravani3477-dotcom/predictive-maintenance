"""Tiny webhook endpoint used by docker-compose to prove alerts are delivered.

Prints every alert it receives. Run: python -m app.webhook_receiver
"""
import json

from flask import Flask, jsonify, request

app = Flask(__name__)


@app.post("/alert")
def receive():
    payload = request.get_json(force=True)
    print("WEBHOOK RECEIVED:", json.dumps(
        {k: payload.get(k) for k in ("machine_id", "probability", "message", "timestamp")}), flush=True)
    return jsonify(received=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9000)
