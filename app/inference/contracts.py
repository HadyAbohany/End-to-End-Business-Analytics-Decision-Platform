from typing import Annotated, Generic, TypeVar

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

OrderID = Annotated[str, Field(min_length=1, max_length=128)]
Probability = Annotated[float, Field(ge=0, le=1)]
Count = Annotated[int, Field(strict=True, ge=0)]
Nonnegative = Annotated[float, Field(ge=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Order(Contract):
    order_id: OrderID


T = TypeVar("T", bound=Order)


class RiskRequest(Contract, Generic[T]):
    expected_version: str | None = None
    orders: list[T] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def unique_orders(self):
        if len({order.order_id for order in self.orders}) != len(self.orders):
            raise ValueError("Order IDs must be unique within a batch.")
        return self


class Score(Order):
    probability: Probability


class RiskResponse(Contract):
    model_version: str
    predictions: list[Score]


def check_version(expected, actual):
    if expected is not None and expected != actual:
        raise HTTPException(409, "Requested model version is unavailable.")


def risk_response(version, orders, probabilities):
    return RiskResponse(model_version=version, predictions=[
        Score(order_id=order.order_id, probability=float(p)) for order, p in zip(orders, probabilities, strict=True)
    ])
