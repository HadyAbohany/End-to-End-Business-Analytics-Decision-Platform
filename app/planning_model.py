"""Portable one-week order forecast used by the notebook and replay."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "weekly_planning_v1.json"
INPUTS = ["Last week", "Four-week mean", "Eight-week mean"]
SOURCE_FILES = ["olist_order_items_dataset.csv", "olist_orders_dataset.csv", "olist_sellers_dataset.csv"]
BASELINE = {"method": "previous_complete_week", "version": "previous-week-v1"}


def fingerprint(hashes):
    inventory = "".join(f"{name} {digest}\n" for name, digest in sorted(hashes.items()))
    return hashlib.sha256(inventory.encode()).hexdigest()


def export_ridge(ridge, raw, destination=MODEL_PATH):
    if list(ridge.feature_names_in_) != INPUTS:
        raise ValueError("Expected last week, four-week mean and eight-week mean, in that order.")
    hashes = {name: hashlib.sha256((raw / name).read_bytes()).hexdigest() for name in SOURCE_FILES}
    model = {"method": "shared_ridge", "inputs": INPUTS, "weights": ridge.coef_.tolist(),
             "intercept": float(ridge.intercept_), "source_fingerprint": fingerprint(hashes)}
    digest = hashlib.sha256(json.dumps(model, sort_keys=True).encode()).hexdigest()[:12]
    model["version"] = f"weekly-ridge-v1-{digest}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=destination.parent, delete=False) as pending:
        json.dump(model, pending, indent=2, allow_nan=False)
        pending.write("\n")
    Path(pending.name).replace(destination)
    return model


def forecast_orders(model, last_eight):
    if model["method"] == "previous_complete_week":
        return last_eight[-1]
    if model["method"] != "shared_ridge" or model["inputs"] != INPUTS or len(last_eight) != 8:
        raise ValueError("Incompatible weekly forecasting model or history.")
    features = [last_eight[-1], sum(last_eight[-4:]) / 4, sum(last_eight) / 8]
    return max(0.0, model["intercept"] + sum(w * x for w, x in zip(model["weights"], features, strict=True)))
