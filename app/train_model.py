"""Train the failure-prediction model on simulated historical data.

Run:  python -m app.train_model
Label: 1 if the machine fails within the next 24 hours, otherwise 0.
"""
import json
import time

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline

from .config import settings
from .features import FEATURE_NAMES, FeatureWindow
from .simulator import HORIZON_HOURS, SENSORS, MachineSimulator


def generate_history(n_machines: int = 40, hours: int = 1500, seed: int = 100):
    """Simulate labelled history. Returns X, y and the machine id of every row."""
    X, y, groups = [], [], []
    for i in range(n_machines):
        sim = MachineSimulator(f"H{i:03d}", seed=seed + i)
        window = FeatureWindow()
        for _ in range(hours):
            reading = sim.step()
            X.append(window.push(reading))
            y.append(int(reading["hours_to_failure"] <= HORIZON_HOURS))
            groups.append(sim.machine_id)
            if reading["failed"]:
                window = FeatureWindow()   # new component after maintenance
    return np.array(X), np.array(y), np.array(groups)


def build_model() -> Pipeline:
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),   # safety net for any remaining NaN
        ("rf", RandomForestClassifier(
            n_estimators=150, max_depth=12, min_samples_leaf=5,
            class_weight="balanced_subsample", n_jobs=-1, random_state=42)),
    ])


def evaluate(model, X_test, y_test, threshold: float) -> dict:
    proba = model.predict_proba(X_test)[:, 1]
    pred = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, pred).ravel()
    return {
        "roc_auc": round(float(roc_auc_score(y_test, proba)), 4),
        "precision": round(float(precision_score(y_test, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, pred)), 4),
        "f1": round(float(f1_score(y_test, pred)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def train(n_machines: int = 40, hours: int = 1500) -> dict:
    started = time.time()
    X, y, groups = generate_history(n_machines, hours)

    # Split by machine so the test set contains machines the model has never seen.
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y, groups))

    model = build_model()
    model.fit(X[train_idx], y[train_idx])

    metrics = {
        "horizon_hours": HORIZON_HOURS,
        "threshold": settings.alert_threshold,
        "train_rows": int(len(train_idx)),
        "test_rows": int(len(test_idx)),
        "failure_rate": round(float(y.mean()), 4),
        "sensors": SENSORS,
        "at_threshold": evaluate(model, X[test_idx], y[test_idx], settings.alert_threshold),
        "at_0.5": evaluate(model, X[test_idx], y[test_idx], 0.5),
    }
    importances = model.named_steps["rf"].feature_importances_
    top = np.argsort(importances)[::-1][:8]
    metrics["top_features"] = {FEATURE_NAMES[i]: round(float(importances[i]), 4) for i in top}

    # Final model uses all data; the metrics above come from the held-out machines.
    final_model = build_model().fit(X, y)
    final_model.named_steps["rf"].n_jobs = 1   # single-row inference is faster without a thread pool

    settings.model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_model, settings.model_path, compress=3)
    settings.metrics_path.write_text(json.dumps(metrics, indent=2))
    metrics["training_seconds"] = round(time.time() - started, 1)
    return metrics


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
