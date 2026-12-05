CREATE SCHEMA IF NOT EXISTS m1;

-- One reference point per ZIP. Repeated survey coordinates get one vote.
CREATE MATERIALIZED VIEW IF NOT EXISTS m1.zip_points AS
WITH points AS (
    SELECT DISTINCT geolocation_zip_code_prefix AS zip,
           geolocation_lat AS lat, geolocation_lng AS lon
    FROM raw.geolocation
    WHERE geolocation_lat BETWEEN -34 AND 6 AND geolocation_lng BETWEEN -74 AND -28
)
SELECT zip, percentile_cont(0.5) WITHIN GROUP (ORDER BY lat) AS lat,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY lon) AS lon
FROM points GROUP BY zip WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS zip_points_idx ON m1.zip_points(zip);
REFRESH MATERIALIZED VIEW m1.zip_points;

-- Purchase-time inputs. The first line supplies a deterministic category for mixed baskets.
CREATE OR REPLACE VIEW m1.delay_features AS
WITH lines AS (
    SELECT i.order_id, i.order_item_id, i.seller_id, i.price, i.freight_value,
           coalesce(t.product_category_name_english, p.product_category_name) AS category,
           p.product_weight_g, s.seller_state, c.customer_state,
           CASE WHEN src.zip IS NOT NULL AND dst.zip IS NOT NULL THEN
               12742.0176 * asin(sqrt(least(1.0,
                   power(sin(radians(dst.lat - src.lat) / 2), 2) +
                   cos(radians(src.lat)) * cos(radians(dst.lat)) *
                   power(sin(radians(dst.lon - src.lon) / 2), 2)
               )))
           END AS distance_km
    FROM raw.order_items i
    JOIN raw.orders o USING (order_id)
    JOIN raw.customers c USING (customer_id)
    JOIN raw.sellers s USING (seller_id)
    JOIN raw.products p USING (product_id)
    LEFT JOIN raw.category_translation t USING (product_category_name)
    LEFT JOIN m1.zip_points src ON src.zip = s.seller_zip_code_prefix
    LEFT JOIN m1.zip_points dst ON dst.zip = c.customer_zip_code_prefix
), basket AS (
    SELECT order_id, count(*)::int AS item_count, count(DISTINCT seller_id)::int AS seller_count,
           sum(price) AS item_value, sum(freight_value) AS freight_value,
           (array_agg(category ORDER BY order_item_id))[1] AS first_item_category,
           CASE WHEN count(*) = count(*) FILTER (WHERE product_weight_g > 0)
                THEN sum(product_weight_g) END AS basket_weight_g,
           bool_or(seller_state <> customer_state)::int AS interstate,
           CASE WHEN count(distance_km) = count(*) THEN round(max(distance_km)::numeric, 1)
                END AS max_distance_km
    FROM lines GROUP BY order_id
)
SELECT o.order_id, o.order_purchase_timestamp AS purchased_at,
       o.order_estimated_delivery_date::date - o.order_purchase_timestamp::date AS promised_days,
       extract(month FROM o.order_purchase_timestamp)::int AS purchase_month,
       extract(isodow FROM o.order_purchase_timestamp)::int AS purchase_weekday,
       c.customer_state, coalesce(b.item_count, 0) AS item_count,
       coalesce(b.seller_count, 0) AS seller_count, b.item_value, b.freight_value,
       b.first_item_category, b.basket_weight_g, b.interstate, b.max_distance_km
FROM raw.orders o JOIN raw.customers c USING (customer_id)
LEFT JOIN basket b USING (order_id);

-- Shared retrospective query; the time at which the label was known is audit metadata.
CREATE OR REPLACE VIEW m1.labeled_orders AS
SELECT f.*, d.order_delivered_customer_date AS label_known_at, d.is_late::int AS is_late
FROM m1.delay_features f JOIN analytics.delivery_outcomes d USING (order_id)
WHERE d.is_late IS NOT NULL;

-- Frozen development cohort. Physical table and CSV are rebuilt by prepare.py.
CREATE TABLE IF NOT EXISTS m1.delay_training AS
SELECT * FROM m1.labeled_orders WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS delay_training_order_idx ON m1.delay_training(order_id);
TRUNCATE m1.delay_training;
INSERT INTO m1.delay_training
SELECT * FROM m1.labeled_orders
WHERE purchased_at >= '2017-01-01' AND purchased_at < '2018-01-01'
  AND label_known_at < '2018-01-01';

CREATE OR REPLACE VIEW m1.delay_validation AS
SELECT * FROM m1.labeled_orders
WHERE purchased_at >= '2018-01-01' AND purchased_at < '2018-04-01'
  AND label_known_at < '2018-06-01';

CREATE OR REPLACE VIEW m1.delay_test AS
SELECT * FROM m1.labeled_orders
WHERE purchased_at >= '2018-06-01' AND purchased_at < '2018-08-27'
  AND label_known_at < '2018-10-30';
