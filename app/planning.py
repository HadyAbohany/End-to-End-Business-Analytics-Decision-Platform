from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import text

from .database import engine
from .state import get_run

router = APIRouter(tags=["Weekly planning"])


@router.get("/runs/{run_id}/planning/weekly")
def weekly_forecasts(run_id: UUID):
    with engine.begin() as conn:
        clock = get_run(conn, run_id)["clock"]
        rows = conn.execute(text("""
            WITH weeks AS (
                SELECT generate_series(timestamp '2018-06-04',
                    least(timestamp '2018-08-20', CAST(:clock AS timestamp)),
                    interval '1 week') AS origin
            )
            SELECT origin, origin + interval '1 week' AS week_end,
                (SELECT count(*) FROM raw.orders
                 WHERE order_purchase_timestamp >= origin - interval '1 week'
                   AND order_purchase_timestamp < origin) AS forecast,
                CASE WHEN origin + interval '1 week' <= :clock
                    THEN (SELECT count(*) FROM raw.orders WHERE order_purchase_timestamp >= origin
                          AND order_purchase_timestamp < origin + interval '1 week')
                END AS actual
            FROM weeks ORDER BY origin DESC
        """), {"clock": clock}).mappings()
        return {"clock": clock, "method": "previous_complete_week", "weeks": [dict(r) for r in rows]}
