from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from .access import scope
from .cx_scoring import enable_cx
from .database import engine
from .state import get_run

router = APIRouter(tags=["Case management"])
Team = Literal["shipping", "cx"]


class CaseUpdate(BaseModel):
    status: Literal["acknowledged", "closed"]
    note: str = Field(default="", max_length=2000)
    assignee_id: UUID | None = None
    expected_revision: int | None = Field(default=None, ge=0)


class CaseResult(BaseModel):
    order_id: str
    team: Team
    status: str
    note: str
    updated_at: datetime
    assignee_id: UUID | None
    revision: int


def case_context(conn, run_id, team, order_id, *, writing):
    run = get_run(conn, run_id, lock=True)
    if run["department"] and run["department"] != team:
        raise HTTPException(403, "Use the matching department board.")
    params = {"run": run_id, "order": order_id, "team": team, "clock": run["clock"],
              "ws": scope.get().workspace_id}
    if team == "shipping":
        query = "SELECT 1 FROM replay.predictions WHERE run_id=:run AND order_id=:order"
    else:
        enable_cx(conn, run_id, run)
        query = """
            SELECT 1 FROM replay.cx_predictions p JOIN m2.deliveries d USING(order_id)
            WHERE p.run_id=:run AND p.order_id=:order AND d.delivered_at < :clock
        """
        if writing:
            query += " AND (d.answered_at IS NULL OR d.answered_at >= :clock)"
    if not conn.scalar(text(query), params):
        raise HTTPException(404, "Order is not available for this team at the current clock.")
    return params


ASSIGNEES = """
    SELECT u.id, u.email FROM identity.memberships m JOIN identity.users u ON u.id=m.user_id
    WHERE m.workspace_id=:ws AND (m.role='admin' OR (m.department=:team AND m.role IN ('operator','team_lead')))
"""


@router.get("/runs/{run_id}/cases/{team}/{order_id}")
def case_details(run_id: UUID, team: Team, order_id: str):
    with engine.begin() as conn:
        params = case_context(conn, run_id, team, order_id, writing=False)
        history = conn.execute(text("""
            SELECT revision, status, note, actor_email, recorded_at, replay_at, assignee_id, assignee_email
            FROM replay.case_activity WHERE run_id=:run AND team=:team AND order_id=:order
              AND replay_at <= :clock ORDER BY revision DESC
        """), params).mappings().all()
        members = []
        if scope.get().edit(team):
            members = conn.execute(text(ASSIGNEES + " ORDER BY u.email"), params).mappings().all()
    return {"activity": history, "assignees": members}


@router.put("/runs/{run_id}/cases/{team}/{order_id}", response_model=CaseResult)
def update_case(run_id: UUID, team: Team, order_id: str, update: CaseUpdate):
    with engine.begin() as conn:
        params = case_context(conn, run_id, team, order_id, writing=True)
        previous = conn.execute(text("""
            SELECT order_id, team, status, note, updated_at, assignee_id, revision
            FROM replay.cases WHERE run_id=:run AND team=:team AND order_id=:order
        """), params).mappings().first()
        current_owner = previous["assignee_id"] if previous else None
        owner = update.assignee_id if "assignee_id" in update.model_fields_set else current_owner
        revision = previous["revision"] if previous else 0
        if previous and (previous["status"], previous["note"], current_owner) == (update.status, update.note, owner):
            return previous
        if update.expected_revision is not None and update.expected_revision != revision:
            raise HTTPException(409, "This case changed. Reopen its details before saving.")
        params.update(owner=owner, status=update.status, note=update.note, revision=revision + 1,
                      actor=scope.get().user_id, actor_email=scope.get().email)
        if owner is not None and owner != current_owner:
            if not conn.scalar(text(ASSIGNEES + " AND u.id=:owner FOR SHARE OF m"), params):
                raise HTTPException(422, "Choose an eligible member of this workspace and department.")
        result = conn.execute(text("""
            INSERT INTO replay.cases(run_id, team, order_id, status, note, updated_at, assignee_id, revision)
            VALUES (:run, :team, :order, :status, :note, :clock, :owner, :revision)
            ON CONFLICT (run_id, team, order_id) DO UPDATE SET
                status=excluded.status, note=excluded.note, updated_at=excluded.updated_at,
                assignee_id=excluded.assignee_id, revision=excluded.revision
            RETURNING order_id, team, status, note, updated_at, assignee_id, revision
        """), params).mappings().one()
        conn.execute(text("""
            INSERT INTO replay.case_activity(run_id, team, order_id, revision, actor_id, actor_email,
                recorded_at, replay_at, status, note, assignee_id, assignee_email)
            VALUES (:run,:team,:order,:revision,:actor,:actor_email,clock_timestamp(),:clock,
                :status,:note,:owner,(SELECT email FROM identity.users WHERE id=:owner))
        """), params)
        return result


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
