import json
from datetime import date
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI
from pydantic import Field, field_validator

from ..planning_model import BASELINE, MODEL_PATH, forecast_orders
from .contracts import Contract, Count, Nonnegative, check_version

app = FastAPI(title="Weekly order forecast", version="1")
Method = Literal["shared_ridge", "previous_complete_week"]


class ForecastRequest(Contract):
    week_start: date
    completed_weeks: list[Count] = Field(min_length=8, max_length=8, description="Oldest to newest, ending the previous Sunday.")
    method: Method = "shared_ridge"
    expected_version: str | None = None

    @field_validator("week_start")
    @classmethod
    def starts_monday(cls, value):
        if value.weekday() != 0:
            raise ValueError("The target week must start on Monday.")
        return value


class ForecastResponse(Contract):
    week_start: date
    forecast_orders: Nonnegative
    method: Method
    model_version: str


@lru_cache
def ridge():
    return json.loads(MODEL_PATH.read_text())


@app.get("/health")
def health():
    return {"model_version": ridge()["version"]}


@app.post("/v1/forecast", response_model=ForecastResponse)
def forecast(request: ForecastRequest):
    """Forecast distinct orders for the Monday–Sunday target week."""
    model = ridge() if request.method == "shared_ridge" else BASELINE
    check_version(request.expected_version, model["version"])
    return ForecastResponse(week_start=request.week_start, forecast_orders=forecast_orders(model, request.completed_weeks),
                            method=model["method"], model_version=model["version"])
