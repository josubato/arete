# Zrzuty bazy: import z laptopa (infra/scripts/migrate-db.sh) i eksport przed
# przeprowadzka na nowe konto w styczniu. Dane zdrowotne - bez dostepu publicznego.
resource "google_storage_bucket" "backups" {
  name                        = "${var.project_id}-arete-backups"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }
}

# Cloud SQL importuje/eksportuje pliki wlasnym kontem serwisowym
resource "google_storage_bucket_iam_member" "sql_backups" {
  bucket = google_storage_bucket.backups.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_sql_database_instance.main.service_account_email_address}"
}
