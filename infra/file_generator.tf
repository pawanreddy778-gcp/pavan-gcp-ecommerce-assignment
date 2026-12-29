resource "google_cloud_run_v2_job" "file_generator" {
  project             = var.project_id
  name                = "file-generator"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.application["file_generator"].email
      timeout         = "3600s"
      max_retries     = 1

      containers {
        image = "${var.region}-docker.pkg.dev/${var.project_id}/ecommerce-apps/file-generator:20261229-160504"

        resources {
          limits = {
            cpu    = "1"
            memory = "2Gi"
          }
        }

        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "LANDING_BUCKET"
          value = google_storage_bucket.landing.name
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_runs_generator" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.file_generator.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.application["file_generator"].email}"
}

# Hourly, so that late files are delivered. Published files are skipped.
resource "google_cloud_scheduler_job" "file_generator" {
  project   = var.project_id
  region    = var.region
  name      = "file-generator-hourly"
  schedule  = "0 * * * *"
  time_zone = "Etc/UTC"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.file_generator.name}:run"

    oauth_token {
      service_account_email = google_service_account.application["file_generator"].email
    }
  }
}
