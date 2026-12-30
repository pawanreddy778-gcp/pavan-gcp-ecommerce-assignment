-- 1. Daily completed orders and USD revenue by region at the time of the order.
CREATE OR REPLACE TABLE marts.daily_region_sales PARTITION BY order_date AS
SELECT o.order_date, c.region, COUNT(*) AS completed_orders,
       SUM(o.order_total_usd) AS revenue_usd
FROM curated.fact_orders AS o
JOIN curated.dim_customer AS c
  ON c.customer_key = o.customer_key AND o.order_date BETWEEN c.valid_from AND c.valid_to
WHERE o.order_status = 'completed'
GROUP BY o.order_date, c.region;

-- 2. Customers with more than five orders in the 30 days up to the run date.
CREATE OR REPLACE TABLE marts.frequent_customers AS
SELECT customer_key, COUNT(*) AS orders_last_30_days, @run_date AS as_of_date
FROM curated.fact_orders
WHERE order_date BETWEEN DATE_SUB(@run_date, INTERVAL 29 DAY) AND @run_date
GROUP BY customer_key
HAVING COUNT(*) > 5;

-- 3. Daily revenue growth. Days without orders count as zero.
CREATE OR REPLACE TABLE marts.daily_revenue_growth AS
WITH days AS (
  SELECT day FROM UNNEST(GENERATE_DATE_ARRAY(
    (SELECT MIN(order_date) FROM curated.fact_orders),
    (SELECT MAX(order_date) FROM curated.fact_orders))) AS day
),
revenue AS (
  SELECT order_date, SUM(order_total_usd) AS revenue_usd
  FROM curated.fact_orders WHERE order_status = 'completed' GROUP BY order_date
),
filled AS (
  SELECT d.day AS order_date, IFNULL(r.revenue_usd, 0) AS revenue_usd
  FROM days AS d LEFT JOIN revenue AS r ON r.order_date = d.day
)
SELECT order_date, revenue_usd,
       LAG(revenue_usd) OVER (ORDER BY order_date) AS previous_day_usd,
       SAFE_DIVIDE(revenue_usd - LAG(revenue_usd) OVER (ORDER BY order_date),
                   LAG(revenue_usd) OVER (ORDER BY order_date)) AS growth_ratio
FROM filled;

-- 4. Top 10 products by revenue per month. RANK keeps ties.
CREATE OR REPLACE TABLE marts.top_products_monthly AS
WITH sales AS (
  SELECT DATE_TRUNC(o.order_date, MONTH) AS month, i.product_id,
         ROUND(SUM(CAST(i.line_total AS FLOAT64) * o.rate_to_usd), 2) AS revenue_usd
  FROM curated.fact_order_items AS i
  JOIN curated.fact_orders AS o USING (order_id)
  WHERE o.order_status = 'completed'
  GROUP BY month, i.product_id
),
ranked AS (
  SELECT *, RANK() OVER (PARTITION BY month ORDER BY revenue_usd DESC) AS revenue_rank
  FROM sales
)
SELECT * FROM ranked WHERE revenue_rank <= 10;

-- 5. Reconciliation exceptions, after a two-day arrival grace window.
CREATE OR REPLACE VIEW marts.reconciliation_exceptions AS
SELECT * FROM curated.order_reconciliation
WHERE reconciliation_status != 'matched'
  AND order_date < DATE_SUB((SELECT MAX(order_date) FROM curated.order_reconciliation),
                            INTERVAL 1 DAY);

-- 6. Monthly revenue by region at order time, alongside current region.
CREATE OR REPLACE TABLE marts.monthly_region_revenue AS
SELECT DATE_TRUNC(o.order_date, MONTH) AS month,
       then_c.region AS region_at_order, now_c.region AS current_region,
       SUM(o.order_total_usd) AS revenue_usd
FROM curated.fact_orders AS o
JOIN curated.dim_customer AS then_c
  ON then_c.customer_key = o.customer_key
 AND o.order_date BETWEEN then_c.valid_from AND then_c.valid_to
JOIN curated.dim_customer AS now_c
  ON now_c.customer_key = o.customer_key AND now_c.is_current
WHERE o.order_status = 'completed'
GROUP BY month, region_at_order, current_region;

-- 7. Rolling 30-day repeat purchase rate by segment.
CREATE OR REPLACE TABLE marts.repeat_purchase_rate AS
WITH days AS (
  SELECT DISTINCT order_date AS as_of_date FROM curated.fact_orders
),
per_customer AS (
  SELECT d.as_of_date, o.customer_key, COUNT(*) AS orders
  FROM days AS d
  JOIN curated.fact_orders AS o
    ON o.order_date BETWEEN DATE_SUB(d.as_of_date, INTERVAL 29 DAY) AND d.as_of_date
  GROUP BY d.as_of_date, o.customer_key
)
SELECT p.as_of_date, c.segment, COUNT(*) AS customers,
       COUNTIF(p.orders > 1) AS repeat_customers,
       SAFE_DIVIDE(COUNTIF(p.orders > 1), COUNT(*)) AS repeat_rate
FROM per_customer AS p
JOIN curated.dim_customer AS c
  ON c.customer_key = p.customer_key AND p.as_of_date BETWEEN c.valid_from AND c.valid_to
GROUP BY p.as_of_date, c.segment;

-- 8. Marketing audience: consented customers only, no raw PII.
CREATE OR REPLACE VIEW marts.marketing_audience AS
SELECT customer_key, region, segment
FROM curated.dim_customer
WHERE is_current AND marketing_consent = 'Y' AND NOT is_inferred;
