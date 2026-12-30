CREATE TABLE IF NOT EXISTS ops.dq_results (
  run_id STRING, checked_at TIMESTAMP, check_name STRING, failed_rows INT64, passed BOOL
);

INSERT INTO ops.dq_results
WITH checks AS (
  SELECT 'orders_unique' AS check_name, COUNT(*) AS failed_rows
  FROM (SELECT order_id FROM staging.orders GROUP BY order_id HAVING COUNT(*) > 1)
  UNION ALL
  SELECT 'items_unique', COUNT(*)
  FROM (SELECT item_id FROM staging.order_items GROUP BY item_id HAVING COUNT(*) > 1)
  UNION ALL
  SELECT 'orders_not_null', COUNTIF(order_id IS NULL OR customer_key IS NULL OR order_date IS NULL)
  FROM staging.orders
  UNION ALL
  SELECT 'orders_range', COUNTIF(order_total < 0 OR currency NOT IN ('USD', 'EUR', 'GBP', 'INR'))
  FROM staging.orders
  UNION ALL
  SELECT 'fx_complete', COUNTIF(fx_status != 'ok') FROM staging.orders
  UNION ALL
  SELECT 'orders_volume', IF(COUNT(*) = 0, 1, 0) FROM staging.orders
  UNION ALL
  SELECT 'reconciliation_mismatch_under_1pct',
         IF(SAFE_DIVIDE(COUNTIF(reconciliation_status = 'mismatch'),
                        COUNTIF(reconciliation_status IN ('matched', 'mismatch'))) > 0.01, 1, 0)
  FROM staging.reconciliation
)
SELECT @run_id, CURRENT_TIMESTAMP(), check_name, failed_rows, failed_rows = 0 FROM checks;
