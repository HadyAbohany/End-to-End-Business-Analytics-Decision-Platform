from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from .database import engine
from .state import LAST_PURCHASE, get_run

router = APIRouter(tags=["Operations"])


@router.get("/runs/{run_id}/kpis")
def kpis(run_id: UUID):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        clock = run["clock"]
        result = conn.execute(text("""
            SELECT count(*) AS purchases, sum(CASE WHEN CAST(:company AS text) IS NULL THEN s.item_value ELSE (
                       SELECT sum(i.price) FROM raw.order_items i
                       WHERE i.order_id=s.order_id AND i.seller_id=:company) END) AS merchandise_value,
                   count(d.is_late) AS labeled_deliveries,
                   count(*) FILTER (WHERE d.is_late) AS late_deliveries,
                   avg(d.is_late::int) AS late_rate
            FROM analytics.order_summary s
            LEFT JOIN analytics.delivery_outcomes d ON d.order_id=s.order_id
                 AND d.order_delivered_customer_date < :clock
            WHERE s.order_purchase_timestamp < :stop AND replay.in_company(s.order_id,:company)
        """), {"clock": clock, "stop": min(clock, LAST_PURCHASE), "company": run["seller_id"]}).mappings().one()
        return {"clock": clock, **dict(result)}


@router.get("/runs/{run_id}/orders/{order_id}")
def order_timeline(run_id: UUID, order_id: str):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        clock = run["clock"]
        params = {"id": order_id, "clock": clock, "stop": min(clock, LAST_PURCHASE), "company": run["seller_id"]}
        visible = conn.scalar(text("""SELECT 1 FROM raw.orders
            WHERE order_id=:id AND order_purchase_timestamp < :stop AND replay.in_company(order_id,:company)"""), params)
        if not visible:
            raise HTTPException(404, "Order is not visible at the current clock.")
        events = conn.execute(text("""
            SELECT event_type, event_time FROM analytics.business_events
            WHERE order_id=:id AND event_time < :clock ORDER BY event_time, event_type, source_key
        """), params).mappings()
        timeline = [dict(e) for e in events]
        risk = conn.scalar(text("""
            SELECT probability FROM replay.predictions
            WHERE run_id=:run AND order_id=:id AND purchased_at < :clock
        """), {**params, "run": run_id})
        label = conn.scalar(text("""
            SELECT is_late FROM analytics.delivery_outcomes
            WHERE order_id=:id AND order_delivered_customer_date < :clock
        """), params)
        return {"order_id": order_id, "clock": clock, "events": timeline,
                "probability": risk, "is_late": label}


@router.get("/runs/{run_id}/model-health")
def model_health(run_id: UUID):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        row = conn.execute(text("""
            SELECT count(*) AS scored, count(d.is_late) AS labeled,
                   avg(power(p.probability - d.is_late::int, 2)) AS brier
            FROM replay.predictions p LEFT JOIN analytics.delivery_outcomes d
              ON p.order_id=d.order_id AND d.order_delivered_customer_date < :clock
            WHERE p.run_id=:id AND p.purchased_at < :clock
        """), {"clock": run["clock"], "id": run_id}).mappings().one()
        return {"clock": run["clock"], "model_version": run["model"]["version"], **dict(row)}
