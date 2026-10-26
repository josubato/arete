# Srodowisko DEV: dev.<domain>, tylko dla iap_members (IAP przed strona i API).
#
# Tanio i obok PROD:
#   - te same moduly maszyn co PROD (stage = "dev"), najmniejsze maszyny spot,
#     bez autoskalera i bez monitoringu (Prometheus PROD i tak widzi maszyny DEV),
#   - ten sam load balancer i adres IP (regula hosta dev.<domain>), bez drugiego LB,
#   - osobna baza arete_dev na tej samej instancji Cloud SQL, z wlasnym
#     wlascicielem i wlasna rola aplikacji (arete_dev_app); do bazy PROD rola
#     DEV sie nie polaczy (REVOKE CONNECT ... FROM PUBLIC w app/migrate.py),
#   - osobne konta serwisowe i sekrety - maszyna DEV nie przeczyta hasla do
#     bazy PROD ani klucza danych PROD.
#
# Obrazy: galaz `dev` w GitHubie piecze rodziny arete-dev-<usluga>, a CI
# wymienia maszyny DEV (rolling replace) bez terraform apply. Szablony maszyn
# wskazuja rodzine obrazow, wiec nowa maszyna bierze najnowszy obraz.
#
# Pierwsze wlaczenie (kolejnosc ma znaczenie):
#   1. push galezi dev  -> powstaja obrazy arete-dev-api / arete-dev-web,
#   2. rekord A dev.<domain> -> IP load balancera (Cloudflare: szara chmurka),
#   3. dev_enabled = true w terraform.tfvars -> terraform apply.

locals {
  dev          = var.deploy && var.dev_enabled && var.domain != ""
  dev_domain   = "dev.${var.domain}"
  dev_services = local.dev ? concat(["api", "web"], var.dev_worker ? ["worker"] : []) : []
  dev_image    = "projects/${var.project_id}/global/images/family/arete-dev-"
}

# ---------- konta serwisowe ----------

resource "google_service_account" "dev" {
  for_each     = toset(local.dev_services)
  account_id   = "arete-dev-${each.key}"
  display_name = "Arete DEV ${each.key}"
}

resource "google_project_iam_member" "dev" {
  for_each = { for pair in setproduct(local.dev_services, local.common_roles) : "${pair[0]}/${pair[1]}" => pair }
  project  = var.project_id
  role     = each.value[1]
  member   = "serviceAccount:${google_service_account.dev[each.value[0]].email}"
}

# ---------- baza ----------

resource "google_sql_database" "dev" {
  count    = local.dev ? 1 : 0
  name     = "arete_dev"
  instance = google_sql_database_instance.main.name
}

resource "random_password" "dev_db" {
  count   = local.dev ? 1 : 0
  length  = 32
  special = false
}

resource "random_password" "dev_app_db" {
  count   = local.dev ? 1 : 0
  length  = 32
  special = false
}

# osobny klucz danych - zrzut bazy DEV nie odszyfruje niczego z PROD i odwrotnie
resource "random_bytes" "dev_data_key" {
  count  = local.dev ? 1 : 0
  length = 32
}

resource "google_sql_user" "dev" {
  count    = local.dev ? 1 : 0
  name     = "arete_dev"
  instance = google_sql_database_instance.main.name
  password = random_password.dev_db[0].result
}

# ---------- sekrety ----------

locals {
  dev_secrets = local.dev ? {
    "dev-database-url"    = "postgresql+psycopg://arete_dev:${random_password.dev_db[0].result}@${local.db_host}:5432/arete_dev?sslmode=require"
    "dev-app-db-password" = random_password.dev_app_db[0].result
    "dev-data-key"        = random_bytes.dev_data_key[0].base64
  } : {}
}

resource "google_secret_manager_secret" "dev" {
  for_each  = toset(keys(local.dev_secrets))
  secret_id = "arete-${each.key}"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }
}

resource "google_secret_manager_secret_version" "dev" {
  for_each    = toset(keys(local.dev_secrets))
  secret      = google_secret_manager_secret.dev[each.key].id
  secret_data = local.dev_secrets[each.key]
}

# API DEV: wlasne sekrety + haslo SMTP (ta sama skrzynka nadawcza co PROD)
resource "google_secret_manager_secret_iam_member" "dev" {
  for_each  = toset(local.dev ? keys(local.dev_secrets) : [])
  secret_id = google_secret_manager_secret.dev[each.key].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.dev["api"].email}"
}

resource "google_secret_manager_secret_iam_member" "dev_smtp" {
  count     = local.dev ? 1 : 0
  secret_id = google_secret_manager_secret.s["smtp-password"].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.dev["api"].email}"
}

# ---------- maszyny ----------

module "dev_api" {
  source = "./modules/service"
  count  = local.dev ? 1 : 0

  name            = "api"
  stage           = "dev"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = "${local.dev_image}api"
  machine_type    = var.dev_machine_type
  service_account = google_service_account.dev["api"].email
  spot            = true
  tags            = ["arete-http"]
  port            = 8000
  health_path     = "/api/health"

  env = merge(local.common_env, {
    PUBLIC_URL         = "https://${local.dev_domain}"
    COOKIE_SECURE      = "true"
    TRUSTED_PROXY_HOPS = "2"
    APP_DB_ROLE        = "arete_dev_app"
    SERVICE_AUDIENCE   = var.iap_oauth_client_id
    SERVICE_ACCOUNTS   = var.dev_worker ? google_service_account.dev["worker"].email : ""
    SMTP_HOST          = var.smtp.host
    SMTP_PORT          = tostring(var.smtp.port)
    SMTP_USER          = var.smtp.user
    SMTP_TLS           = var.smtp.tls
    MAIL_FROM          = var.smtp.from
  })
  secrets = {
    DATABASE_URL    = google_secret_manager_secret.dev["dev-database-url"].secret_id
    APP_DB_PASSWORD = google_secret_manager_secret.dev["dev-app-db-password"].secret_id
    DATA_KEY        = google_secret_manager_secret.dev["dev-data-key"].secret_id
    SMTP_PASSWORD   = google_secret_manager_secret.s["smtp-password"].secret_id
  }

  depends_on = [google_secret_manager_secret_iam_member.dev, google_secret_manager_secret_iam_member.dev_smtp,
  google_sql_database.dev, google_sql_user.dev]
}

module "dev_web" {
  source = "./modules/service"
  count  = local.dev ? 1 : 0

  name            = "web"
  stage           = "dev"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = "${local.dev_image}web"
  machine_type    = var.dev_machine_type
  service_account = google_service_account.dev["web"].email
  spot            = true
  tags            = ["arete-http"]
  port            = 3000
  health_path     = "/"

  env = local.common_env
}

module "dev_worker" {
  source = "./modules/service"
  count  = local.dev && var.dev_worker ? 1 : 0

  name            = "worker"
  stage           = "dev"
  zone            = var.zone
  subnetwork      = google_compute_subnetwork.main.id
  image           = "${local.dev_image}worker"
  machine_type    = var.dev_machine_type
  service_account = google_service_account.dev["worker"].email
  spot            = true
  data_disk_gb    = 10

  env = merge(local.common_env, {
    ARETE_API_URL          = "https://${local.dev_domain}"
    ARETE_SERVICE_AUDIENCE = var.iap_oauth_client_id
    ARETE_BEHIND_IAP       = "1" # DEV jest zawsze za IAP
    ARETE_LOG_DIR          = "/code/logs"
  })
}
