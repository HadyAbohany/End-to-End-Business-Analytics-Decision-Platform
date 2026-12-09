CREATE SCHEMA IF NOT EXISTS m2;
-- One row per eligible delivery, with a separate first-answer time for as-of reads.
CREATE MATERIALIZED VIEW IF NOT EXISTS m2.deliveries AS
WITH first_answer AS (
    SELECT DISTINCT ON (r.order_id) r.order_id, r.review_answer_timestamp AS answered_at, r.review_score
    FROM raw.order_reviews r JOIN raw.orders o USING(order_id)
    WHERE r.review_answer_timestamp >= o.order_purchase_timestamp
    ORDER BY r.order_id, r.review_answer_timestamp, r.review_id
), baskets AS (
    SELECT order_id, count(*)::int AS item_count, count(DISTINCT seller_id)::int AS seller_count,
           count(DISTINCT product_id)::int AS product_count, sum(price)::float8 AS item_value,
           sum(freight_value)::float8 AS freight
    FROM raw.order_items GROUP BY order_id
)
SELECT o.order_id, o.order_purchase_timestamp AS purchased_at, o.order_delivered_customer_date AS delivered_at,
       o.order_delivered_customer_date::date - o.order_estimated_delivery_date::date AS delay_days,
       extract(epoch FROM o.order_delivered_customer_date-o.order_purchase_timestamp)::float8/86400 AS delivery_days,
       CASE WHEN o.order_delivered_carrier_date BETWEEN o.order_purchase_timestamp AND o.order_delivered_customer_date
            THEN extract(epoch FROM o.order_delivered_carrier_date-o.order_purchase_timestamp)::float8/86400 END AS handoff_days,
       coalesce(b.item_count,0) AS item_count, coalesce(b.seller_count,0) AS seller_count,
       coalesce(b.product_count,0) AS product_count, b.item_value, b.freight, a.answered_at, a.review_score
FROM raw.orders o LEFT JOIN baskets b USING(order_id) LEFT JOIN first_answer a USING(order_id)
WHERE o.order_delivered_customer_date >= o.order_purchase_timestamp
  AND (a.answered_at IS NULL OR a.answered_at > o.order_delivered_customer_date)
WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS cx_delivery_order ON m2.deliveries(order_id);
CREATE INDEX IF NOT EXISTS cx_delivery_time ON m2.deliveries(delivered_at);
REFRESH MATERIALIZED VIEW m2.deliveries;

ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS cx_version text;
CREATE TABLE IF NOT EXISTS replay.cx_predictions (
    run_id uuid REFERENCES replay.runs ON DELETE CASCADE,
    order_id text NOT NULL,
    scored_at timestamp NOT NULL,
    probability double precision NOT NULL CHECK (probability BETWEEN 0 AND 1),
    PRIMARY KEY (run_id, order_id)
);
