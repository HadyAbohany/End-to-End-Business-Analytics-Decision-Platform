CREATE SCHEMA IF NOT EXISTS m3;

CREATE OR REPLACE VIEW m3.weekly_planning AS
WITH seller_weeks AS (
    SELECT i.seller_id, date_trunc('week', o.order_purchase_timestamp)::date AS week_start,
           count(DISTINCT o.order_id)::int AS orders
    FROM raw.orders o JOIN raw.order_items i USING (order_id)
    WHERE i.seller_id IS NOT NULL AND o.order_purchase_timestamp >= '2017-01-02'
      AND o.order_purchase_timestamp < '2018-08-27'
    GROUP BY 1, 2
), chosen AS (
    SELECT seller_id, min(week_start) AS first_week
    FROM seller_weeks WHERE week_start < '2017-10-02'
    GROUP BY seller_id
    ORDER BY count(*) DESC, sum(orders) DESC, seller_id LIMIT 1
), calendar AS (
    SELECT chosen.seller_id, monday::date AS week_start
    FROM chosen CROSS JOIN LATERAL generate_series(
        first_week::timestamp, timestamp '2018-08-20', interval '7 days'
    ) AS monday
), weekly AS (
    SELECT c.seller_id, c.week_start, coalesce(s.orders, 0) AS orders
    FROM calendar c LEFT JOIN seller_weeks s USING (seller_id, week_start)
)
SELECT seller_id, week_start, orders,
       CASE WHEN week_start < '2017-10-02' THEN 'train'
            WHEN week_start < '2018-04-02' THEN 'validation'
            WHEN week_start < '2018-06-04' THEN 'history'
            ELSE 'test' END AS split,
       lag(orders) OVER (ORDER BY week_start) AS last_week_orders,
       CASE WHEN count(*) OVER past_four = 4 THEN avg(orders) OVER past_four END AS mean_last_4
FROM weekly
WINDOW past_four AS (ORDER BY week_start ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING);
