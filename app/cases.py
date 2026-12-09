from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from .cx_scoring import enable_cx
from .database import engine
from .state import get_run

router = APIRouter(tags=["Case management"])
Team = Literal["shipping", "cx"]


class CaseUpdate(BaseModel):
    status: Literal["acknowledged", "closed"]
    note: str = Field(default="", max_length=2000)


class CaseResult(CaseUpdate):
    order_id: str
    team: Team
    updated_at: datetime


@router.put("/runs/{run_id}/cases/{team}/{order_id}", response_model=CaseResult)
def update_case(run_id: UUID, team: Team, order_id: str, update: CaseUpdate):
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if run["department"] and run["department"] != team:
            raise HTTPException(403,"Use the matching department board.")
        clock = run["clock"]
        params = {"run": run_id, "order": order_id, "team": team, "clock": clock, **update.model_dump()}
        if team == "shipping":
            eligible = conn.scalar(text("""
                SELECT 1 FROM replay.predictions WHERE run_id=:run AND order_id=:order
            """), params)
        else:
            enable_cx(conn, run_id, run)
            eligible = conn.scalar(text("""
                SELECT 1 FROM replay.cx_predictions p JOIN m2.deliveries d USING(order_id)
                WHERE p.run_id=:run AND p.order_id=:order AND d.delivered_at < :clock
                  AND (d.answered_at IS NULL OR d.answered_at >= :clock)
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
