"""Replay adapters for the three model HTTP contracts and the existing local mode."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException
from pydantic import ValidationError

from .inference.contracts import RiskResponse
from .model import predict
from .planning_model import forecast_orders


def service_url(name):
    return os.environ.get(f"OLIST_{name}_URL", "").rstrip("/")


def call(url, path, body=None):
    data = json.dumps(body, allow_nan=False).encode() if body is not None else None
    request = Request(url + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 409:
            raise HTTPException(409, "Pinned model version unavailable.") from error
        raise HTTPException(502, "The model service rejected the request.") from error
    except (URLError, TimeoutError, OSError, ValueError) as error:
        raise HTTPException(503, "The model service is unavailable.") from error


def risk_batches(url, frame, version, local=None, path="/v1/predict"):
    probabilities = []
    for start in range(0, len(frame), 1000):
        batch = frame.iloc[start:start + 1000]
        payload = {"expected_version": version,
                   "orders": batch.astype(object).where(batch.notna(), None).to_dict("records")}
        try:
            result = RiskResponse.model_validate(call(url, path, payload)) if url else local(payload)
        except ValidationError as error:
            raise HTTPException(502, "Invalid model response.") from error
        if result.model_version != version or [p.order_id for p in result.predictions] != batch.order_id.tolist():
            raise HTTPException(502, "Model response did not match the requested version or orders.")
        probabilities.extend(p.probability for p in result.predictions)
    return probabilities


def shipping_risk(model, orders):
    url = service_url("SHIPPING")
    if url and model.get("schema") == "shipping-v2":
        return risk_batches(url, orders[["order_id", *model["features"]]], model["version"])
    return predict(model, orders)


def weekly_forecast(model, history, origin):
    url = service_url("PLANNING")
    if not url:
        return forecast_orders(model, history)
    from .inference.planning import ForecastResponse
    payload = {"week_start": origin.date().isoformat(), "completed_weeks": history,
               "method": model["method"], "expected_version": model["version"]}
    try:
        result = ForecastResponse.model_validate(call(url, "/v1/forecast", payload))
    except ValidationError as error:
        raise HTTPException(502, "Invalid weekly forecast response.") from error
    if (result.week_start, result.model_version, result.method) != (origin.date(), model["version"], model["method"]):
        raise HTTPException(502, "Weekly forecast does not match the requested week or policy.")
    return result.forecast_orders


def cx_release_info():
    url = service_url("CX")
    if url:
        return call(url, "/health")
    from .inference.customer_service import health
    return health()


def cx_risk(frame, version):
    url = service_url("CX")
    if url:
        return risk_batches(url, frame, version)
    from .inference.contracts import RiskRequest
    from .inference.customer_service import Delivery, score
    return risk_batches("", frame, version, lambda payload: score(RiskRequest[Delivery].model_validate(payload)))


def cx_waiting_risk(frame, version):
    url = service_url("CX")
    if url:
        return risk_batches(url, frame, version, path="/v1/prioritize")
    from .inference.contracts import RiskRequest
    from .inference.customer_service import WaitingOrder, prioritize
    return risk_batches("", frame, version, lambda payload: prioritize(RiskRequest[WaitingOrder].model_validate(payload)))
