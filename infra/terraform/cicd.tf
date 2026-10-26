# GitHub Actions loguje sie do GCP bez kluczy: Workload Identity Federation.
# Token OIDC z GitHuba jest wymieniany na krotki token - tylko dla tego
# repozytorium i tylko z dwoch galezi:
#   main -> arete-ci     (pelne terraform apply PROD),
#   dev  -> arete-ci-dev (obrazy i wymiana maszyn DEV - bez sekretow i IAM).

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
  attribute_condition = "assertion.repository == \"${var.github_repo}\" && assertion.ref in [\"refs/heads/main\", \"refs/heads/dev\"]"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account" "ci" {
  account_id   = "arete-ci"
  display_name = "Arete CI/CD (GitHub Actions)"
}

# tylko main - galaz dev nie dostanie konta z prawem do calego projektu
resource "google_service_account_iam_member" "ci_wif" {
  service_account_id = google_service_account.ci.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.ref/refs/heads/main"

  # nowe powiazanie powstaje przed usunieciem starego - CI nie traci dostepu
  lifecycle {
    create_before_destroy = true
  }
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

# ---------- CI galezi dev ----------
# Piecze obrazy arete-dev-* (Packer) i wymienia maszyny DEV. Nie czyta
# sekretow, nie zmienia IAM ani bazy - kod z galezi dev nie dosiegnie danych PROD.

resource "google_service_account" "ci_dev" {
  account_id   = "arete-ci-dev"
  display_name = "Arete CI/CD DEV (galaz dev)"
}

resource "google_service_account_iam_member" "ci_dev_wif" {
  service_account_id = google_service_account.ci_dev.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.ref/refs/heads/dev"

  # nowe powiazanie powstaje przed usunieciem starego - CI nie traci dostepu
  lifecycle {
    create_before_destroy = true
  }
}

resource "google_project_iam_member" "ci_dev" {
  for_each = toset([
    "roles/artifactregistry.writer",    # kontenery
    "roles/compute.instanceAdmin.v1",   # maszyna Packera, rolling replace MIG-ow DEV
    "roles/compute.storageAdmin",       # obrazy maszyn
    "roles/iap.tunnelResourceAccessor", # SSH Packera tunelem IAP
  ])
  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.ci_dev.email}"
}

# maszyny moze uruchamiac tylko z kontem Packera i kontami DEV
resource "google_service_account_iam_member" "ci_dev_act_as" {
  for_each = merge(
    { packer = google_service_account.packer.name },
    { for k, sa in google_service_account.dev : "dev-${k}" => sa.name },
  )
  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.ci_dev.email}"
}
