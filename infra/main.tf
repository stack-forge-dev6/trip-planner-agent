terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }
}

variable "project_id" {
  description = "GCP Project ID for deploying the synthetic Trip Planner Agent."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run and Secret Manager."
  type        = string
  default     = "us-central1"
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# Dedicated least-privilege service account for the agent runtime
resource "google_service_account" "agent_sa" {
  account_id   = "trip-planner-agent-sa"
  display_name = "Trip Planner Agent Runtime Service Account"
}

# Secret Manager secret placeholder (values injected out-of-band, never in code)
resource "google_secret_manager_secret" "agent_config_secret" {
  secret_id = "trip-planner-agent-config"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "agent_secret_access" {
  secret_id = google_secret_manager_secret.agent_config_secret.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.agent_sa.email}"
}

resource "google_project_iam_member" "agent_vertex_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.agent_sa.email}"
}
