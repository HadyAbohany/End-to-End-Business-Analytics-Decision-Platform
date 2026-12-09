import hashlib
import io
from functools import lru_cache

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException

from ..model import ROOT
from .contracts import Count, Nonnegative, Order, RiskRequest, RiskResponse, check_version, risk_response

app = FastAPI(title="Customer service review inference", version="1")
MODEL_PATH = ROOT / "models" / "customer_service_reviews_v2.joblib"


class Delivery(Order):
    delay_days: int | None
    delivery_days: Nonnegative
    item_count: Count
    seller_count: Count
    item_value: Nonnegative | None
    freight: Nonnegative | None
    handoff_days: Nonnegative | None
    product_count: Count


@lru_cache
def release():
    try:
        payload = MODEL_PATH.read_bytes()
    except FileNotFoundError as error:
        raise HTTPException(503, "Customer service v2 artifact is unavailable.") from error
    version = "cx-v2-" + hashlib.sha256(payload).hexdigest()[:12]
    return version, joblib.load(io.BytesIO(payload))


class WaitingOrder(Delivery):
    waiting_days: Count


@lru_cache
def waiting_release():
    path = MODEL_PATH.with_name("customer_service_waiting_v1.joblib")
    try:
        payload = path.read_bytes()
    except FileNotFoundError as error:
        raise HTTPException(503, "Waiting-order model artifact is unavailable.") from error
    bundle = joblib.load(io.BytesIO(payload))
    if bundle["source_sha256"] != release()[1]["source_sha256"]:
        raise HTTPException(409, "Waiting and delivery models require different source snapshots.")
    return "cx-waiting-v1-" + hashlib.sha256(payload).hexdigest()[:12], bundle


@app.get("/health")
def health():
    version, bundle = release()
    return {"model_version": version, "source_sha256": bundle["source_sha256"]}


@app.post("/v1/predict", response_model=RiskResponse)
def score(request: RiskRequest[Delivery]):
    """Risk of a 1–2 star first subsequent review among responders, for eligible deliveries."""
    return predict_batch(request, release())


@app.post("/v1/prioritize", response_model=RiskResponse)
def prioritize(request: RiskRequest[WaitingOrder]):
    """Rank still-unanswered orders using completed days since delivery."""
    return predict_batch(request, waiting_release())


def predict_batch(request, artifact):
    version, bundle = artifact
    check_version(request.expected_version, version)
    frame = pd.DataFrame([o.model_dump() for o in request.orders])
    frame["overdue_days"] = frame.delay_days.astype(float).clip(lower=0)
    risk = bundle["model"].predict_proba(frame[bundle["features"]].astype(float))[:, 1]
    return risk_response(version, request.orders, risk)
