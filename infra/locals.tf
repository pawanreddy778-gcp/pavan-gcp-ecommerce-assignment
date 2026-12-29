locals {
  project_id  = var.project_id
  region      = var.region
  zone        = var.zone
  environment = var.environment

  name_prefix = "ecommerce-${var.environment}"

  common_labels = {
    project     = "ecommerce-data-platform"
    environment = var.environment
    managed_by  = "terraform"
  }

  bucket_names = {
    landing   = "${var.project_id}-landing"
    raw       = "${var.project_id}-raw"
    processed = "${var.project_id}-processed"
  }

  dataset_names = {
    staging   = "staging"
    curated   = "curated"
    marts     = "marts"
    pii_vault = "pii_vault"
    ops       = "ops"
  }
}