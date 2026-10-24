resource "google_artifact_registry_repository" "arete" {
  repository_id = "arete"
  location      = var.region
  format        = "DOCKER"
  description   = "Obrazy kontenerow Arete (api, web, worker)"

  # obrazy i tak sa wypiekane w obrazy maszyn - w rejestrze wystarczy kilka ostatnich
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition {
      tag_state  = "ANY"
      older_than = "1209600s" # 14 dni
    }
  }
}

locals {
  registry = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.arete.repository_id}"
}
