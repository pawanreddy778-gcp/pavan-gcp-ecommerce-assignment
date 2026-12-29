variable "project_id" {
  description = "GCP project ID for the e-commerce data platform"
  type        = string
  default     = "pavan-gcp-ecommerce-assignment"
}

variable "region" {
  description = "GCP deployment region"
  type        = string
  default     = "asia-south1"
}

variable "zone" {
  description = "GCP deployment zone"
  type        = string
  default     = "asia-south1-a"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "dev"
}