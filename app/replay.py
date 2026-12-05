"""Local historical replay. Each run owns its clock and frozen model."""
import json
from uuid import UUID, uuid4

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, NaiveDatetime
from sqlalchemy import text

from .database import engine
from .model import FEATURES, MODEL_PATH, predict
from .state import START, LAST_PURCHASE, END, get_run, check_snapshot

router = APIRouter(tags=["Replay"])


class Advance(BaseModel):
    until: NaiveDatetime


@router.post("/runs", status_code=201)
def start_run():
    if not MODEL_PATH.is_file():
        raise HTTPException(503, "Run the training notebook to generate the local model first.")
    model = json.loads(MODEL_PATH.read_text())
    run_id = uuid4()
    with engine.begin() as conn:
        check_snapshot(conn, model)
        conn.execute(text("INSERT INTO replay.runs VALUES (:id, :clock, CAST(:model AS jsonb))"),
                     {"id": run_id, "clock": START, "model": json.dumps(model)})
    return {"run_id": run_id, "clock": START, "model_version": model["version"]}


@router.post("/runs/{run_id}/advance")
def advance(run_id: UUID, request: Advance):
    until = request.until
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if not run["clock"] <= until <= END:
            raise HTTPException(422, "Choose a time from the current clock through 2018-10-30.")
        count = 0
        stop = min(until, LAST_PURCHASE)
        if run["clock"] < stop:
            cols = ", ".join(FEATURES)
            orders = pd.read_sql_query(text(f"""
                SELECT order_id, purchased_at, {cols} FROM m1.delay_features
                WHERE purchased_at >= :start AND purchased_at < :stop
                ORDER BY purchased_at, order_id
            """), conn, params={"start": run["clock"], "stop": stop})
            count = len(orders)
            if count:
                records = orders[["order_id", "purchased_at"]].assign(
                    id=run_id, probability=predict(run["model"], orders))
                conn.execute(text("""
                    INSERT INTO replay.predictions (run_id, order_id, purchased_at, probability)
                    VALUES (:id, :order_id, :purchased_at, :probability)
                """), records.to_dict("records"))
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
            "model_version": run["model"]["version"]}
