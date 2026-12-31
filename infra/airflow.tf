locals {
  airflow_member = "serviceAccount:${google_service_account.application["airflow"].email}"
  airflow_files = merge(
    { "airflow/docker-compose.yml" = "${path.module}/../airflow/docker-compose.yml" },
    { for f in fileset("${path.module}/../dags", "*.py") : "airflow/dags/${f}" => "${path.module}/../dags/${f}" },
    { for f in fileset("${path.module}/../sql", "*.sql") : "airflow/sql/${f}" => "${path.module}/../sql/${f}" },
    { for f in ["job.py", "transforms.py"] : "code/current/${f}" => "${path.module}/../spark/${f}" }
  )
}

resource "google_storage_bucket_object" "pipeline_code" {
  for_each = local.airflow_files
  bucket   = google_storage_bucket.processed.name
  name     = each.key
  source   = each.value
}

resource "google_storage_bucket_iam_member" "airflow_reads" {
  for_each = {
    landing   = google_storage_bucket.landing.name
    processed = google_storage_bucket.processed.name
  }
  bucket = each.value
  role   = "roles/storage.objectViewer"
  member = local.airflow_member
}

resource "google_bigquery_dataset_iam_member" "airflow_datasets" {
  for_each   = toset(["staging", "curated", "marts", "ops", "pii_vault"])
  dataset_id = google_bigquery_dataset.datasets[each.key].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = local.airflow_member
}

resource "google_cloud_run_v2_job_iam_member" "airflow_runs_extractor" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.orders_extractor.name
  role     = "roles/run.developer"
  member   = local.airflow_member
}

resource "google_service_account_iam_member" "airflow_acts_as_spark" {
  service_account_id = google_service_account.application["spark_processor"].name
  role               = "roles/iam.serviceAccountUser"
  member             = local.airflow_member
}

resource "google_project_iam_member" "airflow_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = local.airflow_member
}

# The web UI listens on localhost only; reach it through an SSH tunnel.
resource "google_compute_instance" "airflow" {
  project      = var.project_id
  name         = "airflow"
  zone         = "${var.region}-a"
  machine_type = "e2-standard-2"

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-12"
      size  = 30
    }
  }

  network_interface {
    network = "default"
    access_config {}
  }

  service_account {
    email  = google_service_account.application["airflow"].email
    scopes = ["cloud-platform"]
  }

  metadata = {
    code-bucket = google_storage_bucket.processed.name
  }
  metadata_startup_script = replace(file("${path.module}/../airflow/startup.sh"), "\r", "")

  allow_stopping_for_update = true
  depends_on = [
    google_storage_bucket_object.pipeline_code,
    google_storage_bucket_iam_member.airflow_reads
  ]
}

# Lets Airflow poll the long-running operation of a job it started.
resource "google_project_iam_custom_role" "run_operation_reader" {
  project     = var.project_id
  role_id     = "runOperationReader"
  title       = "Cloud Run operation reader"
  permissions = ["run.operations.get"]
}

resource "google_project_iam_member" "airflow_reads_run_operations" {
  project = var.project_id
  role    = google_project_iam_custom_role.run_operation_reader.name
  member  = local.airflow_member
}
