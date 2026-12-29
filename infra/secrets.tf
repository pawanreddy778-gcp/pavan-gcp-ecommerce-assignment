# Secret Manager secrets for application credentials and tokenization
locals {
  secret_definitions = {
    orders_api_token = {
      secret_id   = "orders-api-token"
      description = "Authentication token for the synthetic orders API"
    }

    pii_tokenization_key = {
      secret_id   = "pii-tokenization-key"
      description = "Key used for stable customer PII tokenization"
    }
  }
}

resource "google_secret_manager_secret" "application_secrets" {
  for_each = local.secret_definitions

  project   = var.project_id
  secret_id = each.value.secret_id

  replication {
    auto {}
  }

  labels = local.common_labels

  depends_on = [
    google_project_service.required_apis
  ]
}

# Orders API: access its authentication token
resource "google_secret_manager_secret_iam_member" "orders_api_token_access" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.application_secrets["orders_api_token"].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.application["orders_api"].email}"
}

# Extractor: access the orders API authentication token
resource "google_secret_manager_secret_iam_member" "extractor_token_access" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.application_secrets["orders_api_token"].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.application["orders_extractor"].email}"
}

# Spark: access the tokenization key
resource "google_secret_manager_secret_iam_member" "spark_tokenization_access" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.application_secrets["pii_tokenization_key"].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.application["spark_processor"].email}"
}