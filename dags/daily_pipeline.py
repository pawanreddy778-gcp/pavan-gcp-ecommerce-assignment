"""Daily pipeline. The data date is the logical date (ds), never the wall clock."""
import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.google.cloud.operators.bigquery import (
    BigQueryCheckOperator, BigQueryInsertJobOperator)
from airflow.providers.google.cloud.operators.cloud_run import CloudRunExecuteJobOperator
from airflow.providers.google.cloud.operators.dataproc import (
    DataprocCreateClusterOperator, DataprocDeleteClusterOperator,
    DataprocSubmitJobOperator)
from airflow.providers.google.cloud.sensors.gcs import GCSObjectExistenceSensor

PROJECT = "pavan-gcp-ecommerce-assignment"
REGION = "asia-south1"
RAW, LANDING, PROCESSED = (f"{PROJECT}-{z}" for z in ("raw", "landing", "processed"))
CODE = f"gs://{PROCESSED}/code/current"
LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "7"))


def alert(context):
    ti = context["task_instance"]
    message = (f"Pipeline failed: dag={ti.dag_id} task={ti.task_id} date={context['ds']} "
               f"error={context.get('exception')} log={ti.log_url}")
    logging.error(message)
    webhook = os.getenv("ALERT_WEBHOOK_URL")
    if webhook:
        urllib.request.urlopen(urllib.request.Request(
            webhook, data=json.dumps({"text": message}).encode(),
            headers={"Content-Type": "application/json"}), timeout=10)


def date_param(name, value, kind):
    return {"name": name, "parameterType": {"type": kind}, "parameterValue": {"value": value}}


def sql_task(task_id, filename):
    return BigQueryInsertJobOperator(
        task_id=task_id, location=REGION, project_id=PROJECT,
        configuration={"query": {
            "query": "{% include 'sql/" + filename + "' %}",
            "useLegacySql": False,
            "parameterMode": "NAMED",
            "queryParameters": [
                date_param("run_date", "{{ data_interval_end | ds }}", "DATE"),
                date_param("run_id", "{{ run_id }}", "STRING")]}})


def load_task(task_id, table, load):
    dataset, name = table.split(".")
    return BigQueryInsertJobOperator(
        task_id=task_id, location=REGION, project_id=PROJECT,
        configuration={"load": {
            "destinationTable": {"projectId": PROJECT, "datasetId": dataset, "tableId": name},
            "writeDisposition": "WRITE_TRUNCATE", **load}})


with DAG(
    dag_id="daily_pipeline",
    start_date=datetime(2026, 12, 1),
    schedule="0 2 * * *",
    catchup=False,
    max_active_runs=1,  # two runs can never write at the same time
    template_searchpath="/opt/airflow",
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "retry_exponential_backoff": True,
        "execution_timeout": timedelta(minutes=45),
        "on_failure_callback": alert,
    },
) as dag:
    extract = CloudRunExecuteJobOperator(
        task_id="extract_orders", project_id=PROJECT, region=REGION,
        job_name="orders-extractor", pool="orders_api",
        overrides={"container_overrides": [
            {"env": [{"name": "AIRFLOW_LOGICAL_DATE", "value": "{{ ds }}"}]}]})

    # Waits without holding a worker. After 4 hours (06:00 UTC) the run continues,
    # and the day stays PROVISIONAL until a later run picks up the late file.
    wait_items = GCSObjectExistenceSensor(
        task_id="wait_for_items_file", bucket=LANDING,
        object="order_items/data_date={{ ds }}/daily.csv._SUCCESS",
        mode="reschedule", poke_interval=600, timeout=4 * 60 * 60,
        soft_fail=True, execution_timeout=None, retries=0)

    # A temporary single-node cluster: 4 CPUs fits the trial quota next to the VM.
    cluster_name = "pipeline-{{ ds_nodash }}"
    create_cluster = DataprocCreateClusterOperator(
        task_id="create_spark_cluster", project_id=PROJECT, region=REGION,
        cluster_name=cluster_name, trigger_rule="none_failed",
        cluster_config={
            "gce_cluster_config": {
                "service_account": f"spark-processor@{PROJECT}.iam.gserviceaccount.com",
                "service_account_scopes": ["https://www.googleapis.com/auth/cloud-platform"],
                "subnetwork_uri": "default",
                "internal_ip_only": True},
            "master_config": {
                "num_instances": 1, "machine_type_uri": "n2-standard-4",
                "disk_config": {"boot_disk_type": "pd-standard", "boot_disk_size_gb": 100}},
            "worker_config": {"num_instances": 0},
            "software_config": {
                "image_version": "2.2-debian12",
                "properties": {"dataproc:dataproc.allow.zero.workers": "true"}},
            "lifecycle_config": {"idle_delete_ttl": {"seconds": 1800}},
        })

    spark = DataprocSubmitJobOperator(
        task_id="process_with_spark", project_id=PROJECT, region=REGION,
        job={
            "reference": {"project_id": PROJECT},
            "placement": {"cluster_name": cluster_name},
            "pyspark_job": {
                "main_python_file_uri": f"{CODE}/job.py",
                "python_file_uris": [f"{CODE}/transforms.py"],
                "args": [
                    f"--project={PROJECT}", f"--raw={RAW}", f"--landing={LANDING}",
                    f"--processed={PROCESSED}",
                    "--start={{ macros.ds_add(ds, -" + str(LOOKBACK_DAYS - 1) + ") }}",
                    "--end={{ ds }}",
                    "--run-id={{ ds_nodash }}-{{ ti.try_number }}"]},
        })

    # Delete the cluster even when the job fails.
    delete_cluster = DataprocDeleteClusterOperator(
        task_id="delete_spark_cluster", project_id=PROJECT, region=REGION,
        cluster_name=cluster_name, trigger_rule="all_done")

    staging = []
    for name in ["orders", "order_items", "reconciliation", "customers", "products", "fx_rates"]:
        prefix = f"gs://{PROCESSED}/{name}/"
        staging.append(load_task(f"load_{name}", f"staging.{name}", {
            "sourceUris": [f"{prefix}*.parquet"], "sourceFormat": "PARQUET",
            "hivePartitioningOptions": {"mode": "AUTO", "sourceUriPrefix": prefix}}))

    gate = sql_task("run_quality_checks", "01_quality_gate.sql")
    enforce = BigQueryCheckOperator(
        task_id="enforce_quality_gate", location=REGION, use_legacy_sql=False, retries=0,
        sql="SELECT COUNTIF(NOT passed) = 0 AND COUNT(*) > 0 FROM ops.dq_results "
            "WHERE run_id = '{{ run_id }}'")
    curated = sql_task("merge_curated", "02_curated.sql")

    columns = ["customer_id", "name", "email", "phone", "address",
               "region", "segment", "marketing_consent", "updated_at"]
    vault_load = load_task("load_vault", "pii_vault.customer_contact_load", {
        "sourceUris": [f"gs://{LANDING}/customers/*.csv"], "sourceFormat": "CSV",
        "skipLeadingRows": 1, "ignoreUnknownValues": True, "allowQuotedNewlines": True,
        "schema": {"fields": [{"name": c, "type": "STRING"} for c in columns]}})
    vault = sql_task("publish_vault", "03_vault.sql")
    marts = sql_task("build_marts", "04_marts.sql")
    status = sql_task("record_partition_status", "05_status.sql")

    extract >> wait_items >> create_cluster >> spark >> staging >> gate >> enforce >> curated
    curated >> vault_load >> vault >> marts >> status
    spark >> delete_cluster
