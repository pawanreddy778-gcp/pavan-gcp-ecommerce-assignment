output "project_id" {
  description = "GCP project ID"
  value       = var.project_id
}

output "region" {
  description = "GCP deployment region"
  value       = var.region
}

output "landing_bucket" {
  description = "GCS landing bucket name"
  value       = google_storage_bucket.landing.name
}

output "raw_bucket" {
  description = "GCS raw bucket name"
  value       = google_storage_bucket.raw.name
}

output "processed_bucket" {
  description = "GCS processed bucket name"
  value       = google_storage_bucket.processed.name
}

output "bigquery_datasets" {
  description = "Created BigQuery dataset IDs"
  value = {
    for key, dataset in google_bigquery_dataset.datasets :
    key => dataset.dataset_id
  }
}