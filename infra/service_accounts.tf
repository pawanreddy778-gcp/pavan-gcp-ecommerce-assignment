
locals {
  service_accounts = {
    orders_api = {
      account_id   = "orders-api"
      display_name = "E-commerce Orders API"
    }

    file_generator = {
      account_id   = "file-generator"
      display_name = "E-commerce File Generator"
    }

    orders_extractor = {
      account_id   = "orders-extractor"
      display_name = "E-commerce Orders Extractor"
    }

    spark_processor = {
      account_id   = "spark-processor"
      display_name = "E-commerce Spark Processor"
    }

    airflow = {
      account_id   = "ecommerce-airflow"
      display_name = "E-commerce Airflow Orchestrator"
    }

    status_api = {
      account_id   = "status-api"
      display_name = "E-commerce Status API"
    }

    pii_lookup = {
      account_id   = "pii-lookup"
      display_name = "E-commerce PII Lookup Service"
    }

    build = {
      account_id   = "ecommerce-build"
      display_name = "E-commerce Application Build Service"
    }
  }
}

resource "google_service_account" "application" {
  for_each = local.service_accounts

  project      = var.project_id
  account_id   = each.value.account_id
  display_name = each.value.display_name
  description  = "Dedicated identity for the ${each.value.display_name} component."

  depends_on = [
    google_project_service.required_apis
  ]
}