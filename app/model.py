"""Checkout features and inference for the frozen logistic regression."""
from pathlib import Path

import numpy as np
from scipy.special import expit

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "delay_v1.json"
NUMERIC = ["promised_days", "purchase_month", "purchase_weekday", "item_count",
           "item_value", "freight_value", "seller_count", "interstate"]
FEATURES = NUMERIC + ["customer_state"]


def predict(model, orders):
    numeric = orders[NUMERIC].astype(float).fillna(dict(zip(NUMERIC, model["median"])))
    scaled = (numeric.to_numpy() - model["mean"]) / model["scale"]
    states = orders["customer_state"].map(model["state_weights"]).fillna(0).astype(float)
    return expit(model["intercept"] + scaled @ np.array(model["weights"]) + states.to_numpy())
