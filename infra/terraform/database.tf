# Cloud SQL Postgres 16, tylko prywatny adres, polaczenia wylacznie szyfrowane.

resource "random_id" "sql" {
  byte_length = 2 # nazwy instancji nie mozna uzyc ponownie przez tydzien po usunieciu
}

resource "google_sql_database_instance" "main" {
  name                = "arete-pg-${random_id.sql.hex}"
  database_version    = "POSTGRES_16"
  region              = var.region
  deletion_protection = true

  settings {
    tier              = var.sql_tier
    edition           = "ENTERPRISE" # wspoldzielone rdzenie sa tylko w Enterprise
    availability_type = "ZONAL"
    disk_type         = "PD_SSD"
    disk_size         = 10
    disk_autoresize   = true

    disk_autoresize_limit       = 30
    deletion_protection_enabled = true

    location_preference {
      zone = var.zone
    }

    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.vpc.id
      ssl_mode        = "ENCRYPTED_ONLY"
    }

    backup_configuration {
      enabled    = true
      start_time = "02:00" # UTC
      # kopie w tym samym regionie (domyslnie multiregion UE) - dane zdrowotne nie opuszczaja PL
      location = var.region
      backup_retention_settings {
        retained_backups = 7
      }
    }

    maintenance_window {
      day  = 7 # niedziela
      hour = 3
    }

    user_labels = {
      app = "arete"
    }
  }

  depends_on = [google_service_networking_connection.psa]
}

resource "google_sql_database" "arete" {
  name     = "arete"
  instance = google_sql_database_instance.main.name
}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "google_sql_user" "arete" {
  name     = "arete"
  instance = google_sql_database_instance.main.name
  password = random_password.db.result
}

locals {
  db_host = google_sql_database_instance.main.private_ip_address
}
