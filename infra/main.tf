# Enable required Google Cloud APIs
resource "google_project_service" "required_apis" {
  for_each = toset([
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "serviceusage.googleapis.com",
    "storage.googleapis.com",
    "bigquery.googleapis.com",
    "run.googleapis.com",
    "cloudscheduler.googleapis.com",
    "secretmanager.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "compute.googleapis.com",
    "dataproc.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "pubsub.googleapis.com"
  ])

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# GCS landing bucket
resource "google_storage_bucket" "landing" {
  name                        = local.bucket_names.landing
  location                    = upper(var.region)
  uniform_bucket_level_access = true
  force_destroy               = false
  labels                      = local.common_labels

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.required_apis]
}

# GCS raw bucket
resource "google_storage_bucket" "raw" {
  name                        = local.bucket_names.raw
  location                    = upper(var.region)
  uniform_bucket_level_access = true
  force_destroy               = false
  labels                      = local.common_labels

  depends_on = [google_project_service.required_apis]
}

# GCS processed bucket
resource "google_storage_bucket" "processed" {
  name                        = local.bucket_names.processed
  location                    = upper(var.region)
  uniform_bucket_level_access = true
  force_destroy               = false
  labels                      = local.common_labels

  depends_on = [google_project_service.required_apis]
}

# BigQuery datasets
resource "google_bigquery_dataset" "datasets" {
  for_each = local.dataset_names

  dataset_id                 = each.value
  location                   = upper(var.region)
  description                = "E-commerce ${each.key} dataset managed by Terraform"
  delete_contents_on_destroy = false
  labels                     = local.common_labels

  depends_on = [google_project_service.required_apis]
}