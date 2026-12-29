resource "google_cloud_run_v2_service" "orders_api" {
  project  = var.project_id
  name     = "orders-api"
  location = var.region

  description = "Synthetic e-commerce Orders API"

  # Require IAM authentication; do not expose the service publicly.
  ingress = "INGRESS_TRAFFIC_ALL"

  deletion_protection = false

  template {
    service_account = google_service_account.application["orders_api"].email

    timeout = "60s"

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    max_instance_request_concurrency = 20

    containers {
      image = "${var.region}-docker.pkg.dev/${var.project_id}/ecommerce-apps/orders-api:v1"

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }

      env {
        name = "ORDERS_API_TOKEN"

        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.application_secrets["orders_api_token"].secret_id
            version = "latest"
          }
        }
      }

      env {
        name  = "CHAOS_ENABLED"
        value = "true"
      }

      env {
        name  = "DATASET_ORDERS"
        value = "1000000"
      }

      env {
        name  = "DATASET_DAYS"
        value = "60"
      }

      env {
        name  = "PAGE_SIZE_DEFAULT"
        value = "500"
      }

      env {
        name  = "PAGE_SIZE_MAX"
        value = "500"
      }

      env {
        name  = "RATE_LIMIT_RPS"
        value = "5"
      }
    }
  }

  depends_on = [
    google_project_service.required_apis,
    google_secret_manager_secret_iam_member.orders_api_token_access,
    google_artifact_registry_repository.ecommerce
  ]
}
