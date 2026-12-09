"""Compare seller forecasts at the same weekly decision time."""
from collections import defaultdict
from datetime import date, datetime, time
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from .database import engine
from .model_client import weekly_forecast
from .planning import FIRST_MONDAY, WEEK, ridge_policy
from .planning_model import BASELINE
from .state import LAST_PURCHASE, get_run

router = APIRouter(tags=["Weekly planning"])


class SellerForecast(BaseModel):
    seller_id: str
    city: str
    state: str
    previous_orders: int
    forecast: float
    expected_change: float
    actual: int | None
    method: str
    model_version: str


class SellerComparison(BaseModel):
    clock: datetime
    available_weeks: list[date]
    week_start: date | None
    week_end: date | None  # Exclusive, Monday after the target week.
    closed: bool
    increasing: int = 0
    total: int
    rows: list[SellerForecast]


def ensure_forecasts(conn, run_id, origin):
    params = {"id": run_id, "origin": origin}
    if conn.scalar(text("""
        SELECT EXISTS (SELECT FROM replay.planning_seller_forecasts WHERE run_id=:id AND origin=:origin)
    """), params):
        return
    ridge = conn.scalar(text("SELECT ridge_model FROM replay.planning_boards WHERE run_id=:id"), params)
    if ridge is None:
        ridge = ridge_policy(conn)
        conn.execute(text("INSERT INTO replay.planning_boards VALUES (:id, CAST(:model AS jsonb))"),
                     {"id": run_id, "model": json.dumps(ridge)})

    mondays = [origin - n * WEEK for n in range(8, 0, -1)]
    history = defaultdict(dict)
    for seller, monday, orders in conn.execute(text("""
        SELECT seller_id, monday, orders FROM m3.company_weeks
        WHERE seller_id IS NOT NULL AND monday >= :start AND monday < :origin
    """), {**params, "start": mondays[0]}):
        history[seller][monday] = orders

    records = []
    forecasts = {}
    target = datetime.combine(origin, time.min)
    for seller, regular in conn.execute(text("SELECT seller_id, regular FROM m3.planning_companies")):
        counts = [history[seller].get(monday, 0) for monday in mondays]
        model = ridge if regular else BASELINE
        # The baseline depends only on the final count. Equal inputs share one service call.
        key = (model["version"], tuple(counts) if regular else counts[-1])
        if key not in forecasts:
            forecasts[key] = weekly_forecast(model, counts, target)
        records.append(dict(seller_id=seller, previous_orders=counts[-1], forecast=forecasts[key],
                            method=model["method"], model_version=model["version"]))
    conn.execute(text("""
        INSERT INTO replay.planning_seller_forecasts
            (run_id, origin, seller_id, previous_orders, forecast, method, model_version)
        SELECT :id, :origin, f.* FROM jsonb_to_recordset(CAST(:rows AS jsonb))
            AS f(seller_id text, previous_orders int, forecast float8, method text, model_version text)
    """), {**params, "rows": json.dumps(records)})


@router.get("/runs/{run_id}/planning/sellers", response_model=SellerComparison)
def seller_comparison(run_id: UUID, week_start: date | None = None, seller_id: str | None = None,
                      sort: Literal["increase", "decrease"] = "increase",
                      offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if run["seller_id"] is not None:
            raise HTTPException(422, "Seller comparison requires a marketplace run.")
        clock = run["clock"]
        weeks = []
        monday = FIRST_MONDAY
        while monday <= clock and monday < LAST_PURCHASE:
            weeks.append(monday.date())
            monday += WEEK
        if week_start is not None and week_start not in weeks:
            raise HTTPException(422, "Select an available forecast Monday.")
        origin = week_start or (weeks[-1] if weeks else None)
        if not origin:
            return dict(clock=clock, available_weeks=[], week_start=None, week_end=None,
                        closed=False, total=0, rows=[])
        ensure_forecasts(conn, run_id, origin)
        closed = clock.date() >= origin + WEEK
        scope = "f.run_id=:id AND f.origin=:origin"
        params = dict(id=run_id, origin=origin, closed=closed, offset=offset, limit=limit)
        if seller_id is not None:
            scope += " AND f.seller_id=:seller"
            params["seller"] = seller_id
        total, increasing = conn.execute(text(f"SELECT count(*), count(*) FILTER (WHERE forecast>previous_orders) FROM replay.planning_seller_forecasts f WHERE {scope}"), params).one()
        direction = "DESC" if sort == "increase" else "ASC"
        rows = conn.execute(text(f"""
            SELECT f.seller_id, s.seller_city AS city, s.seller_state AS state, f.previous_orders,
                   f.forecast, f.forecast-f.previous_orders AS expected_change, f.method, f.model_version,
                   CASE WHEN :closed THEN coalesce(w.orders, 0) END AS actual
            FROM replay.planning_seller_forecasts f JOIN raw.sellers s USING (seller_id)
            LEFT JOIN m3.company_weeks w ON :closed AND w.seller_id=f.seller_id AND w.monday=f.origin
            WHERE {scope}
            ORDER BY expected_change {direction}, f.forecast DESC, f.seller_id
            LIMIT :limit OFFSET :offset
        """), params).mappings().all()
        return dict(clock=clock, available_weeks=weeks, week_start=origin, week_end=origin + WEEK,
                    closed=closed, increasing=increasing, total=total, rows=rows)


@router.get("/runs/{run_id}/planning/sellers/{seller_id}/history")
def seller_history(run_id: UUID, seller_id: str, week_start: date):
    """Eight weekly observations, with actuals available only after week close."""
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if run["seller_id"] is not None:
            raise HTTPException(422, "Seller comparison requires a marketplace run.")
        if (week_start.weekday() != 0 or week_start < FIRST_MONDAY.date()
                or week_start >= LAST_PURCHASE.date() or week_start > run["clock"].date()):
            raise HTTPException(422, "Select an available forecast Monday.")
        if not conn.scalar(text("SELECT 1 FROM m3.planning_companies WHERE seller_id=:seller"),
                           {"seller": seller_id}):
            raise HTTPException(404, "Unknown planning seller.")
        weeks = [week_start - n * WEEK for n in reversed(range(8))]
        for monday in weeks:
            if monday >= FIRST_MONDAY.date():
                ensure_forecasts(conn, run_id, monday)
        rows = conn.execute(text("""
            SELECT dates.monday, f.forecast,
                   CASE WHEN dates.monday + 7 <= :today THEN coalesce(w.orders,0) END AS actual
            FROM unnest(CAST(:weeks AS date[])) AS dates(monday)
            LEFT JOIN m3.company_weeks w ON w.monday=dates.monday AND w.seller_id=:seller
            LEFT JOIN replay.planning_seller_forecasts f
              ON f.run_id=:run AND f.origin=dates.monday AND f.seller_id=:seller
            ORDER BY dates.monday
        """), {"weeks": weeks, "seller": seller_id, "today": run["clock"].date(),
               "run": run_id}).mappings().all()
        return rows
