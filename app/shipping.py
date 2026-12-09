from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from .database import engine
from .state import get_run

router = APIRouter(tags=["Shipping"])


class Company(BaseModel):
    seller_id: str
    city: str | None
    state: str | None


class ShippingOrder(BaseModel):
    order_id: str
    seller_ids: list[str]
    purchased_at: datetime
    probability: float
    promised_date: date | None
    promised_days: int | None
    lane_mean_days: float | None
    customer_state: str | None
    seller_count: int
    delivered_at: datetime | None
    is_late: bool | None
    status: str | None
    note: str | None
    section: Literal["new", "following", "history"]
    position: int


class ShippingWorkspace(BaseModel):
    clock: datetime
    model_version: str
    seller_id: str | None
    filter_seller_id: str | None
    counts: dict[str, int]
    orders: list[ShippingOrder]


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
              AND NOT EXISTS (SELECT 1 FROM replay.cases c WHERE c.run_id=p.run_id
                  AND c.order_id=p.order_id AND c.team='shipping' AND c.status='closed')
            ORDER BY p.probability DESC, p.order_id LIMIT :limit
        """), {"id": run_id, "clock": run["clock"], "limit": limit}).mappings()
        return {"clock": run["clock"], "orders": [dict(row) for row in result]}


@router.get("/companies", tags=["Companies"], response_model=list[Company])
@router.get("/shipping/companies", response_model=list[Company])
def companies():
    """Order sellers by completed historical purchase volume before the replay starts."""
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT s.seller_id, s.seller_city AS city, s.seller_state AS state
            FROM raw.sellers s LEFT JOIN (
                SELECT i.seller_id, count(DISTINCT i.order_id) AS n
                FROM raw.order_items i JOIN raw.orders o USING(order_id)
                WHERE o.order_purchase_timestamp < '2018-06-01' GROUP BY i.seller_id
            ) past USING(seller_id)
            ORDER BY past.n DESC NULLS LAST, s.seller_id
        """)).mappings()
        return [dict(row) for row in rows]


@router.get("/runs/{run_id}/shipping/workspace", response_model=ShippingWorkspace)
def workspace(run_id: UUID, tab: Literal["new", "following", "history"] = "new",
              limit: int = Query(10, ge=1, le=100), offset: int = Query(0, ge=0),
              seller_id: str | None = Query(None, min_length=1), scope: Literal["all", "assigned"] = "all"):
    with engine.begin() as conn:
        run = get_run(conn, run_id)
        if seller_id and run["seller_id"] not in (None, seller_id):
            raise HTTPException(422, "Seller filter is outside this run.")
        if seller_id and not conn.scalar(text("SELECT 1 FROM raw.sellers WHERE seller_id=:seller"), {"seller": seller_id}):
            raise HTTPException(404, "Unknown seller.")
        # Use the same snapshot for the counts and the page while another client advances.
        params = {"id": run_id, "clock": run["clock"], "tab": tab, "limit": limit, "offset": offset,
                  "seller": seller_id, "assigned": scope == "assigned"}
        base = """
            WITH visible AS (
              SELECT p.order_id,p.purchased_at,p.probability,f.promised_date,
                     f.promised_days,f.lane_mean_days,f.customer_state,f.seller_count,
                     d.order_delivered_customer_date AS delivered_at,d.is_late,
                     c.status,c.note,
                     CASE WHEN d.order_id IS NOT NULL OR c.status='closed' THEN 'history'
                          WHEN c.status='acknowledged' THEN 'following' ELSE 'new' END AS section
              FROM replay.predictions p JOIN m1.shipping_checkout f USING(order_id)
              LEFT JOIN analytics.delivery_outcomes d ON d.order_id=p.order_id
                   AND d.order_delivered_customer_date >= p.purchased_at
                   AND d.order_delivered_customer_date < :clock
              LEFT JOIN replay.cases c ON c.run_id=p.run_id AND c.order_id=p.order_id
                   AND c.team='shipping' AND c.updated_at<=:clock
              WHERE p.run_id=:id AND p.purchased_at<:clock
                AND (NOT :assigned OR f.seller_count > 0)
                AND replay.in_company(p.order_id, :seller)
            )
        """
        result = conn.execute(text(base + """
            SELECT (SELECT count(*) FROM visible WHERE section='new') AS new,
                   (SELECT count(*) FROM visible WHERE section='following') AS following,
                   (SELECT count(*) FROM visible WHERE section='history') AS history,
                   coalesce((SELECT jsonb_agg(to_jsonb(page) ORDER BY page.position) FROM (
                       SELECT visible.*, ARRAY(SELECT DISTINCT i.seller_id FROM raw.order_items i
                           WHERE i.order_id=visible.order_id AND i.seller_id IS NOT NULL ORDER BY i.seller_id) AS seller_ids,
                           row_number() OVER (ORDER BY probability DESC, order_id) AS position
                       FROM visible WHERE section=:tab
                       ORDER BY probability DESC,order_id LIMIT :limit OFFSET :offset
                   ) page), '[]'::jsonb) AS orders
        """), params).mappings().one()
        return {"clock":run["clock"], "model_version":run["model"]["version"],
                "seller_id":run["seller_id"], "filter_seller_id": seller_id,
                "counts":{key: result[key] for key in ("new","following","history")},
                "orders":result["orders"]}
