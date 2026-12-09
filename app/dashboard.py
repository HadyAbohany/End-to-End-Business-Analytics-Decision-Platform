"""Retrospective marketplace reporting. Operational queues use their own replay clocks."""
from datetime import date, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import text

from .database import engine

router = APIRouter(tags=["Historical analytics"])


@router.get("/analytics/executive")
def executive(start: date = date(2018, 6, 4), state: str | None = Query(None, pattern="^[A-Z]{2}$")):
    params = {"prior": start - timedelta(days=7), "start": start,
              "end": start + timedelta(days=7), "state": state}
    with engine.begin() as conn:
        daily_states = conn.execute(text("""
            SELECT s.order_purchase_timestamp::date AS day, s.customer_state AS state,
                   count(*) AS orders, count(s.item_value) AS priced, coalesce(sum(s.item_value),0) AS sales,
                   count(d.is_late) AS delivered, count(*) FILTER (WHERE d.is_late) AS late
            FROM analytics.order_summary s JOIN analytics.delivery_outcomes d USING (order_id)
            WHERE s.order_purchase_timestamp >= :prior AND s.order_purchase_timestamp < :end
            GROUP BY 1,2 ORDER BY 1,2
        """), params).mappings().all()
        categories = conn.execute(text("""
            SELECT coalesce(i.product_category_name_english,'Unclassified') AS category, sum(i.price) AS sales
            FROM raw.orders o JOIN raw.customers c USING (customer_id) JOIN analytics.item_details i USING (order_id)
            WHERE o.order_purchase_timestamp >= :start AND o.order_purchase_timestamp < :end
              AND (CAST(:state AS text) IS NULL OR c.customer_state=:state)
            GROUP BY 1 ORDER BY sales DESC, category LIMIT 5
        """), params).mappings().all()
    return {"start": start, "daily_states": daily_states, "categories": categories}


@router.get("/analytics/shipping-performance")
def shipping_performance(start: date = date(2018, 6, 4)):
    with engine.begin() as conn:
        return conn.execute(text("""
            SELECT d.order_delivered_customer_date::date AS day, c.customer_state AS state,
                   count(*) AS delivered, count(*) FILTER (WHERE d.is_late) AS late
            FROM analytics.delivery_outcomes d JOIN raw.orders o USING (order_id)
            JOIN raw.customers c USING (customer_id)
            WHERE d.is_late IS NOT NULL AND d.order_delivered_customer_date >= :prior
              AND d.order_delivered_customer_date < :end GROUP BY 1,2 ORDER BY 1,2
        """), {"prior": start - timedelta(days=7), "end": start + timedelta(days=7)}).mappings().all()
