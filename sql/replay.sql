-- Two exclusive-boundary windows can be replayed back to back without duplicate events.
SELECT * FROM m1.delay_features
WHERE purchased_at >= :'from_ts'::timestamp AND purchased_at < :'to_ts'::timestamp
ORDER BY purchased_at, order_id;
