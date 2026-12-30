"""Processed Parquet -> staging -> quality gate -> curated -> vault -> marts -> status.

Every step is safe to rerun. Usage: python scripts/bq_pipeline.py --run-date 2026-12-30
"""
import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from google.cloud import bigquery

PROJECT = "pavan-gcp-ecommerce-assignment"
LOCATION = "asia-south1"
STAGING = ["orders", "order_items", "reconciliation", "customers", "products", "fx_rates"]
SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def load_staging(client, name):
    prefix = f"gs://{PROJECT}-processed/{name}/"
    hive = bigquery.HivePartitioningOptions()
    hive.mode = "AUTO"
    hive.source_uri_prefix = prefix
    config = bigquery.LoadJobConfig(source_format="PARQUET", write_disposition="WRITE_TRUNCATE")
    config.hive_partitioning = hive
    job = client.load_table_from_uri(f"{prefix}*.parquet", f"{PROJECT}.staging.{name}",
                                     job_config=config)
    job.result()
    print(f"loaded staging.{name}: {job.output_rows} rows")


def load_vault(client):
    """Raw PII goes straight from the landing bucket into the restricted dataset."""
    columns = ["customer_id", "name", "email", "phone", "address",
               "region", "segment", "marketing_consent", "updated_at"]
    config = bigquery.LoadJobConfig(
        schema=[bigquery.SchemaField(c, "STRING") for c in columns],
        skip_leading_rows=1, ignore_unknown_values=True,
        allow_quoted_newlines=True, write_disposition="WRITE_TRUNCATE")
    client.load_table_from_uri(
        f"gs://{PROJECT}-landing/customers/*.csv",
        f"{PROJECT}.pii_vault.customer_contact_load", job_config=config).result()
    print("loaded pii_vault.customer_contact_load")


def run_sql(client, filename, params):
    text = (SQL_DIR / filename).read_text(encoding="utf-8")
    config = bigquery.QueryJobConfig(query_parameters=params)
    client.query(text, job_config=config).result()
    print(f"ran {filename}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    run_id = "bq-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    params = [bigquery.ScalarQueryParameter("run_date", "DATE", args.run_date),
              bigquery.ScalarQueryParameter("run_id", "STRING", run_id)]
    client = bigquery.Client(project=PROJECT, location=LOCATION)

    for name in STAGING:
        load_staging(client, name)

    run_sql(client, "01_quality_gate.sql", params)
    failed = list(client.query(
        "SELECT check_name, failed_rows FROM ops.dq_results WHERE run_id = @run_id AND NOT passed",
        job_config=bigquery.QueryJobConfig(query_parameters=params)).result())
    if failed:
        raise SystemExit(f"Quality gate failed, nothing published: {[dict(r) for r in failed]}")

    run_sql(client, "02_curated.sql", params)
    load_vault(client)
    run_sql(client, "03_vault.sql", [])
    run_sql(client, "04_marts.sql", params)
    run_sql(client, "05_status.sql", params)
    print(f"completed {run_id}")


if __name__ == "__main__":
    main()
