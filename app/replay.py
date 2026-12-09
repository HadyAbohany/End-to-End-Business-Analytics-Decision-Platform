"""Local historical replay. Each run owns its clock and frozen model."""
import json
from uuid import UUID, uuid4

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, NaiveDatetime
from sqlalchemy import text

from .database import engine
from .model import FEATURES, SHIPPING_MODEL_PATH
from .cx_scoring import score_deliveries
from .model_client import shipping_risk
from .planning import issue_weeks, pinned_policy, planning_policy
from .shipping_release import FEATURES as SHIPPING_FEATURES
from .state import START, LAST_PURCHASE, END, get_run, check_snapshot

router = APIRouter(tags=["Replay"])


class NewRun(BaseModel):
    seller_id: str | None = None


class Advance(BaseModel):
    until: NaiveDatetime


class RunClock(BaseModel):
    run_id: UUID
    clock: NaiveDatetime


class CreatedRun(RunClock):
    seller_id: str | None
    model_version: str


class AdvancedRun(RunClock):
    new_predictions: int


@router.post("/runs", status_code=201, response_model=CreatedRun)
def start_run(request: NewRun | None = None):
    company = request.seller_id if request else None
    if not SHIPPING_MODEL_PATH.is_file():
        raise HTTPException(503, "Run the training notebook to generate the local model first.")
    model = json.loads(SHIPPING_MODEL_PATH.read_text())
    run_id = uuid4()
    with engine.begin() as conn:
        check_snapshot(conn, model)
        if company is not None and not conn.scalar(text("SELECT 1 FROM raw.sellers WHERE seller_id=:company"), {"company": company}):
            raise HTTPException(404, "Unknown seller.")
        policy = planning_policy(conn, company)
        conn.execute(text("""INSERT INTO replay.runs (run_id, clock, model, seller_id, planning_model)
            VALUES (:id, :clock, CAST(:model AS jsonb), :company, CAST(:planning AS jsonb))"""),
                     {"id": run_id, "clock": START, "model": json.dumps(model), "company": company,
                      "planning": json.dumps(policy)})
    return {"run_id": run_id, "clock": START, "seller_id": company, "model_version": model["version"]}


@router.post("/runs/{run_id}/advance", response_model=AdvancedRun)
def advance(run_id: UUID, request: Advance):
    until = request.until
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if not run["clock"] <= until <= END:
            raise HTTPException(422, "Choose a time from the current clock through 2018-10-30.")
        count = 0
        stop = min(until, LAST_PURCHASE)
        if run["clock"] < stop:
            v2 = run["model"].get("schema") == "shipping-v2"
            cols = ", ".join(SHIPPING_FEATURES if v2 else FEATURES)
            source = "m1.shipping_checkout" if v2 else "m1.delay_features"
            orders = pd.read_sql_query(text(f"""
                SELECT order_id, purchased_at, {cols} FROM {source}
                WHERE purchased_at >= :start AND purchased_at < :stop AND replay.in_company(order_id,:company)
                ORDER BY purchased_at, order_id
            """), conn, params={"start": run["clock"], "stop": stop, "company": run["seller_id"]})
            count = len(orders)
            if count:
                records = orders[["order_id", "purchased_at"]].assign(
                    id=run_id, probability=shipping_risk(run["model"], orders))
                conn.execute(text("""
                    INSERT INTO replay.predictions (run_id, order_id, purchased_at, probability)
                    VALUES (:id, :order_id, :purchased_at, :probability)
                """), records.to_dict("records"))
        if run["cx_version"] and until > run["clock"]:
            score_deliveries(conn, run_id, run["seller_id"], run["cx_version"], run["clock"], until)
        policy = pinned_policy(conn, run_id, run)
        issue_weeks(conn, run_id, run["seller_id"], policy, run["clock"], until)
        conn.execute(text("UPDATE replay.runs SET clock=:clock WHERE run_id=:id"),
                     {"clock": until, "id": run_id})
    return {"run_id": run_id, "clock": until, "new_predictions": count}


@router.get("/runs/{run_id}")
def run_status(run_id: UUID):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        count = conn.scalar(text("""
            SELECT count(*) FROM replay.predictions WHERE run_id=:id AND purchased_at < :clock
        """), {"id": run_id, "clock": run["clock"]})
    return {"run_id": run_id, "clock": run["clock"], "predictions": count,
            "seller_id": run["seller_id"], "model_version": run["model"]["version"]}
