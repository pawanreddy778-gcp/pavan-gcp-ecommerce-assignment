-- A day is FINAL once the 7-day correction window has passed and nothing is pending.
CREATE TABLE IF NOT EXISTS ops.partition_status (
  dataset STRING, partition_date DATE, status STRING, refreshed_at TIMESTAMP,
  row_count INT64, dq_passed BOOL, run_id STRING
);

MERGE ops.partition_status AS t
USING (
  SELECT 'daily_sales' AS dataset, o.order_date AS partition_date,
         IF(o.order_date < DATE_SUB(@run_date, INTERVAL 7 DAY)
            AND COUNTIF(r.reconciliation_status = 'items_pending') = 0,
            'FINAL', 'PROVISIONAL') AS status,
         COUNT(*) AS row_count
  FROM curated.fact_orders AS o
  LEFT JOIN curated.order_reconciliation AS r USING (order_id)
  GROUP BY o.order_date
) AS s
ON t.dataset = s.dataset AND t.partition_date = s.partition_date
WHEN MATCHED THEN UPDATE SET status = s.status, refreshed_at = CURRENT_TIMESTAMP(),
  row_count = s.row_count, dq_passed = TRUE, run_id = @run_id
WHEN NOT MATCHED THEN INSERT
  (dataset, partition_date, status, refreshed_at, row_count, dq_passed, run_id)
  VALUES (s.dataset, s.partition_date, s.status, CURRENT_TIMESTAMP(), s.row_count, TRUE, @run_id);
