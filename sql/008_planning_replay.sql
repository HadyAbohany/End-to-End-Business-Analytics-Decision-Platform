-- A seller-order counts once regardless of the number of lines. NULL is the platform-wide scope.
CREATE MATERIALIZED VIEW IF NOT EXISTS m3.company_weeks AS
SELECT i.seller_id, date_trunc('week', o.order_purchase_timestamp)::date AS monday,
       count(DISTINCT o.order_id)::int AS orders
FROM raw.orders o JOIN raw.order_items i USING (order_id)
WHERE o.order_purchase_timestamp >= '2017-01-02' AND o.order_purchase_timestamp < '2018-08-27'
  AND i.seller_id IS NOT NULL
GROUP BY 1, 2
UNION ALL
SELECT NULL::text, date_trunc('week', order_purchase_timestamp)::date, count(*)::int
FROM raw.orders WHERE order_purchase_timestamp >= '2017-01-02' AND order_purchase_timestamp < '2018-08-27'
GROUP BY 2 WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS company_weeks_key ON m3.company_weeks (seller_id, monday) NULLS NOT DISTINCT;
REFRESH MATERIALIZED VIEW m3.company_weeks;

CREATE OR REPLACE VIEW m3.planning_companies AS
SELECT s.seller_id, s.seller_city AS city, s.seller_state AS state,
       count(w.monday) >= 32 AS regular, coalesce(sum(w.orders), 0) AS training_orders
FROM raw.sellers s LEFT JOIN m3.company_weeks w
ON w.seller_id=s.seller_id AND w.monday < date '2017-10-02'
GROUP BY s.seller_id, s.seller_city, s.seller_state;

ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS planning_model jsonb;
CREATE TABLE IF NOT EXISTS replay.weekly_forecasts (
    run_id uuid NOT NULL REFERENCES replay.runs ON DELETE CASCADE,
    origin timestamp NOT NULL,
    forecast double precision NOT NULL CHECK (forecast >= 0),
    method text NOT NULL,
    model_version text NOT NULL,
    PRIMARY KEY (run_id, origin)
);
