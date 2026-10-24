# Sekrety w Secret Managerze. Maszyny czytaja je przy starcie (arete-config)
# do /run/arete/env (tmpfs) - nic nie lezy na dysku ani w metadanych.

resource "random_password" "grafana_db" {
  length  = 32
  special = false
}

# rola arete_app - praca API pod row level security
resource "random_password" "app_db" {
  length  = 32
  special = false
}

# klucz glowny danych (maile, tokeny Garmina). UWAGA: zgubiony = zaszyfrowane
# dane nie do odczytu. Przy przenosinach na nowe konto GCP przenosimy go
# razem z baza (infra/README.md), nie generujemy nowego.
resource "random_bytes" "data_key" {
  length = 32
}

resource "random_password" "grafana_admin" {
  length  = 24
  special = false
}

locals {
  # generowane tutaj - wartosc zna tylko Terraform (stan w prywatnym buckecie)
  generated_secrets = {
    "database-url"           = "postgresql+psycopg://arete:${random_password.db.result}@${local.db_host}:5432/arete?sslmode=require"
    "grafana-db-password"    = random_password.grafana_db.result
    "grafana-admin-password" = random_password.grafana_admin.result
    "postgres-exporter-dsn"  = "postgresql://arete:${random_password.db.result}@${local.db_host}:5432/arete?sslmode=require"
    "app-db-password"        = random_password.app_db.result
    "data-key"               = random_bytes.data_key.base64
  }
  generated_secret_names = ["database-url", "grafana-db-password", "grafana-admin-password", "postgres-exporter-dsn",
  "app-db-password", "data-key"]

  # wartosci dodaje Kuba: infra/scripts/push-secrets.sh (z .env) i seed-garmin-tokens.sh
  manual_secret_names = ["garmin-email", "garmin-password", "garmin-personal-api-key", "garmin-tokens", "smtp-password"]
}

resource "google_secret_manager_secret" "s" {
  for_each  = toset(concat(local.generated_secret_names, local.manual_secret_names))
  secret_id = "arete-${each.key}"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }
}

resource "google_secret_manager_secret_version" "generated" {
  for_each    = toset(local.generated_secret_names)
  secret      = google_secret_manager_secret.s[each.key].id
  secret_data = local.generated_secrets[each.key]
}

# kto czyta ktore sekrety (zasada najmniejszych uprawnien)
locals {
  secret_readers = {
    api = ["database-url", "grafana-db-password", "app-db-password", "data-key", "smtp-password"]
    # hasla Garmina juz nie - worker dostaje zaszyfrowane tokeny kont z API
    worker     = ["garmin-personal-api-key", "garmin-tokens"]
    monitoring = ["grafana-db-password", "grafana-admin-password", "postgres-exporter-dsn"]
  }
  secret_grants = merge([
    for svc, names in local.secret_readers : {
      for n in names : "${svc}/${n}" => { svc = svc, secret = n }
    }
  ]...)
}

resource "google_secret_manager_secret_iam_member" "readers" {
  for_each  = local.secret_grants
  secret_id = google_secret_manager_secret.s[each.value.secret].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.svc[each.value.svc].email}"
}
