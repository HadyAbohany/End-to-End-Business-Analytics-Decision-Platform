"""Retrospective marketplace reporting. Operational queues use their own replay clocks."""
from bisect import bisect_right
from datetime import date, timedelta
from statistics import median
from typing import Literal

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


@router.get("/analytics/product-intelligence")
def product_intelligence():
    """Sales and first order ratings for the delivered 2017 purchase cohort."""
    with engine.connect() as conn:
        report = conn.execute(text("""
            WITH first_reviews AS (
                SELECT DISTINCT ON (order_id) order_id, review_score
                FROM raw.order_reviews WHERE review_answer_timestamp IS NOT NULL
                ORDER BY order_id, review_answer_timestamp, review_id
            ), cohort AS (
                SELECT o.order_id, extract(month FROM o.order_purchase_timestamp)::int AS month,
                       r.review_score
                FROM raw.orders o LEFT JOIN first_reviews r USING (order_id)
                WHERE o.order_status = 'delivered'
                  AND o.order_purchase_timestamp >= DATE '2017-01-01'
                  AND o.order_purchase_timestamp < DATE '2018-01-01'
            ), order_categories AS (
                SELECT c.order_id, c.month, c.review_score,
                       coalesce(i.product_category_name_english, 'unclassified') AS category,
                       sum(i.price) AS sales
                FROM cohort c JOIN analytics.item_details i USING (order_id)
                GROUP BY c.order_id, c.month, c.review_score, i.product_category_name_english
            ), months AS (
                SELECT category, month, sum(sales) AS sales, count(*) AS orders,
                       sum(review_score) AS score_sum, count(review_score) AS reviews
                FROM order_categories GROUP BY category, month
            ), leaders AS (
                SELECT category, sum(sales) AS sales, sum(orders)::int AS orders,
                       sum(score_sum) / nullif(sum(reviews), 0) AS rating,
                       sum(reviews)::int AS reviews
                FROM months GROUP BY category ORDER BY sales DESC, category LIMIT 8
            ), categories AS (
                SELECT l.*, ARRAY(
                    SELECT coalesce(m.sales, 0) FROM generate_series(1, 12) AS calendar(month)
                    LEFT JOIN months m ON m.category=l.category AND m.month=calendar.month
                    ORDER BY calendar.month
                ) AS monthly FROM leaders l
            )
            SELECT count(*) AS orders, count(review_score) AS reviews, avg(review_score) AS rating,
                   coalesce((SELECT sum(sales) FROM months), 0) AS sales,
                   coalesce((SELECT json_agg(c ORDER BY sales DESC, category) FROM categories c), '[]') AS top
            FROM cohort
        """)).mappings().one()
    return dict(report)


@router.get("/analytics/customer-retention")
def customer_retention():
    """2017 first-purchase cohorts with 180 days of follow-up from each purchase."""
    with engine.connect() as conn:
        groups = conn.execute(text("""
            WITH sequenced AS (
                SELECT o.order_purchase_timestamp AS purchased_at,
                       row_number() OVER history AS purchase_number,
                       lead(o.order_purchase_timestamp) OVER history AS next_purchase
                FROM raw.orders o JOIN raw.customers c USING (customer_id)
                WHERE o.order_status = 'delivered'
                WINDOW history AS (PARTITION BY c.customer_unique_id
                                   ORDER BY o.order_purchase_timestamp, o.order_id)
            ), first_purchases AS (
                SELECT extract(month FROM purchased_at)::int AS month,
                       extract(epoch FROM next_purchase - purchased_at)::double precision AS seconds
                FROM sequenced
                WHERE purchase_number = 1 AND purchased_at >= DATE '2017-01-01'
                  AND purchased_at < DATE '2018-01-01'
            )
            SELECT month, count(*) AS customers,
                   array_agg(seconds ORDER BY seconds) FILTER (WHERE seconds <= 180 * 86400) AS returns
            FROM first_purchases GROUP BY GROUPING SETS ((month), ()) ORDER BY month
        """)).mappings().all()

    months = []
    for group in groups:
        returns = group["returns"] or []
        curve = [bisect_right(returns, day * 86400) for day in range(181)]
        bounds = [0] + [curve[day] for day in (7, 30, 60, 90, 180)]
        summary = {
            "n": group["customers"], "curve": curve,
            "bins": [high - low for low, high in zip(bounds, bounds[1:])],
            "median": median(returns) / 86400 if returns else None,
        }
        if group["month"] is None:
            overall = summary
        else:
            months.append({"month": group["month"], **summary})
    return {"all": overall, "months": months}


