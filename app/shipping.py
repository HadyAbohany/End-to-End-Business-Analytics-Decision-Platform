from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import text

from .database import engine
from .state import get_run

router = APIRouter(tags=["Shipping"])


@router.get("/runs/{run_id}/orders")
def orders(run_id: UUID, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        rows = conn.execute(text("""
            SELECT p.order_id, p.purchased_at, p.probability, d.is_late
            FROM replay.predictions p
            LEFT JOIN analytics.delivery_outcomes d ON d.order_id = p.order_id
                 AND d.order_delivered_customer_date < :clock
            WHERE p.run_id = :id AND p.purchased_at < :clock
            ORDER BY p.purchased_at, p.order_id LIMIT :limit OFFSET :offset
        """), {"id": run_id, "clock": run["clock"], "limit": limit, "offset": offset}).mappings().all()
    return {"clock": run["clock"], "orders": [dict(row) for row in rows]}


@router.get("/runs/{run_id}/shipping/queue")
def shipping_queue(run_id: UUID, limit: int = Query(50, ge=1, le=500)):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        result = conn.execute(text("""
            SELECT p.order_id, p.purchased_at, p.probability
            FROM replay.predictions p
            LEFT JOIN analytics.delivery_outcomes d ON d.order_id=p.order_id
                AND d.order_delivered_customer_date >= p.purchased_at
                AND d.order_delivered_customer_date < :clock
            WHERE p.run_id=:id AND p.purchased_at < :clock AND d.order_id IS NULL
            ORDER BY p.probability DESC, p.order_id LIMIT :limit
        """), {"id": run_id, "clock": run["clock"], "limit": limit}).mappings()
        return {"clock": run["clock"], "orders": [dict(row) for row in result]}
