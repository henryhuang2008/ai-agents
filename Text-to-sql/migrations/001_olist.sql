CREATE SCHEMA IF NOT EXISTS commerce;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS commerce.category_translations (
    product_category_name text PRIMARY KEY,
    product_category_name_english text NOT NULL
);

CREATE TABLE IF NOT EXISTS commerce.customers (
    customer_id text PRIMARY KEY,
    customer_unique_id text NOT NULL,
    customer_zip_code_prefix text,
    customer_city text,
    customer_state text
);

CREATE TABLE IF NOT EXISTS commerce.products (
    product_id text PRIMARY KEY,
    product_category_name text,
    product_name_lenght integer,
    product_description_lenght integer,
    product_photos_qty integer,
    product_weight_g integer,
    product_length_cm integer,
    product_height_cm integer,
    product_width_cm integer
);

CREATE TABLE IF NOT EXISTS commerce.sellers (
    seller_id text PRIMARY KEY,
    seller_zip_code_prefix text,
    seller_city text,
    seller_state text
);

CREATE TABLE IF NOT EXISTS commerce.orders (
    order_id text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES commerce.customers,
    order_status text NOT NULL,
    order_purchase_timestamp timestamp NOT NULL,
    order_approved_at timestamp,
    order_delivered_carrier_date timestamp,
    order_delivered_customer_date timestamp,
    order_estimated_delivery_date timestamp
);

CREATE TABLE IF NOT EXISTS commerce.order_items (
    order_id text NOT NULL REFERENCES commerce.orders,
    order_item_id integer NOT NULL,
    product_id text NOT NULL REFERENCES commerce.products,
    seller_id text NOT NULL REFERENCES commerce.sellers,
    shipping_limit_date timestamp,
    price numeric(12, 2) NOT NULL,
    freight_value numeric(12, 2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS commerce.order_payments (
    order_id text NOT NULL REFERENCES commerce.orders,
    payment_sequential integer NOT NULL,
    payment_type text NOT NULL,
    payment_installments integer NOT NULL,
    payment_value numeric(12, 2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE IF NOT EXISTS commerce.order_reviews (
    review_id text NOT NULL,
    order_id text NOT NULL,
    review_score integer NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    review_comment_title text,
    review_comment_message text,
    review_creation_date timestamp,
    review_answer_timestamp timestamp,
    source_row_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY
);

-- Preserve all source reviews, including repeated IDs and any missing parent order.
-- Translation coverage is optional, so products retain raw category names.
CREATE INDEX IF NOT EXISTS orders_purchase_idx ON commerce.orders (order_purchase_timestamp);
CREATE INDEX IF NOT EXISTS orders_customer_idx ON commerce.orders (customer_id);
CREATE INDEX IF NOT EXISTS order_items_seller_idx ON commerce.order_items (seller_id, order_id);
CREATE INDEX IF NOT EXISTS order_reviews_order_idx ON commerce.order_reviews (order_id);

CREATE OR REPLACE VIEW analytics.sales_items AS
SELECT o.order_purchase_timestamp AS purchased_at,
       o.order_status,
       p.product_category_name AS source_category,
       t.product_category_name_english AS category,
       c.customer_state,
       i.price,
       i.freight_value
FROM commerce.order_items AS i
JOIN commerce.orders AS o USING (order_id)
JOIN commerce.products AS p USING (product_id)
JOIN commerce.customers AS c USING (customer_id)
LEFT JOIN commerce.category_translations AS t USING (product_category_name);

CREATE OR REPLACE VIEW analytics.sales_customer_repeat_yearly AS
WITH customer_year AS (
    SELECT extract(year FROM o.order_purchase_timestamp)::integer AS purchase_year,
           c.customer_unique_id,
           count(DISTINCT o.order_id) AS order_count
    FROM commerce.orders AS o
    JOIN commerce.customers AS c USING (customer_id)
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2
)
SELECT purchase_year, count(*) AS customers,
       count(*) FILTER (WHERE order_count >= 2) AS repeat_customers,
       count(*) FILTER (WHERE order_count >= 2)::numeric / count(*) AS repeat_customer_rate
FROM customer_year
GROUP BY purchase_year;

CREATE OR REPLACE VIEW analytics.delivery_orders AS
SELECT o.order_purchase_timestamp AS purchased_at,
       o.order_status,
       o.order_delivered_carrier_date AS handed_to_carrier_at,
       o.order_delivered_customer_date AS delivered_at,
       o.order_estimated_delivery_date AS estimated_delivery_at,
       c.customer_state,
       CASE WHEN o.order_status = 'delivered'
                 AND o.order_delivered_customer_date IS NOT NULL
                 AND o.order_estimated_delivery_date IS NOT NULL
            THEN o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date
       END AS late_delivery
FROM commerce.orders AS o
JOIN commerce.customers AS c USING (customer_id);

CREATE OR REPLACE VIEW analytics.seller_delivery_orders AS
SELECT item_sellers.seller_id,
       o.order_purchase_timestamp AS purchased_at,
       o.order_status,
       o.order_delivered_customer_date AS delivered_at,
       o.order_estimated_delivery_date AS estimated_delivery_at,
       CASE WHEN o.order_status = 'delivered'
                 AND o.order_delivered_customer_date IS NOT NULL
                 AND o.order_estimated_delivery_date IS NOT NULL
            THEN o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date
       END AS late_delivery
FROM (SELECT DISTINCT order_id, seller_id FROM commerce.order_items) AS item_sellers
JOIN commerce.orders AS o USING (order_id);

COMMENT ON VIEW analytics.sales_items IS 'One row per order item. Prices and freight are separate BRL amounts.';
COMMENT ON VIEW analytics.sales_customer_repeat_yearly IS 'Delivered-order customer counts by local purchase calendar year.';
COMMENT ON VIEW analytics.delivery_orders IS 'One row per order. NULL late_delivery indicates an ineligible order.';
COMMENT ON VIEW analytics.seller_delivery_orders IS 'One row per order and seller. NULL late_delivery indicates an ineligible order.';
