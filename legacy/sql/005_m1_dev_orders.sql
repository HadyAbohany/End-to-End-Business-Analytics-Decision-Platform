-- Placement-time attributes. One row per 2017 purchase, including empty baskets.
-- Customer, item, catalog, seller and ZIP attributes are static source snapshots.
WITH cohort AS (
    SELECT o.order_id, o.order_purchase_timestamp, o.order_estimated_delivery_date,
           c.customer_state, c.customer_city, c.customer_zip_code_prefix
    FROM raw.orders o
    JOIN raw.customers c USING (customer_id)
    WHERE o.order_purchase_timestamp >= TIMESTAMP '2017-01-01'
      AND o.order_purchase_timestamp < TIMESTAMP '2018-01-01'
), lines AS (
    SELECT i.order_id, i.product_id, i.seller_id, i.seller_state, i.price, i.freight_value,
           coalesce(i.product_category_name_english, i.product_category_name) AS category,
           p.product_weight_g, p.product_length_cm, p.product_width_cm, p.product_height_cm
    FROM cohort c
    JOIN analytics.item_details i USING (order_id)
    JOIN raw.products p USING (product_id)
), baskets AS (
    SELECT order_id, count(*) AS item_count, count(DISTINCT product_id) AS product_count,
           sum(price) AS item_value, sum(freight_value) AS freight_value,
           count(DISTINCT category) AS category_count,
           string_agg(DISTINCT category, ' | ' ORDER BY category) AS categories,
           count(category) AS categorized_item_count,
           count(product_weight_g) AS weighed_item_count, sum(product_weight_g) AS observed_weight_g,
           count(product_length_cm * product_width_cm * product_height_cm) AS sized_item_count,
           sum(product_length_cm * product_width_cm * product_height_cm) AS observed_volume_cm3,
           max(product_length_cm) AS max_length_cm, max(product_width_cm) AS max_width_cm,
           max(product_height_cm) AS max_height_cm
    FROM lines
    GROUP BY order_id
), origins AS (
    SELECT DISTINCT l.order_id, l.seller_id, l.seller_state, s.seller_zip_code_prefix
    FROM lines l JOIN raw.sellers s USING (seller_id)
), needed_zips AS (
    SELECT customer_zip_code_prefix AS zip FROM cohort
    UNION
    SELECT seller_zip_code_prefix FROM origins
), points AS (
    -- Existing project rule: one vote per distinct coordinate pair within each ZIP.
    SELECT DISTINCT z.zip, g.geolocation_lat AS lat, g.geolocation_lng AS lon
    FROM needed_zips z JOIN raw.geolocation g ON g.geolocation_zip_code_prefix = z.zip
    WHERE g.geolocation_lat BETWEEN -34 AND 6 AND g.geolocation_lng BETWEEN -74 AND -28
), zip_points AS (
    SELECT zip, percentile_cont(0.5) WITHIN GROUP (ORDER BY lat) AS lat,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY lon) AS lon
    FROM points GROUP BY zip
), routes AS (
    SELECT o.order_id, o.seller_state, c.customer_state,
           CASE WHEN src.zip IS NOT NULL AND dst.zip IS NOT NULL THEN
               2 * 6371.0088 * asin(sqrt(least(1.0,
                   power(sin(radians(dst.lat - src.lat) / 2), 2)
                   + cos(radians(src.lat)) * cos(radians(dst.lat))
                   * power(sin(radians(dst.lon - src.lon) / 2), 2)
               )))
           END AS distance_km
    FROM origins o JOIN cohort c USING (order_id)
    LEFT JOIN zip_points src ON src.zip = o.seller_zip_code_prefix
    LEFT JOIN zip_points dst ON dst.zip = c.customer_zip_code_prefix
), sellers_by_order AS (
    SELECT order_id, count(*) AS seller_count,
           string_agg(DISTINCT seller_state, ' | ' ORDER BY seller_state) AS seller_states,
           count(*) FILTER (WHERE seller_state <> customer_state) AS interstate_seller_count,
           count(distance_km) AS located_seller_count,
           round(avg(distance_km)::numeric, 3) AS mean_seller_distance_km,
           round(max(distance_km)::numeric, 3) AS max_seller_distance_km
    FROM routes GROUP BY order_id
)
SELECT c.order_id, c.order_purchase_timestamp, c.order_estimated_delivery_date,
       c.customer_state, c.customer_city, c.customer_zip_code_prefix,
       z.lat AS customer_zip_lat, z.lon AS customer_zip_lon,
       coalesce(b.item_count, 0) AS item_count, coalesce(b.product_count, 0) AS product_count,
       b.item_value, b.freight_value, coalesce(b.category_count, 0) AS category_count,
       b.categories, coalesce(b.categorized_item_count, 0) AS categorized_item_count,
       coalesce(b.weighed_item_count, 0) AS weighed_item_count, b.observed_weight_g,
       coalesce(b.sized_item_count, 0) AS sized_item_count, b.observed_volume_cm3,
       b.max_length_cm, b.max_width_cm, b.max_height_cm,
       coalesce(s.seller_count, 0) AS seller_count, s.seller_states,
       coalesce(s.interstate_seller_count, 0) AS interstate_seller_count,
       coalesce(s.located_seller_count, 0) AS located_seller_count,
       s.mean_seller_distance_km, s.max_seller_distance_km
FROM cohort c
LEFT JOIN baskets b USING (order_id)
LEFT JOIN sellers_by_order s USING (order_id)
LEFT JOIN zip_points z ON z.zip = c.customer_zip_code_prefix
ORDER BY c.order_id;
