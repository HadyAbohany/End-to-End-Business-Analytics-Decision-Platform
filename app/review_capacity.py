"""Compare fixed daily review policies using information visible at each decision."""
from datetime import date
from functools import lru_cache
import json
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query
from sqlalchemy import text

from .database import engine
from .model import SHIPPING_MODEL_PATH, predict
from .state import END, LAST_PURCHASE, START, check_snapshot

router = APIRouter(tags=["Shipping review capacity"])


@lru_cache(maxsize=2)
def cohort(version):
    model = json.loads(SHIPPING_MODEL_PATH.read_text())
    with engine.begin() as conn:
        check_snapshot(conn, model)
        frame = pd.read_sql_query(text("""
            SELECT f.*, d.order_delivered_customer_date AS arrival FROM m1.shipping_checkout f
            JOIN analytics.delivery_outcomes d USING(order_id)
            WHERE f.purchased_at>=:start AND f.purchased_at<:end AND f.seller_count>0
        """), conn, params={"start": START, "end": LAST_PURCHASE})
    frame["risk"] = predict(model, frame)
    frame["promise"] = pd.to_datetime(frame.promised_date)
    frame["arrival"] = frame.arrival.where(frame.arrival.ge(frame.purchased_at))
    return frame


@lru_cache(maxsize=12)
def evaluate(version, budget, strategy):
    frame = cohort(version)
    keys = ["risk", "order_id"] if strategy == "risk" else ["purchased_at", "order_id"]
    ranked = frame.sort_values(keys, ascending=[strategy != "risk", True])
    reviewed = set()
    daily = {}
    before_promise = []
    for cutoff in pd.date_range(pd.Timestamp(START) + pd.Timedelta(days=1), LAST_PURCHASE):
        eligible = ranked.loc[(ranked.purchased_at < cutoff) &
                              ~(ranked.arrival < cutoff) & ~ranked.index.isin(reviewed)]
        selected = eligible.head(budget)
        reviewed.update(selected.index)
        before_promise.extend(selected.index[selected.promise >= cutoff])
        daily[cutoff.date()] = {
            "eligible": len(eligible),
            "orders": selected[["order_id", "risk", "customer_state", "promised_date"]].to_dict("records"),
        }
    known = (frame.arrival < END) & frame.promise.notna()
    late = known & (frame.arrival.dt.normalize() > frame.promise)
    ids = list(reviewed)
    return daily, {"reviewed": len(ids), "known": int(known.loc[ids].sum()), "late": int(late.loc[ids].sum()),
                   "before_promise": int(late.loc[before_promise].sum()), "total_late": int(late.sum()),
                   "days": len(daily)}


@router.get("/analytics/review-capacity")
def review_capacity(day: date = date(2018, 6, 8), budget: int = Query(20, ge=1, le=100),
                    strategy: Literal["risk", "fifo"] = "risk"):
    model = json.loads(SHIPPING_MODEL_PATH.read_text())
    with engine.begin() as conn:
        check_snapshot(conn, model)
    results = {key: evaluate(model["version"], budget, key) for key in ("risk", "fifo")}
    return {"day": day, "budget": budget, "strategy": strategy,
            "shortlist": results[strategy][0].get(day),
            "test": {key: result[1] for key, result in results.items()}}
