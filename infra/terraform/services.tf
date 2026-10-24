# Cztery uslugi, kazda na wlasnej maszynie / MIG-u. Obraz = najnowszy z rodziny
# arete-<usluga>; po wypieczeniu nowego `terraform apply` podmienia template,
# a MIG robi rolling update.

data "google_compute_image" "svc" {
  for_each = var.deploy ? toset(local.services) : toset([])
  family   = "arete-${each.key}"
  project  = var.project_id
}

locals {
  common_env = { TZ = "Europe/Warsaw" }
  app_url    = "https://${local.domain}"
}

module "api" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "api"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = data.google_compute_image.svc["api"].self_link
  machine_type    = var.machine_types["api"]
  service_account = google_service_account.svc["api"].email
  spot            = var.spot
  tags            = ["arete-http"]
  port            = 8000
  health_path     = "/api/health"
  max_size        = 2

  env = local.common_env
  secrets = {
    DATABASE_URL        = google_secret_manager_secret.s["database-url"].secret_id
    GRAFANA_DB_PASSWORD = google_secret_manager_secret.s["grafana-db-password"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}

module "web" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "web"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = data.google_compute_image.svc["web"].self_link
  machine_type    = var.machine_types["web"]
  service_account = google_service_account.svc["web"].email
  spot            = var.spot
  tags            = ["arete-http"]
  port            = 3000
  health_path     = "/"
  max_size        = 2

  env = local.common_env
}

# Dokladnie jedna instancja (dwa demony zsynchronizowalyby wszystko dwa razy).
# Tokeny sesji Garmina na dysku danych - przezywaja nowe wersje obrazu.
module "worker" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "worker"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = data.google_compute_image.svc["worker"].self_link
  machine_type    = var.machine_types["worker"]
  service_account = google_service_account.svc["worker"].email
  spot            = var.spot
  data_disk_gb    = 10

  env = merge(local.common_env, {
    ARETE_API_URL      = local.app_url
    ARETE_IAP_AUDIENCE = var.iap_oauth_client_id
    ARETE_LOG_DIR      = "/code/logs"
  })
  secrets = {
    GARMIN_EMAIL            = google_secret_manager_secret.s["garmin-email"].secret_id
    GARMIN_PASSWORD         = google_secret_manager_secret.s["garmin-password"].secret_id
    GARMIN_PERSONAL_API_KEY = google_secret_manager_secret.s["garmin-personal-api-key"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}

# Prometheus + Grafana + postgres-exporter. Dysk danych trzyma historie metryk.
module "monitoring" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "monitoring"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = data.google_compute_image.svc["monitoring"].self_link
  machine_type    = var.machine_types["monitoring"]
  service_account = google_service_account.svc["monitoring"].email
  spot            = var.spot
  tags            = ["arete-http", "arete-monitoring"]
  port            = 3000
  port_name       = "grafana"
  health_path     = "/grafana/api/health"
  data_disk_gb    = 10

  env = merge(local.common_env, {
    GRAFANA_DB_HOST    = "${local.db_host}:5432"
    GRAFANA_DB_SSLMODE = "require"
    GF_SERVER_ROOT_URL = "${local.app_url}/grafana/"
  })
  secrets = {
    GRAFANA_DB_PASSWORD        = google_secret_manager_secret.s["grafana-db-password"].secret_id
    GF_SECURITY_ADMIN_PASSWORD = google_secret_manager_secret.s["grafana-admin-password"].secret_id
    DATA_SOURCE_NAME           = google_secret_manager_secret.s["postgres-exporter-dsn"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}