@router.get("/analytics/payments-installments")
def payments_installments():
    """Payment mix and order-level installment values for delivered purchases in 2017."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            WITH payments AS (
                SELECT p.order_id, p.payment_type, p.payment_installments, (p.payment_value * 100)::bigint AS cents
                FROM raw.orders o JOIN raw.order_payments p USING (order_id)
                WHERE o.order_status = 'delivered' AND p.payment_value > 0 AND p.payment_type <> 'not_defined'
                  AND o.order_purchase_timestamp >= DATE '2017-01-01'
                  AND o.order_purchase_timestamp < DATE '2018-01-01'
            ), baskets AS (
                SELECT order_id, sum(cents) AS cents, array_agg(DISTINCT payment_type ORDER BY payment_type) AS types,
                       CASE WHEN min(payment_installments) = max(payment_installments)
                            AND count(payment_installments) = count(*) THEN min(payment_installments) END AS plan
                FROM payments GROUP BY order_id
            ), methods AS (
                SELECT payment_type AS key, sum(cents) AS cents, count(DISTINCT order_id) AS orders
                FROM payments GROUP BY payment_type
            ), tiers AS (
                SELECT plan, count(*) AS orders, sum(cents) AS cents
                FROM baskets WHERE types = ARRAY['credit_card'] AND plan > 0 GROUP BY plan
            ), combinations AS (
                SELECT types, count(*) AS orders FROM baskets WHERE cardinality(types) > 1 GROUP BY types
            )
            SELECT coalesce(sum(cents), 0)::bigint AS paid, count(*) AS orders,
                   count(*) FILTER (WHERE cardinality(types) > 1) AS mixed,
                   coalesce((SELECT json_agg(m ORDER BY cents DESC, key) FROM methods m), '[]') AS methods,
                   coalesce((SELECT json_agg(t ORDER BY plan) FROM tiers t), '[]') AS tiers,
                   coalesce((SELECT json_agg(c ORDER BY orders DESC, types) FROM combinations c), '[]') AS combos
            FROM baskets
        """)).mappings().one()
    return dict(result)


@router.get("/analytics/seller-scorecards")
def seller_scorecards():
    """Seller-level observations and distinct peer order counts for the 2017 report."""
    with engine.connect() as conn:
        rows = conn.execute(text("""
            WITH items AS (
                SELECT o.order_id, i.seller_id, extract(month FROM o.order_purchase_timestamp)::int AS month,
                       o.order_delivered_customer_date::date <= o.order_estimated_delivery_date::date AS on_time,
                       coalesce(i.product_category_name_english, 'Unclassified') AS category,
                       (i.price * 100)::bigint AS cents
                FROM raw.orders o JOIN analytics.item_details i USING (order_id)
                WHERE o.order_status='delivered' AND o.order_purchase_timestamp >= DATE '2017-01-01'
                  AND o.order_purchase_timestamp < DATE '2018-01-01'
            ), primary_categories AS (
                SELECT DISTINCT ON (seller_id) seller_id, category FROM items
                GROUP BY seller_id, category ORDER BY seller_id, sum(cents) DESC, category COLLATE "C"
            ), first_reviews AS (
                SELECT DISTINCT ON (order_id) order_id, review_score FROM raw.order_reviews
                WHERE review_answer_timestamp IS NOT NULL AND review_score IS NOT NULL
                ORDER BY order_id, review_answer_timestamp, review_id
            ), seller_orders AS (
                SELECT seller_id, order_id, month, on_time, sum(cents) AS sales
                FROM items GROUP BY seller_id, order_id, month, on_time
            ), observations AS (
                SELECT so.*, p.category, r.review_score,
                       count(*) OVER (PARTITION BY p.category, so.order_id) = 1 AS exclusive
                FROM seller_orders so JOIN primary_categories p USING (seller_id)
                LEFT JOIN first_reviews r USING (order_id)
            ), category_counts AS (
                SELECT category, count(DISTINCT order_id) AS orders,
                       count(DISTINCT order_id) FILTER (WHERE on_time IS NOT NULL) AS dated,
                       count(DISTINCT order_id) FILTER (WHERE review_score IS NOT NULL) AS rated
                FROM observations GROUP BY category
            ), monthly AS (
                SELECT seller_id, month, sum(sales) AS sales FROM seller_orders GROUP BY seller_id, month
            ), trends AS (
                SELECT seller_id, json_object_agg(month, sales) AS amounts FROM monthly GROUP BY seller_id
            ), scores AS (
                SELECT seller_id, category, sum(sales)::bigint AS sales, count(*) AS orders,
                       count(on_time) AS dated, count(*) FILTER (WHERE on_time) AS on_time,
                       count(review_score) AS rated,
                       ARRAY[count(*) FILTER (WHERE review_score=1), count(*) FILTER (WHERE review_score=2),
                             count(*) FILTER (WHERE review_score=3), count(*) FILTER (WHERE review_score=4),
                             count(*) FILTER (WHERE review_score=5)] AS stars,
                       count(*) FILTER (WHERE exclusive) AS exclusive_orders,
                       count(on_time) FILTER (WHERE exclusive) AS exclusive_dated,
                       count(review_score) FILTER (WHERE exclusive) AS exclusive_rated
                FROM observations GROUP BY seller_id, category
            )
            SELECT s.seller_id AS id, g.seller_city AS city, g.seller_state AS state, s.category, s.sales,
                   s.orders, s.dated, s.on_time, s.rated, s.stars, t.amounts,
                   c.orders-s.exclusive_orders AS peer_orders, c.dated-s.exclusive_dated AS peer_dated,
                   c.rated-s.exclusive_rated AS peer_rated
            FROM scores s JOIN category_counts c USING (category)
            JOIN trends t USING (seller_id) JOIN raw.sellers g USING (seller_id)
            ORDER BY s.sales DESC, s.seller_id
        """)).mappings().all()
    sellers = []
    for row in rows:
        seller = dict(row)
        amounts = seller.pop("amounts")
        seller["monthly"] = [amounts.get(str(month), 0) for month in range(1, 13)]
        sellers.append(seller)
    return {"sellers": sellers}


