CREATE SCHEMA IF NOT EXISTS analytics;

-- Order-grain attributes assumed available at placement. No delivery or review outcomes.
CREATE OR REPLACE VIEW analytics.order_summary AS
WITH baskets AS (
    SELECT order_id, count(*) AS item_count, count(DISTINCT seller_id) AS seller_count,
           sum(price) AS item_value, sum(freight_value) AS freight_value
    FROM raw.order_items GROUP BY order_id
)
SELECT o.order_id, o.order_purchase_timestamp, o.order_estimated_delivery_date,
       c.customer_state, coalesce(b.item_count, 0) AS item_count,
       coalesce(b.seller_count, 0) AS seller_count, b.item_value, b.freight_value
FROM raw.orders o JOIN raw.customers c USING (customer_id)
LEFT JOIN baskets b USING (order_id);

CREATE OR REPLACE VIEW analytics.item_details AS
SELECT i.order_id, i.order_item_id, i.product_id, i.seller_id, s.seller_state,
       p.product_category_name, t.product_category_name_english, i.price, i.freight_value
FROM raw.order_items i JOIN raw.sellers s USING (seller_id)
JOIN raw.products p USING (product_id)
LEFT JOIN raw.category_translation t USING (product_category_name);

CREATE OR REPLACE VIEW analytics.payment_reconciliation AS
WITH payments AS (
    SELECT order_id, count(*) AS payment_count, sum(payment_value) AS payment_total
    FROM raw.order_payments GROUP BY order_id
)
SELECT o.order_id, o.item_value, o.freight_value, p.payment_count, p.payment_total,
       p.payment_total - o.item_value - o.freight_value AS difference
FROM analytics.order_summary o LEFT JOIN payments p USING (order_id);

CREATE OR REPLACE VIEW analytics.delivery_outcomes AS
SELECT order_id, order_delivered_customer_date,
       CASE WHEN order_delivered_customer_date >= order_purchase_timestamp
            THEN order_delivered_customer_date::date > order_estimated_delivery_date::date
       END AS is_late
FROM raw.orders;

-- Event key is (order_id, event_type, source_key); review IDs are unique within an order.
CREATE OR REPLACE VIEW analytics.event_audit AS
SELECT o.order_id, e.event_type, o.order_id AS source_key, e.event_time, e.issue
FROM raw.orders o
CROSS JOIN LATERAL (VALUES
    ('OrderPlaced', o.order_purchase_timestamp, NULL::text),
    ('OrderApproved', o.order_approved_at,
        CASE WHEN o.order_approved_at < o.order_purchase_timestamp THEN 'approval_before_purchase' END),
    ('CarrierHandoff', o.order_delivered_carrier_date,
        CASE WHEN o.order_delivered_carrier_date < o.order_purchase_timestamp THEN 'handoff_before_purchase'
             WHEN o.order_delivered_carrier_date < o.order_approved_at THEN 'handoff_before_approval'
             WHEN o.order_delivered_carrier_date > o.order_delivered_customer_date THEN 'handoff_after_delivery' END),
    ('OrderDelivered', o.order_delivered_customer_date,
        CASE WHEN o.order_delivered_customer_date < o.order_purchase_timestamp THEN 'delivery_before_purchase' END)
) e(event_type, event_time, issue)
WHERE e.event_time IS NOT NULL
UNION ALL
SELECT r.order_id, 'ReviewSubmitted', r.review_id, r.review_answer_timestamp,
       CASE WHEN r.review_answer_timestamp < o.order_purchase_timestamp THEN 'review_before_purchase' END
FROM raw.order_reviews r JOIN raw.orders o USING (order_id)
WHERE r.review_answer_timestamp IS NOT NULL;

CREATE OR REPLACE VIEW analytics.business_events AS
SELECT order_id, event_type, source_key, event_time FROM analytics.event_audit WHERE issue IS NULL;

CREATE OR REPLACE VIEW analytics.event_quarantine AS
SELECT * FROM analytics.event_audit WHERE issue IS NOT NULL;

CREATE OR REPLACE VIEW analytics.delivery_review_outcomes AS
WITH first_review AS (
    SELECT DISTINCT ON (r.order_id) r.order_id, r.review_answer_timestamp, r.review_score
    FROM raw.order_reviews r JOIN raw.orders o USING (order_id)
    WHERE r.review_answer_timestamp >= o.order_purchase_timestamp
    ORDER BY r.order_id, r.review_answer_timestamp, r.review_id
)
SELECT o.order_id, f.review_answer_timestamp, f.review_score,
       f.review_score <= 2 AS negative_review
FROM raw.orders o JOIN first_review f USING (order_id)
WHERE o.order_delivered_customer_date >= o.order_purchase_timestamp
  AND f.review_answer_timestamp > o.order_delivered_customer_date;

-- Offline as-of delivery features. A review arriving at the delivery timestamp is already known.
CREATE OR REPLACE VIEW analytics.delivery_features AS
SELECT s.*, d.order_delivered_customer_date AS scored_at,
       extract(epoch FROM d.order_delivered_customer_date - s.order_purchase_timestamp) / 86400 AS elapsed_days,
       d.order_delivered_customer_date::date - s.order_estimated_delivery_date::date AS delay_days
FROM analytics.order_summary s JOIN analytics.delivery_outcomes d USING (order_id)
WHERE d.order_delivered_customer_date >= s.order_purchase_timestamp
  AND NOT EXISTS (
      SELECT 1 FROM raw.order_reviews r WHERE r.order_id = s.order_id
        AND r.review_answer_timestamp BETWEEN s.order_purchase_timestamp AND d.order_delivered_customer_date
  );
