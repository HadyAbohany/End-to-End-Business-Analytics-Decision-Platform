from datetime import datetime
from typing import Literal
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from .cx_scoring import enable_cx
from .database import engine
from .model_client import cx_waiting_risk
from .state import get_run

router = APIRouter(tags=["Customer service"])
Tab = Literal["new", "following", "history"]
Ranking = Literal["delivery", "waiting"]
WAITING_VERSION = "cx-waiting-v1-06479d044357"
WAITING_FIELDS = ["order_id", "delay_days", "delivery_days", "handoff_days", "seller_count",
                  "item_count", "product_count", "item_value", "freight", "waiting_days"]


class FollowUp(BaseModel):
    order_id: str
    seller_ids: list[str]
    delivered_at: datetime
    scored_at: datetime
    probability: float
    priority_probability: float | None = None
    delay_days: int | None
    is_late: bool | None
    waiting_days: int
    answered_at: datetime | None
    review_score: int | None
    status: str | None
    note: str | None
    section: Tab


class Workspace(BaseModel):
    clock: datetime
    seller_id: str | None
    filter_seller_id: str | None
    model_version: str
    ranking_version: str
    counts: dict[str, int]
    waiting_buckets: list[int]
    first_reviews: list[int]
    answered: int
    total_scored: int
    orders: list[FollowUp]


def read_workspace(run_id, tab, limit, offset, ranking="delivery", seller_id=None):
    rerank = ranking == "waiting" and tab in ("new", "following")
    extra_fields = ("d.delivery_days, d.handoff_days, d.seller_count, d.item_count, "
                    "d.product_count, d.item_value, d.freight,") if rerank else ""
    with engine.begin() as conn:
        run = get_run(conn, run_id, lock=True)
        if seller_id and run["seller_id"] not in (None, seller_id):
            raise HTTPException(422, "Seller filter is outside this run.")
        if seller_id and not conn.scalar(text("SELECT 1 FROM raw.sellers WHERE seller_id=:seller"), {"seller": seller_id}):
            raise HTTPException(404, "Unknown seller.")
        version = enable_cx(conn, run_id, run)
        result = conn.execute(text(f"""
            WITH visible AS (
                SELECT p.order_id, d.delivered_at, p.scored_at, p.probability, d.delay_days,
                       {extra_fields} d.delay_days > 0 AS is_late, c.status, c.note,
                       CASE WHEN d.answered_at < :clock THEN d.answered_at END AS answered_at,
                       CASE WHEN d.answered_at < :clock THEN d.review_score END AS review_score,
                       floor(extract(epoch FROM least(d.answered_at, :clock) - d.delivered_at)/86400)::int AS waiting_days,
                       CASE WHEN d.answered_at < :clock OR c.status='closed' THEN 'history'
                            WHEN c.status='acknowledged' THEN 'following' ELSE 'new' END AS section
                FROM replay.cx_predictions p JOIN m2.deliveries d USING(order_id)
                LEFT JOIN replay.cases c ON c.run_id=p.run_id AND c.order_id=p.order_id AND c.team='cx'
                WHERE p.run_id=:id AND d.delivered_at < :clock
                  AND replay.in_company(d.order_id, :seller)
            ), page AS (
                SELECT * FROM visible
                WHERE section=:tab OR (:tab='awaiting' AND answered_at IS NULL)
                ORDER BY probability DESC, delivered_at, order_id LIMIT :limit OFFSET :offset
            )
            SELECT ARRAY(SELECT count(*) FILTER (WHERE section <> 'history' AND
                          CASE WHEN waiting_days<=2 THEN 0 WHEN waiting_days<=7 THEN 1
                               WHEN waiting_days<=14 THEN 2 ELSE 3 END = bucket)
                          FROM generate_series(0,3) AS bucket LEFT JOIN visible ON true
                          GROUP BY bucket ORDER BY bucket) AS waiting_buckets,
                   ARRAY(SELECT count(review_score) FROM generate_series(1,5) AS star
                          LEFT JOIN visible ON review_score=star GROUP BY star ORDER BY star) AS first_reviews,
                   count(*) AS total_scored, count(answered_at) AS answered,
                   count(*) FILTER (WHERE section='new') AS new,
                   count(*) FILTER (WHERE section='following') AS following,
                   count(*) FILTER (WHERE section='history') AS history,
                   coalesce((SELECT jsonb_agg(to_jsonb(page) ORDER BY probability DESC, delivered_at, order_id)
                             FROM page), '[]'::jsonb) AS orders FROM visible
        """), {"id": run_id, "clock": run["clock"], "tab": tab, "seller": seller_id, "limit": None if rerank else limit,
               "offset": 0 if rerank else offset}).mappings().one()
        orders = result["orders"]
        if rerank and orders:
            features = pd.DataFrame(orders)[WAITING_FIELDS]
            scores = cx_waiting_risk(features, WAITING_VERSION)
            for order, score in zip(orders, scores, strict=True):
                order["priority_probability"] = score
            orders.sort(key=lambda order: (-order["priority_probability"], order["delivered_at"], order["order_id"]))
            orders = orders[offset:offset + limit]
        if orders:
            sellers = dict(conn.execute(text("""
                SELECT order_id, array_agg(DISTINCT seller_id ORDER BY seller_id)
                FROM raw.order_items WHERE order_id = ANY(:ids) AND seller_id IS NOT NULL GROUP BY order_id
            """), {"ids": [order["order_id"] for order in orders]}).all())
            for order in orders:
                order["seller_ids"] = sellers.get(order["order_id"], [])
        return {"clock": run["clock"], "seller_id": run["seller_id"], "model_version": version,
                "filter_seller_id": seller_id, "waiting_buckets": result["waiting_buckets"],
                "first_reviews": result["first_reviews"],
                "ranking_version": WAITING_VERSION if rerank else version,
                "total_scored": result["total_scored"], "answered": result["answered"], "orders": orders,
                "counts": {key: result[key] for key in ("new", "following", "history")}}


@router.get("/runs/{run_id}/customer-service/workspace", response_model=Workspace)
def workspace(run_id: UUID, tab: Tab = "new", limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
              ranking: Ranking = "delivery", seller_id: str | None = Query(None, min_length=1)):
    """Page the full company queue by descending negative-review risk at the replay clock."""
    return read_workspace(run_id, tab, limit, offset, ranking, seller_id)


@router.get("/runs/{run_id}/customer-service/awaiting-review", response_model=Workspace)
def awaiting_review(run_id: UUID, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    """Delivered orders still awaiting an answer, including those with an existing team action."""
    return read_workspace(run_id, "awaiting", limit, offset)
