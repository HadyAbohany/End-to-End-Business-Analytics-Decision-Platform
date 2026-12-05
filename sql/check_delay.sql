-- Run in a transaction. The mock order and its delivery never persist.
BEGIN;
DO $$
DECLARE
    n_orders bigint;
    n_features bigint;
    n_distinct bigint;
    before_delivery jsonb;
    after_delivery jsonb;
    label boolean;
BEGIN
    SELECT count(*) INTO n_orders FROM raw.orders;
    SELECT count(*), count(DISTINCT order_id) INTO n_features, n_distinct FROM m1.delay_features;
    IF n_orders <> n_features OR n_orders <> n_distinct THEN
        RAISE EXCEPTION 'Expected one feature row per source order';
    END IF;
    IF EXISTS (
        SELECT 1 FROM m1.delay_training WHERE is_late IS NULL
        OR purchased_at < '2017-01-01' OR label_known_at >= '2018-01-01'
        OR label_known_at < purchased_at
    ) THEN RAISE EXCEPTION 'Invalid training cohort'; END IF;

    INSERT INTO raw.orders (order_id, customer_id, order_purchase_timestamp, order_estimated_delivery_date)
    SELECT 'depi_test_order', customer_id, '2017-06-01', '2017-06-08' FROM raw.customers LIMIT 1;
    SELECT to_jsonb(f) INTO STRICT before_delivery FROM m1.delay_features f WHERE order_id='depi_test_order';
    IF (before_delivery->>'item_count')::int <> 0 OR EXISTS (
        SELECT 1 FROM m1.labeled_orders WHERE order_id='depi_test_order'
    ) THEN RAISE EXCEPTION 'New purchase should be visible with unknown outcome'; END IF;

    UPDATE raw.orders SET order_delivered_customer_date='2017-06-08 23:59', order_status='delivered'
    WHERE order_id='depi_test_order';
    SELECT is_late INTO STRICT label FROM analytics.delivery_outcomes WHERE order_id='depi_test_order';
    IF label IS DISTINCT FROM false THEN RAISE EXCEPTION 'Delivery on promised day'; END IF;
    UPDATE raw.orders SET order_delivered_customer_date='2017-06-09' WHERE order_id='depi_test_order';
    SELECT is_late INTO STRICT label FROM analytics.delivery_outcomes WHERE order_id='depi_test_order';
    IF label IS DISTINCT FROM true THEN RAISE EXCEPTION 'Delivery on following day'; END IF;
    SELECT to_jsonb(f) INTO STRICT after_delivery FROM m1.delay_features f WHERE order_id='depi_test_order';
    IF before_delivery <> after_delivery THEN RAISE EXCEPTION 'Purchase-time features changed'; END IF;
END $$;
ROLLBACK;
