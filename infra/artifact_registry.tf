
resource "google_artifact_registry_repository" "ecommerce" {
  project       = var.project_id
  location      = var.region
  repository_id = "ecommerce-apps"
  description   = "Docker images for the e-commerce data platform"
  format        = "DOCKER"

  labels = local.common_labels

  depends_on = [
    google_project_service.required_apis
  ]
}

# Only the dedicated build identity can publish application images.
resource "google_artifact_registry_repository_iam_member" "build_writer" {
  project    = var.project_id
  location   = google_artifact_registry_repository.ecommerce.location
  repository = google_artifact_registry_repository.ecommerce.name
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.application["build"].email}"
}
