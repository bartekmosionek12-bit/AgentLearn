terraform {
  required_version = "= 1.14.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 7.12.0"
    }
  }
}

provider "google" {
  project = "am-training-demo"
  region  = "europe-west1"
}

resource "google_service_account" "am_agent" {
  account_id = "am-agent"
}

resource "google_storage_bucket" "am_data" {
  name     = "am-training-data"
  location = "EU"
}

resource "google_cloud_run_v2_service" "am_agent" {
  name     = "am-agent"
  location = "europe-west1"
  template {
    containers {
      image = "example.invalid/am-demo"
    }
  }
}