MARKET_ITEMS = """
WITH items AS (
    SELECT o.order_id, c.customer_state AS buyer, i.seller_state AS seller,
           coalesce(i.product_category_name_english, 'unclassified') AS category,
           extract(month FROM o.order_purchase_timestamp)::int AS month,
           i.price, i.freight_value
    FROM raw.orders o JOIN raw.customers c USING (customer_id)
    JOIN analytics.item_details i USING (order_id)
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp >= DATE '2017-01-01'
      AND o.order_purchase_timestamp < DATE '2018-01-01'
)
"""


def freight_by_category():
    """Group selected items by order before comparing freight across state lines."""
    with engine.connect() as conn:
        rows = conn.execute(text(MARKET_ITEMS + """
            , baskets AS (
                SELECT coalesce(category, 'all') AS category, order_id, month,
                       bool_or(buyer <> seller) AS interstate,
                       sum(freight_value) AS freight, sum(price) AS product_value
                FROM items
                GROUP BY order_id, month, ROLLUP(category)
            )
            SELECT category, month, interstate, count(*) AS orders,
                   (sum(freight) * 100)::bigint AS freight_cents,
                   (sum(product_value) * 100)::bigint AS product_cents
            FROM baskets GROUP BY category, month, interstate
            ORDER BY category, month, interstate
        """)).mappings().all()
    report = {}
    for row in rows:
        entry = dict(row)
        report.setdefault(entry.pop("category"), []).append(entry)
    return report


@router.get("/analytics/market-explorer")
def market_explorer(view: Literal["geography", "freight"] = "geography"):
    """Marketplace geography and freight for delivered Olist purchases in 2017."""
    if view == "freight":
        return freight_by_category()
    with engine.connect() as conn:
        rows = conn.execute(text(MARKET_ITEMS + """
            SELECT coalesce(category, 'all') AS category, buyer, seller,
                   count(DISTINCT order_id) AS orders,
                   count(DISTINCT order_id) FILTER (WHERE buyer <> seller) AS interstate
            FROM items
            GROUP BY ROLLUP(category), GROUPING SETS ((), (buyer), (seller), (seller, buyer))
            ORDER BY orders DESC, seller, buyer
        """)).mappings().all()

    report = {}
    for row in rows:
        category = report.setdefault(row["category"], {"buyers": {}, "sellers": {}, "routes": []})
        buyer, seller, orders = row["buyer"], row["seller"], row["orders"]
        if buyer is None and seller is None:
            category.update(orders=orders, interstate=row["interstate"])
        elif seller is None:
            category["buyers"][buyer] = orders
        elif buyer is None:
            category["sellers"][seller] = orders
        elif buyer != seller and len(category["routes"]) < 5:
            category["routes"].append({"seller": seller, "buyer": buyer, "orders": orders})
    return report
