import json
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI

from ..model import SHIPPING_MODEL_PATH, predict
from .contracts import Count, Nonnegative, Order, Probability, RiskRequest, RiskResponse, check_version, risk_response

app = FastAPI(title="Shipping delay inference", version="1")


class Checkout(Order):
    promised_days: float | None
    customer_state: str | None
    item_count: Count
    seller_count: Count
    interstate: Probability | None
    log_distance: Nonnegative | None
    log_freight: Nonnegative | None
    network_late_rate: Probability | None
    lane_late_rate: Probability | None
    first_seller_late_rate: Probability | None
    lane_slack_days: float | None
    seller_slack_days: float | None
    state_missed_14d: Probability | None


@lru_cache
def release():
    return json.loads(SHIPPING_MODEL_PATH.read_text())


@app.get("/health")
def health():
    return {"model_version": release()["version"]}


@app.post("/v1/predict", response_model=RiskResponse)
def score(request: RiskRequest[Checkout]):
    """Probability that delivery falls after the promised calendar day, estimated at purchase."""
    model = release()
    check_version(request.expected_version, model["version"])
    frame = pd.DataFrame([o.model_dump() for o in request.orders])
    return risk_response(model["version"], request.orders, predict(model, frame))
