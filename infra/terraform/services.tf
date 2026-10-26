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
  stage           = var.stage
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

  env = merge(local.common_env, {
    PUBLIC_URL    = local.app_url
    COOKIE_SECURE = "true"
    # X-Forwarded-For od load balancera: "<klient>, <LB>"
    TRUSTED_PROXY_HOPS = "2"
    # worker przedstawia sie tokenem Google swojego konta serwisowego
    SERVICE_AUDIENCE = var.iap_oauth_client_id
    SERVICE_ACCOUNTS = google_service_account.svc["worker"].email
    SMTP_HOST        = var.smtp.host
    SMTP_PORT        = tostring(var.smtp.port)
    SMTP_USER        = var.smtp.user
    SMTP_TLS         = var.smtp.tls
    MAIL_FROM        = var.smtp.from
  })
  secrets = {
    DATABASE_URL        = google_secret_manager_secret.s["database-url"].secret_id
    GRAFANA_DB_PASSWORD = google_secret_manager_secret.s["grafana-db-password"].secret_id
    APP_DB_PASSWORD     = google_secret_manager_secret.s["app-db-password"].secret_id
    DATA_KEY            = google_secret_manager_secret.s["data-key"].secret_id
    SMTP_PASSWORD       = google_secret_manager_secret.s["smtp-password"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}

module "web" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "web"
  stage           = var.stage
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
  stage           = var.stage
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = data.google_compute_image.svc["worker"].self_link
  machine_type    = var.machine_types["worker"]
  service_account = google_service_account.svc["worker"].email
  spot            = var.spot
  data_disk_gb    = 10

  env = merge(local.common_env, {
    # przez sslip.io - niezalezne od DNS domeny i proxy Cloudflare
    ARETE_API_URL          = "https://${local.sslip_domain}"
    ARETE_SERVICE_AUDIENCE = var.iap_oauth_client_id
    # dopoki API stoi za IAP, token idzie tez w Proxy-Authorization
    ARETE_BEHIND_IAP = var.public_app ? "" : "1"
    ARETE_LOG_DIR    = "/code/logs"
  })
  secrets = {
    GARMIN_PERSONAL_API_KEY = google_secret_manager_secret.s["garmin-personal-api-key"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}

# Prometheus + Grafana + postgres-exporter. Dysk danych trzyma historie metryk.
module "monitoring" {
  source = "./modules/service"
  count  = var.deploy ? 1 : 0

  name            = "monitoring"
  stage           = var.stage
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
    GF_SERVER_ROOT_URL = var.grafana_host && var.domain != "" ? "https://grafana.${var.domain}/grafana/" : "${local.app_url}/grafana/"
  })
  secrets = {
    GRAFANA_DB_PASSWORD        = google_secret_manager_secret.s["grafana-db-password"].secret_id
    GF_SECURITY_ADMIN_PASSWORD = google_secret_manager_secret.s["grafana-admin-password"].secret_id
    DATA_SOURCE_NAME           = google_secret_manager_secret.s["postgres-exporter-dsn"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.readers]
}
