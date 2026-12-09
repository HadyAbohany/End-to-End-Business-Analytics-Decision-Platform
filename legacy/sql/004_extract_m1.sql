-- Offline training extract. Delivery time and is_late are outcome metadata only.
-- The snapshot ID is also preserved in the filename and database manifest.
SELECT m.snapshot_id, s.*, d.order_delivered_customer_date, d.is_late
FROM analytics.order_summary s JOIN analytics.delivery_outcomes d USING (order_id)
CROSS JOIN olist_meta.current_snapshot m
ORDER BY s.order_id;
