output "url" {
  value = local.app_url
}

# zawsze dziala (certyfikat sslip.io) - test po wdrozeniu w CI
output "fallback_url" {
  value = "https://${local.sslip_domain}"
}

output "lb_ip" {
  value = google_compute_global_address.lb.address
}

output "registry" {
  description = "Tu CI wypycha obrazy kontenerow."
  value       = local.registry
}

output "sql_instance" {
  value = google_sql_database_instance.main.name
}

output "backups_bucket" {
  value = google_storage_bucket.backups.name
}

# do ustawienia jako zmienne repozytorium w GitHubie (nie sa tajne)
output "github_variables" {
  value = {
    GCP_PROJECT_ID             = var.project_id
    GCP_WIF_PROVIDER           = google_iam_workload_identity_pool_provider.github.name
    GCP_CI_SERVICE_ACCOUNT     = google_service_account.ci.email
    GCP_CI_DEV_SERVICE_ACCOUNT = google_service_account.ci_dev.email
    GCP_PACKER_SA              = google_service_account.packer.email
    GCP_REGISTRY               = local.registry
  }
}

output "grafana_admin_password_cmd" {
  value = "gcloud secrets versions access latest --secret=arete-grafana-admin-password"
}

output "dev_url" {
  value = local.dev ? "https://${local.dev_domain}" : "DEV wylaczony (dev_enabled = false)"
}

output "grafana_url" {
  value = local.grafana_host ? "https://${local.grafana_domain}/grafana/" : "https://${local.domain}/grafana/"
}
