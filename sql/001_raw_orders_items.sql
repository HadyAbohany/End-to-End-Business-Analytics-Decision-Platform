-- The loader sets search_path to a new schema for this source snapshot.
CREATE TABLE customers (
    customer_id text PRIMARY KEY, customer_unique_id text NOT NULL,
    customer_zip_code_prefix text, customer_city text, customer_state text
);
CREATE TABLE products (
    product_id text PRIMARY KEY, product_category_name text, product_name_lenght numeric,
    product_description_lenght numeric, product_photos_qty numeric, product_weight_g numeric,
    product_length_cm numeric, product_height_cm numeric, product_width_cm numeric
);
CREATE TABLE sellers (
    seller_id text PRIMARY KEY, seller_zip_code_prefix text, seller_city text, seller_state text
);
CREATE TABLE category_translation (
    product_category_name text PRIMARY KEY, product_category_name_english text
);
CREATE TABLE geolocation (
    geolocation_zip_code_prefix text, geolocation_lat double precision,
    geolocation_lng double precision, geolocation_city text, geolocation_state text
);
CREATE TABLE orders (
    order_id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
    order_status text, order_purchase_timestamp timestamp NOT NULL, order_approved_at timestamp,
    order_delivered_carrier_date timestamp, order_delivered_customer_date timestamp,
    order_estimated_delivery_date timestamp
);
CREATE TABLE order_items (
    order_id text REFERENCES orders, order_item_id integer, product_id text REFERENCES products,
    seller_id text REFERENCES sellers, shipping_limit_date timestamp, price numeric,
    freight_value numeric, PRIMARY KEY (order_id, order_item_id)
);
CREATE TABLE order_payments (
    order_id text REFERENCES orders, payment_sequential integer, payment_type text,
    payment_installments integer, payment_value numeric, PRIMARY KEY (order_id, payment_sequential)
);
CREATE TABLE order_reviews (
    review_id text, order_id text REFERENCES orders, review_score integer CHECK (review_score BETWEEN 1 AND 5),
    review_comment_title text, review_comment_message text, review_creation_date timestamp,
    review_answer_timestamp timestamp, PRIMARY KEY (review_id, order_id)
);
