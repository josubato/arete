# Jedna siec, jedna podsiec, zadna maszyna nie ma publicznego IP.
# Ruch z internetu wchodzi tylko przez load balancer (IAP), wychodzi przez Cloud NAT.

resource "google_compute_network" "vpc" {
  name                    = "arete"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "main" {
  name                     = "arete-${var.region}"
  region                   = var.region
  network                  = google_compute_network.vpc.id
  ip_cidr_range            = "10.10.0.0/24"
  private_ip_google_access = true # Secret Manager, Logging itd. bez NAT
}

resource "google_compute_router" "main" {
  name    = "arete"
  region  = var.region
  network = google_compute_network.vpc.id
}

# wyjscie do Garmina, apt, docker hub (budowanie obrazow)
resource "google_compute_router_nat" "main" {
  name                               = "arete"
  router                             = google_compute_router.main.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

# Private Service Access - Cloud SQL dostaje adres w naszej sieci
resource "google_compute_global_address" "psa" {
  name          = "arete-psa"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 20
  network       = google_compute_network.vpc.id
}

resource "google_service_networking_connection" "psa" {
  network                 = google_compute_network.vpc.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.psa.name]
}

# ---------- firewall ----------

# health checki i proxy load balancera
resource "google_compute_firewall" "lb" {
  name          = "arete-allow-lb"
  network       = google_compute_network.vpc.id
  source_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  target_tags   = ["arete-http"]

  allow {
    protocol = "tcp"
    ports    = ["3000", "8000"]
  }
}

# SSH tylko tunelem IAP: gcloud compute ssh NAZWA --tunnel-through-iap
# (z tego korzysta tez Packer przy budowaniu obrazow)
resource "google_compute_firewall" "iap_ssh" {
  name          = "arete-allow-iap-ssh"
  network       = google_compute_network.vpc.id
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["arete", "packer"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# Prometheus zbiera metryki z maszyn (node_exporter) i z API
resource "google_compute_firewall" "scrape" {
  name        = "arete-allow-scrape"
  network     = google_compute_network.vpc.id
  source_tags = ["arete-monitoring"]
  target_tags = ["arete"]

  allow {
    protocol = "tcp"
    ports    = ["9100", "8000"]
  }
}
