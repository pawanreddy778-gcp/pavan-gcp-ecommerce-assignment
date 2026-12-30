resource "google_project_iam_member" "spark_dataproc_worker" {
  project = var.project_id
  role    = "roles/dataproc.worker"
  member  = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

resource "google_storage_bucket_iam_member" "spark_landing_read" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}

# Partition overwrite needs to replace objects.
resource "google_storage_bucket_iam_member" "spark_processed_write" {
  bucket = google_storage_bucket.processed.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}