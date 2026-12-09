"""Issue and settle one-week company forecasts on the shared replay clock."""
import json
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from .database import engine
from .planning_model import BASELINE, MODEL_PATH, SOURCE_FILES, fingerprint
from .model_client import weekly_forecast
from .state import LAST_PURCHASE, START, get_run

router = APIRouter(tags=["Weekly planning"])
WEEK = timedelta(weeks=1)
FIRST_MONDAY = datetime(2018, 6, 4)


def planning_policy(conn, company):
    regular = company and conn.scalar(text(
        "SELECT regular FROM m3.planning_companies WHERE seller_id=:company"
    ), {"company": company})
    if not regular:
        return BASELINE
    return ridge_policy(conn)


def ridge_policy(conn):
    if not MODEL_PATH.is_file():
        raise HTTPException(503, "Run the weekly planning notebook to export the ridge model.")
    model = json.loads(MODEL_PATH.read_text())
    hashes = dict(conn.execute(text("""
        SELECT filename, sha256 FROM olist_meta.sources JOIN olist_meta.current_snapshot USING (snapshot_id)
        WHERE filename = ANY(:names)
    """), {"names": SOURCE_FILES}).all())
    if fingerprint(hashes) != model["source_fingerprint"]:
        raise HTTPException(409, "The weekly model was trained on different source files.")
    return model


def issue_weeks(conn, run_id, company, model, after, until):
    origins = []
    origin = FIRST_MONDAY
    while origin < LAST_PURCHASE and origin <= until:
        if origin > after:
            origins.append(origin)
        origin += WEEK
    if not origins:
        return

    history = dict(conn.execute(text("""
        SELECT monday, orders FROM m3.company_weeks
        WHERE seller_id IS NOT DISTINCT FROM CAST(:company AS text) AND monday >= :start AND monday < :stop
    """), {"company": company, "start": (origins[0] - 8 * WEEK).date(), "stop": origins[-1].date()}).all())
    records = []
    for origin in origins:
        counts = [history.get((origin - n * WEEK).date(), 0) for n in range(8, 0, -1)]
        records.append({"run": run_id, "origin": origin, "forecast": weekly_forecast(model, counts, origin),
                        "method": model["method"], "version": model["version"]})
    conn.execute(text("""
        INSERT INTO replay.weekly_forecasts (run_id,origin,forecast,method,model_version)
        VALUES (:run,:origin,:forecast,:method,:version) ON CONFLICT (run_id,origin) DO NOTHING
    """), records)


def pinned_policy(conn, run_id, run):
    if run["planning_model"] is not None:
        return run["planning_model"]
    # Older runs already showed the previous-week baseline up to their current clock.
    issue_weeks(conn, run_id, run["seller_id"], BASELINE, START, run["clock"])
    model = planning_policy(conn, run["seller_id"])
    conn.execute(text("UPDATE replay.runs SET planning_model=CAST(:model AS jsonb) WHERE run_id=:id"),
                 {"id": run_id, "model": json.dumps(model)})
    return model


@router.get("/planning/companies")
def planning_companies():
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT seller_id, city, state, regular FROM m3.planning_companies
            ORDER BY regular DESC, training_orders DESC, seller_id
        """)).mappings()
        return [dict(row) for row in rows]


class ForecastWeek(BaseModel):
    origin: datetime
    week_end: datetime
    forecast: float
    method: str
    model_version: str
    actual: int | None
    difference: float | None


class WeeklyPlan(BaseModel):
    clock: datetime
    seller_id: str | None
    method: str
    model_version: str
    weeks: list[ForecastWeek]


@router.get("/runs/{run_id}/planning/weekly", response_model=WeeklyPlan)
def weekly_forecasts(run_id: UUID):
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        model = pinned_policy(conn, run_id, run)
        rows = conn.execute(text("""
            WITH visible AS (
                SELECT f.origin, f.origin + interval '1 week' AS week_end, f.forecast, f.method, f.model_version,
                       CASE WHEN f.origin + interval '1 week' <= :clock THEN coalesce(w.orders,0) END AS actual
                FROM replay.weekly_forecasts f LEFT JOIN m3.company_weeks w
                  ON w.monday=f.origin::date AND w.seller_id IS NOT DISTINCT FROM CAST(:company AS text)
                  AND f.origin + interval '1 week' <= :clock
                WHERE f.run_id=:id AND f.origin <= :clock
            )
            SELECT *, actual - forecast AS difference FROM visible ORDER BY origin DESC
        """), {"id": run_id, "clock": run["clock"], "company": run["seller_id"]}).mappings()
        return {"clock": run["clock"], "seller_id": run["seller_id"], "method": model["method"],
                "model_version": model["version"], "weeks": [dict(row) for row in rows]}
