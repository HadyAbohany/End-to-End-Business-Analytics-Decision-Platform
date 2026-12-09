-- Use the same purchase cohort. Unobserved outcomes stay NULL at the cutoff.
SELECT o.order_id, d.order_delivered_customer_date, d.is_late
FROM raw.orders o
LEFT JOIN analytics.delivery_outcomes d
  ON d.order_id = o.order_id
 AND d.order_delivered_customer_date >= o.order_purchase_timestamp
 AND d.order_delivered_customer_date < TIMESTAMP '2018-01-01'
WHERE o.order_purchase_timestamp >= TIMESTAMP '2017-01-01'
  AND o.order_purchase_timestamp < TIMESTAMP '2018-01-01'
ORDER BY o.order_id;
