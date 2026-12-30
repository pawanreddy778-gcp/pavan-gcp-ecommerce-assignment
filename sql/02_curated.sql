-- fact_orders: one row per order. MERGE that ignores older versions.
CREATE TABLE IF NOT EXISTS curated.fact_orders (
  order_id STRING, customer_key STRING, order_status STRING, currency STRING,
  order_total NUMERIC, rate_to_usd FLOAT64, order_total_usd NUMERIC,
  created_ts TIMESTAMP, updated_ts TIMESTAMP, order_date DATE, run_id STRING
)
PARTITION BY order_date
CLUSTER BY customer_key, order_status
OPTIONS (description = 'Grain: one row per order. Loaded by MERGE on order_id.',
         labels = [('owner', 'data-engineering'), ('classification', 'internal')]);

MERGE curated.fact_orders AS t
USING (
  SELECT order_id, customer_key, order_status, currency, order_total, rate_to_usd,
         order_total_usd, created_ts, updated_ts, order_date, run_id
  FROM staging.orders
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_ts DESC) = 1
) AS s
ON t.order_id = s.order_id
WHEN MATCHED AND s.updated_ts >= t.updated_ts THEN UPDATE SET
  customer_key = s.customer_key, order_status = s.order_status, currency = s.currency,
  order_total = s.order_total, rate_to_usd = s.rate_to_usd,
  order_total_usd = s.order_total_usd, created_ts = s.created_ts,
  updated_ts = s.updated_ts, order_date = s.order_date, run_id = s.run_id
WHEN NOT MATCHED THEN INSERT ROW;

CREATE TABLE IF NOT EXISTS curated.fact_order_items (
  item_id STRING, order_id STRING, product_id STRING, quantity INT64, unit_price NUMERIC,
  line_total NUMERIC, updated_ts TIMESTAMP, order_date DATE, run_id STRING
)
PARTITION BY order_date
CLUSTER BY product_id, order_id
OPTIONS (description = 'Grain: one row per order line. Loaded by MERGE on item_id.',
         labels = [('owner', 'data-engineering'), ('classification', 'internal')]);

MERGE curated.fact_order_items AS t
USING (
  SELECT item_id, order_id, product_id, quantity, unit_price, line_total,
         updated_ts, order_date, run_id
  FROM staging.order_items
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY item_id ORDER BY updated_ts DESC) = 1
) AS s
ON t.item_id = s.item_id
WHEN MATCHED AND s.updated_ts >= t.updated_ts THEN UPDATE SET
  order_id = s.order_id, product_id = s.product_id, quantity = s.quantity,
  unit_price = s.unit_price, line_total = s.line_total, updated_ts = s.updated_ts,
  order_date = s.order_date, run_id = s.run_id
WHEN NOT MATCHED THEN INSERT ROW;

-- SCD Type 2 customers, rebuilt from all snapshots so late snapshots stay correct.
-- Customers seen only in orders are inferred members until a snapshot arrives.
CREATE OR REPLACE TABLE curated.dim_customer
CLUSTER BY customer_key
OPTIONS (description = 'SCD2: one row per customer version',
         labels = [('owner', 'data-engineering'), ('classification', 'pseudonymous')])
AS
WITH changes AS (
  SELECT customer_key, snapshot_date, region, segment, marketing_consent, run_id,
         LAG(TO_JSON_STRING(STRUCT(region, segment, marketing_consent)))
           OVER (PARTITION BY customer_key ORDER BY snapshot_date) AS previous
  FROM staging.customers
),
versions AS (
  SELECT * FROM changes
  WHERE previous IS NULL
     OR previous != TO_JSON_STRING(STRUCT(region, segment, marketing_consent))
),
ranged AS (
  SELECT customer_key, region, segment, marketing_consent, run_id,
         IF(previous IS NULL, DATE '1900-01-01', snapshot_date) AS valid_from,
         IFNULL(DATE_SUB(LEAD(snapshot_date) OVER (PARTITION BY customer_key ORDER BY snapshot_date),
                         INTERVAL 1 DAY), DATE '9999-12-31') AS valid_to
  FROM versions
)
SELECT customer_key, region, segment, marketing_consent, valid_from, valid_to,
       valid_to = DATE '9999-12-31' AS is_current, FALSE AS is_inferred, run_id
FROM ranged
UNION ALL
SELECT DISTINCT o.customer_key, 'UNKNOWN', 'UNKNOWN', 'N',
       DATE '1900-01-01', DATE '9999-12-31', TRUE, TRUE, @run_id
FROM curated.fact_orders AS o
WHERE NOT EXISTS (SELECT 1 FROM staging.customers AS c WHERE c.customer_key = o.customer_key);

CREATE OR REPLACE TABLE curated.dim_product
CLUSTER BY product_id
OPTIONS (description = 'SCD2: one row per product version',
         labels = [('owner', 'data-engineering'), ('classification', 'internal')])
AS
WITH changes AS (
  SELECT product_id, product_name, category, list_price, snapshot_date, run_id,
         LAG(TO_JSON_STRING(STRUCT(category, list_price)))
           OVER (PARTITION BY product_id ORDER BY snapshot_date) AS previous
  FROM staging.products
),
versions AS (
  SELECT * FROM changes
  WHERE previous IS NULL OR previous != TO_JSON_STRING(STRUCT(category, list_price))
),
ranged AS (
  SELECT product_id, product_name, category, list_price, run_id,
         IF(previous IS NULL, DATE '1900-01-01', snapshot_date) AS valid_from,
         IFNULL(DATE_SUB(LEAD(snapshot_date) OVER (PARTITION BY product_id ORDER BY snapshot_date),
                         INTERVAL 1 DAY), DATE '9999-12-31') AS valid_to
  FROM versions
)
SELECT product_id, product_name, category, list_price, valid_from, valid_to,
       FALSE AS is_inferred, run_id
FROM ranged
UNION ALL
SELECT DISTINCT i.product_id, 'UNKNOWN', 'UNKNOWN', CAST(NULL AS NUMERIC),
       DATE '1900-01-01', DATE '9999-12-31', TRUE, @run_id
FROM curated.fact_order_items AS i
WHERE NOT EXISTS (SELECT 1 FROM staging.products AS p WHERE p.product_id = i.product_id);

CREATE OR REPLACE TABLE curated.order_reconciliation
PARTITION BY order_date
CLUSTER BY reconciliation_status
OPTIONS (description = 'Grain: one row per order ID seen in orders or items')
AS SELECT order_id, order_date, order_total, item_total, reconciliation_status, run_id
FROM staging.reconciliation;
