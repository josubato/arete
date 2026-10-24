# GitHub Actions loguje sie do GCP bez kluczy: Workload Identity Federation.
# Token OIDC z GitHuba jest wymieniany na krotki token konta arete-ci - tylko
# dla tego repozytorium i tylko z galezi main.

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  display_name              = "GitHub Actions"
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
    "attribute.ref"        = "assertion.ref"
  }
  attribute_condition = "assertion.repository == \"${var.github_repo}\" && assertion.ref == \"refs/heads/main\""

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account" "ci" {
  account_id   = "arete-ci"
  display_name = "Arete CI/CD (GitHub Actions)"
}

resource "google_service_account_iam_member" "ci_wif" {
  service_account_id = google_service_account.ci.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repo}"
}

# CI robi pelne terraform apply, wiec potrzebuje szerokich uprawnien w projekcie.
# Granica bezpieczenstwa to warunek WIF wyzej (prywatne repo, tylko main).
resource "google_project_iam_member" "ci" {
  for_each = toset([
    "roles/editor",
    "roles/resourcemanager.projectIamAdmin",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountUser",
    "roles/iam.workloadIdentityPoolAdmin",
    "roles/secretmanager.admin",
    "roles/iap.admin",
    "roles/iap.tunnelResourceAccessor",
    "roles/servicenetworking.networksAdmin",
    "roles/storage.admin",
    "roles/artifactregistry.writer",
    "roles/pubsub.admin", # IAM tematu budzetu (wylacznik)
  ])
  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.ci.email}"
}
