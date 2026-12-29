resource "google_cloud_run_v2_job" "orders_extractor" {
  project             = var.project_id
  name                = "orders-extractor"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.application["orders_extractor"].email
      timeout         = "1800s"
      max_retries     = 0

      containers {
        image = "${var.region}-docker.pkg.dev/${var.project_id}/ecommerce-apps/orders-extractor:20261229-152807"

        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "ORDERS_API_URL"
          value = google_cloud_run_v2_service.orders_api.uri
        }
        env {
          name  = "RAW_BUCKET"
          value = google_storage_bucket.raw.name
        }
        env {
          name  = "ORDERS_API_TOKEN_SECRET"
          value = google_secret_manager_secret.application_secrets["orders_api_token"].secret_id
        }
      }
    }
  }
}
