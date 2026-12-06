from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from .database import engine
from .state import LAST_PURCHASE, get_run

router = APIRouter(tags=["Case management"])
Team = Literal["shipping", "cx"]


class CaseUpdate(BaseModel):
    status: Literal["acknowledged", "closed"]
    note: str = Field(default="", max_length=2000)


@router.put("/runs/{run_id}/cases/{team}/{order_id}")
def update_case(run_id: UUID, team: Team, order_id: str, update: CaseUpdate):
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        clock = run["clock"]
        params = {"run": run_id, "order": order_id, "team": team, "clock": clock,
                  "stop": min(clock, LAST_PURCHASE), "company": run["seller_id"], **update.model_dump()}
        if team == "shipping":
            eligible = conn.scalar(text("""
                SELECT 1 FROM replay.predictions WHERE run_id=:run AND order_id=:order
            """), params)
        else:
            eligible = conn.scalar(text("""
                SELECT 1 FROM raw.orders WHERE order_id=:order AND order_purchase_timestamp < :stop AND replay.in_company(order_id,:company)
                    AND order_delivered_customer_date >= order_purchase_timestamp
                    AND order_delivered_customer_date < :clock
            """), params)
        if not eligible:
            raise HTTPException(404, "Order is not available for this team at the current clock.")
        conn.execute(text("""
            INSERT INTO replay.cases VALUES (:run, :team, :order, :status, :note, :clock)
            ON CONFLICT (run_id, team, order_id) DO UPDATE
            SET status=excluded.status, note=excluded.note, updated_at=excluded.updated_at
        """), params)
    return {"order_id": order_id, "team": team, "updated_at": clock, **update.model_dump()}


@router.get("/runs/{run_id}/cases")
def list_cases(run_id: UUID, limit: int = Query(50, ge=1, le=500)):
    with engine.begin() as conn:
        clock = get_run(conn, run_id)["clock"]
        rows = conn.execute(text("""
            SELECT team, order_id, status, note, updated_at FROM replay.cases
            WHERE run_id=:run AND updated_at <= :clock
            ORDER BY updated_at DESC, team, order_id LIMIT :limit
        """), {"run": run_id, "clock": clock, "limit": limit}).mappings()
        return {"clock": clock, "cases": [dict(r) for r in rows]}
