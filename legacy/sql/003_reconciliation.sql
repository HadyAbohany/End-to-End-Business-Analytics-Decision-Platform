WITH totals AS (
    SELECT count(*) AS orders, count(DISTINCT order_id) AS unique_orders,
           count(*) FILTER (WHERE item_count = 0) AS without_items,
           sum(item_value) AS item_value, sum(freight_value) AS freight_value
    FROM analytics.order_summary
), payments AS (
    SELECT sum(payment_total) AS payment_value, count(difference) AS matched_orders,
           count(*) FILTER (WHERE abs(difference) > 0.01) AS mismatches
    FROM analytics.payment_reconciliation
), deliveries AS (
    SELECT count(is_late) AS known_deliveries, count(*) FILTER (WHERE is_late) AS late_deliveries
    FROM analytics.delivery_outcomes
), reviews AS (
    SELECT count(*) AS cx_labeled, count(*) FILTER (WHERE negative_review) AS cx_negative
    FROM analytics.delivery_review_outcomes
)
SELECT * FROM totals CROSS JOIN payments CROSS JOIN deliveries CROSS JOIN reviews;
