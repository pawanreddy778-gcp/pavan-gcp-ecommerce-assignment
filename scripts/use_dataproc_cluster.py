import re
from pathlib import Path

path = Path("dags/daily_pipeline.py")
text = path.read_text(encoding="utf-8")

text = text.replace(
    "import DataprocCreateBatchOperator",
    "import (\n    DataprocCreateClusterOperator, DataprocDeleteClusterOperator,\n    DataprocSubmitJobOperator)")

block = '''    # A temporary single-node cluster: 4 CPUs fits the trial quota next to the VM.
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

'''
start = text.index("    spark = DataprocCreateBatchOperator(")
end = text.index("    staging = []")
text = text[:start] + block + text[end:]

old = "extract >> wait_items >> spark >> staging >> gate"
assert old in text
text = text.replace(old, "extract >> wait_items >> create_cluster >> spark >> staging >> gate")
text = text.rstrip() + "\n    spark >> delete_cluster\n"
path.write_text(text, encoding="utf-8")
print("DAG updated")
