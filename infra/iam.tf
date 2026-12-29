# File generator: write generated files to landing
resource "google_storage_bucket_iam_member" "file_generator_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.application["file_generator"].email}"
}

# Orders extractor: read landing files
resource "google_storage_bucket_iam_member" "extractor_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.application["orders_extractor"].email}"
}

# Orders extractor: write raw responses
resource "google_storage_bucket_iam_member" "extractor_raw" {
  bucket = google_storage_bucket.raw.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.application["orders_extractor"].email}"
}

# Spark: read raw data
resource "google_storage_bucket_iam_member" "spark_raw" {
  bucket = google_storage_bucket.raw.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

# Spark: write processed data
resource "google_storage_bucket_iam_member" "spark_processed" {
  bucket = google_storage_bucket.processed.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

# Spark: BigQuery dataset permissions
resource "google_bigquery_dataset_iam_member" "spark_datasets" {
  for_each = toset(["staging", "curated"])

  project    = var.project_id
  dataset_id = google_bigquery_dataset.datasets[each.key].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

# Spark: submit BigQuery jobs
resource "google_project_iam_member" "spark_bigquery_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

# Airflow: submit BigQuery jobs
resource "google_project_iam_member" "airflow_bigquery_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.application["airflow"].email}"
}

# Airflow: invoke Cloud Run services
resource "google_project_iam_member" "airflow_run_invoker" {
  project = var.project_id
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_service_account.application["airflow"].email}"
}

# Status API: read marts dataset
resource "google_bigquery_dataset_iam_member" "status_marts_reader" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.datasets["marts"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.application["status_api"].email}"
}

# Status API: read operational dataset
resource "google_bigquery_dataset_iam_member" "status_ops_reader" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.datasets["ops"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.application["status_api"].email}"
}

# PII lookup: read restricted PII vault
resource "google_bigquery_dataset_iam_member" "pii_vault_reader" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.datasets["pii_vault"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.application["pii_lookup"].email}"
}

# PII lookup: write audit records
resource "google_bigquery_dataset_iam_member" "pii_ops_editor" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.datasets["ops"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.application["pii_lookup"].email}"
}

# Airflow: manage Dataproc jobs
resource "google_project_iam_member" "airflow_dataproc_editor" {
  project = var.project_id
  role    = "roles/dataproc.editor"
  member  = "serviceAccount:${google_service_account.application["airflow"].email}"
}

resource "google_cloud_run_v2_service_iam_member" "extractor_invokes_orders_api" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.orders_api.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.application["orders_extractor"].email}"
}