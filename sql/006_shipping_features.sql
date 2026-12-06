-- Offline cache for replay. Each history window ends the day before checkout.
CREATE MATERIALIZED VIEW IF NOT EXISTS m1.shipping_checkout AS
WITH origin AS (
    SELECT DISTINCT ON (i.order_id) i.order_id, i.seller_id, s.seller_state
    FROM raw.order_items i JOIN raw.sellers s USING (seller_id)
    ORDER BY i.order_id, i.order_item_id
), orders AS MATERIALIZED (
    SELECT o.order_id, o.order_purchase_timestamp AS purchased,
           o.order_estimated_delivery_date::date AS due, o.order_delivered_customer_date AS arrival,
           c.customer_state AS state, g.seller_id, g.seller_state || '-' || c.customer_state AS lane
    FROM raw.orders o JOIN raw.customers c USING (customer_id) LEFT JOIN origin g USING (order_id)
), members AS MATERIALIZED (
    SELECT o.*, k.kind, k.key
    FROM orders o CROSS JOIN LATERAL (VALUES ('network','all'), ('lane',o.lane),
                                            ('seller',o.seller_id)) k(kind,key)
    WHERE k.key IS NOT NULL
), daily AS (
    SELECT kind,key,day,sum(n) AS n,sum(late) AS late,sum(days) AS days
    FROM (
        SELECT DISTINCT kind,key,purchased::date AS day,0 AS n,0 AS late,0 AS days FROM members
        UNION ALL
        SELECT kind,key,arrival::date,count(*),sum((arrival::date>due)::int),
               sum(extract(epoch FROM arrival-purchased)/86400)
        FROM members WHERE arrival>=purchased AND due IS NOT NULL GROUP BY 1,2,3
    ) d GROUP BY 1,2,3
), history AS MATERIALIZED (
    SELECT kind,key,day,CASE WHEN sum(n) OVER w>=5 THEN sum(late) OVER w/sum(n) OVER w END AS rate,
           CASE WHEN sum(n) OVER w>=5 THEN sum(days) OVER w/sum(n) OVER w END AS mean_days
    FROM daily WINDOW w AS (PARTITION BY kind,key ORDER BY day::timestamp
        RANGE BETWEEN interval '60 days' PRECEDING AND interval '1 day' PRECEDING)
), deadlines AS (
    SELECT state,day,sum(n) AS n,sum(missed) AS missed FROM (
        SELECT DISTINCT state,purchased::date AS day,0 AS n,0 AS missed FROM orders
        UNION ALL
        SELECT state,due,count(*),count(*) FILTER (WHERE arrival IS NULL OR arrival<purchased OR arrival>=due+1)
        FROM orders WHERE due>=purchased::date GROUP BY state,due
    ) d GROUP BY state,day
), pressure AS (
    SELECT state,day,CASE WHEN sum(n) OVER w>=5 THEN sum(missed) OVER w/sum(n) OVER w END AS rate
    FROM deadlines WINDOW w AS (PARTITION BY state ORDER BY day::timestamp
        RANGE BETWEEN interval '14 days' PRECEDING AND interval '1 day' PRECEDING)
)
SELECT f.order_id, f.purchased_at, f.promised_days,f.customer_state,f.item_count,f.seller_count,f.interstate,
       ln(1+f.max_distance_km::double precision) AS log_distance,
       ln(1+f.freight_value::double precision) AS log_freight, nw.rate AS network_late_rate,
       ln_hist.rate AS lane_late_rate, sh.rate AS first_seller_late_rate,
       f.promised_days-ln_hist.mean_days AS lane_slack_days,
       f.promised_days-sh.mean_days AS seller_slack_days, pr.rate AS state_missed_14d,
       o.due AS promised_date,ln_hist.mean_days AS lane_mean_days
FROM m1.delay_features f JOIN orders o USING(order_id)
LEFT JOIN history nw ON nw.kind='network' AND nw.key='all' AND nw.day=f.purchased_at::date
LEFT JOIN history ln_hist ON ln_hist.kind='lane' AND ln_hist.key=o.lane AND ln_hist.day=f.purchased_at::date
LEFT JOIN history sh ON sh.kind='seller' AND sh.key=o.seller_id AND sh.day=f.purchased_at::date
LEFT JOIN pressure pr ON pr.state=o.state AND pr.day=f.purchased_at::date
WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS shipping_checkout_order ON m1.shipping_checkout(order_id);
CREATE INDEX IF NOT EXISTS shipping_checkout_time ON m1.shipping_checkout(purchased_at);
REFRESH MATERIALIZED VIEW m1.shipping_checkout;

CREATE MATERIALIZED VIEW IF NOT EXISTS m1.shipping_model_dataset AS
SELECT f.order_id, f.purchased_at, cohort.split,
       f.promised_days, f.customer_state, f.item_count, f.seller_count, f.interstate,
       f.log_distance, f.log_freight, f.network_late_rate, f.lane_late_rate,
       f.first_seller_late_rate, f.lane_slack_days, f.seller_slack_days, f.state_missed_14d,
       d.is_late::int AS is_late
FROM m1.shipping_checkout f
JOIN analytics.delivery_outcomes d USING (order_id)
JOIN (VALUES
    ('train', date '2017-01-01', date '2018-01-01', date '2018-01-01'),
    ('validation', date '2018-01-01', date '2018-04-01', date '2018-06-01'),
    ('test', date '2018-06-01', date '2018-08-27', date '2018-10-30')
) cohort(split, start_day, stop_day, label_cutoff)
ON f.purchased_at >= cohort.start_day AND f.purchased_at < cohort.stop_day
AND d.order_delivered_customer_date < cohort.label_cutoff
WHERE d.is_late IS NOT NULL
WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS shipping_model_dataset_order ON m1.shipping_model_dataset(order_id);
REFRESH MATERIALIZED VIEW m1.shipping_model_dataset;

ALTER TABLE replay.runs ADD COLUMN IF NOT EXISTS seller_id text;
CREATE OR REPLACE FUNCTION replay.in_company(target_order text, company text) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT company IS NULL OR EXISTS (SELECT 1 FROM raw.order_items
        WHERE order_id=target_order AND seller_id=company)
$$;
