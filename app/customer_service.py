from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import text

from .database import engine
from .state import LAST_PURCHASE, get_run

router = APIRouter(tags=["Customer service"])


@router.get("/runs/{run_id}/customer-service/awaiting-review")
def awaiting_review(run_id: UUID, limit: int = Query(50, ge=1, le=500)):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        clock = run["clock"]
        rows = conn.execute(text("""
            SELECT o.order_id, o.order_delivered_customer_date AS delivered_at,
                   o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date AS is_late
            FROM raw.orders o
            WHERE o.order_purchase_timestamp < :stop AND replay.in_company(o.order_id,:company)
              AND o.order_delivered_customer_date >= o.order_purchase_timestamp
              AND o.order_delivered_customer_date < :clock
              AND NOT EXISTS (
                  SELECT 1 FROM raw.order_reviews r WHERE r.order_id=o.order_id
                    AND r.review_answer_timestamp >= o.order_purchase_timestamp
                    AND r.review_answer_timestamp < :clock
              )
            ORDER BY delivered_at DESC, o.order_id LIMIT :limit
        """), {"clock": clock, "stop": LAST_PURCHASE, "company": run["seller_id"], "limit": limit}).mappings()
        return {"clock": clock, "orders": [dict(row) for row in rows]}
