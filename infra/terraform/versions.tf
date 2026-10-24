terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.30, < 8.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # bucket zaklada infra/scripts/bootstrap.sh (stan nie moze trzymac sam siebie)
  backend "gcs" {
    bucket = "kuba-2026-tfstate"
    prefix = "arete"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
  zone    = var.zone

  default_labels = {
    app        = "arete"
    managed-by = "terraform"
  }
}
