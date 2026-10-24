# Globalny HTTPS load balancer (odpowiednik ALB) z Identity-Aware Proxy:
# kazde zapytanie musi przyjsc od zalogowanego konta Google z listy iap_members.
# Z public_app = true IAP zostaje tylko przed Grafana.
#   /            -> web
#   /api/*       -> api
#   /grafana/*   -> monitoring
# Adres IP jest staly i rezerwowany zawsze (domena i certyfikat od niego zaleza).

resource "google_compute_global_address" "lb" {
  name = "arete-lb"
}

locals {
  # <ip>.sslip.io dziala zawsze (zapas, test w CI); wlasna domena - glowny adres
  sslip_domain = "${replace(google_compute_global_address.lb.address, ".", "-")}.sslip.io"
  domain       = var.domain != "" ? var.domain : local.sslip_domain

  backends = var.deploy ? {
    web     = module.web[0]
    api     = module.api[0]
    grafana = module.monitoring[0]
  } : {}
}

resource "google_compute_backend_service" "svc" {
  for_each              = local.backends
  name                  = "arete-${each.key}"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  protocol              = "HTTP"
  port_name             = each.value.port_name
  timeout_sec           = 60
  health_checks         = [each.value.health_check]

  backend {
    group           = each.value.instance_group
    balancing_mode  = "UTILIZATION"
    capacity_scaler = 1.0
  }

  # public_app: strona i API otwarte (konta Arete), Grafana zawsze za IAP
  iap {
    enabled              = !(var.public_app && contains(["web", "api"], each.key))
    oauth2_client_id     = var.iap_oauth_client_id != "" ? var.iap_oauth_client_id : null
    oauth2_client_secret = var.iap_oauth_client_id != "" ? var.iap_oauth_client_secret : null
  }

  log_config {
    enable      = true
    sample_rate = 1.0
  }
}

# dostep przez IAP: Kuba do wszystkiego, worker tylko do API
locals {
  iap_grants = merge(
    { for pair in setproduct(keys(local.backends), var.iap_members) :
      "${pair[0]}/${pair[1]}" => { backend = pair[0], member = pair[1] }
    },
    var.deploy ? {
      "api/worker" = {
        backend = "api"
        member  = "serviceAccount:${google_service_account.svc["worker"].email}"
      }
    } : {}
  )
}

resource "google_iap_web_backend_service_iam_member" "access" {
  for_each            = local.iap_grants
  web_backend_service = google_compute_backend_service.svc[each.value.backend].name
  role                = "roles/iap.httpsResourceAccessor"
  member              = each.value.member
}

resource "google_compute_url_map" "https" {
  count           = var.deploy ? 1 : 0
  name            = "arete"
  default_service = google_compute_backend_service.svc["web"].id

  host_rule {
    hosts        = ["*"]
    path_matcher = "arete"
  }

  # www.aarete.pl -> aarete.pl (jeden adres = jedno ciasteczko sesji i jeden Origin)
  dynamic "host_rule" {
    for_each = var.domain != "" ? [1] : []
    content {
      hosts        = ["www.${var.domain}"]
      path_matcher = "www"
    }
  }
  dynamic "path_matcher" {
    for_each = var.domain != "" ? [1] : []
    content {
      name = "www"
      default_url_redirect {
        host_redirect          = var.domain
        https_redirect         = true
        strip_query            = false
        redirect_response_code = "MOVED_PERMANENTLY_DEFAULT"
      }
    }
  }

  path_matcher {
    name            = "arete"
    default_service = google_compute_backend_service.svc["web"].id

    path_rule {
      paths   = ["/api/*"]
      service = google_compute_backend_service.svc["api"].id
    }
    path_rule {
      paths   = ["/grafana", "/grafana/*"]
      service = google_compute_backend_service.svc["grafana"].id
    }
  }
}

# Certyfikaty Google (darmowe, odnawiane same). Dwa osobne: sslip.io zostaje
# aktywny, gdy certyfikat wlasnej domeny dopiero sie wystawia (do ~60 min po
# ustawieniu DNS). Wystawienie wymaga, by DNS domeny wskazywal wprost na IP
# load balancera - w Cloudflare rekordy "DNS only" (szara chmurka).
resource "google_compute_managed_ssl_certificate" "main" {
  count = var.deploy ? 1 : 0
  name  = "arete-${substr(md5(local.sslip_domain), 0, 8)}"

  managed {
    domains = [local.sslip_domain]
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "google_compute_managed_ssl_certificate" "custom" {
  count = var.deploy && var.domain != "" ? 1 : 0
  name  = "arete-${substr(md5(var.domain), 0, 8)}"

  managed {
    domains = [var.domain, "www.${var.domain}"]
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "google_compute_target_https_proxy" "main" {
  count   = var.deploy ? 1 : 0
  name    = "arete"
  url_map = google_compute_url_map.https[0].id
  ssl_certificates = concat(
    google_compute_managed_ssl_certificate.custom[*].id,
    [google_compute_managed_ssl_certificate.main[0].id],
  )
}

resource "google_compute_global_forwarding_rule" "https" {
  count                 = var.deploy ? 1 : 0
  name                  = "arete-https"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.lb.id
  port_range            = "443"
  target                = google_compute_target_https_proxy.main[0].id
}

# http:// -> https:// (do 5 regul przekierowania placimy jak za jedna)
resource "google_compute_url_map" "redirect" {
  count = var.deploy ? 1 : 0
  name  = "arete-redirect"

  default_url_redirect {
    https_redirect         = true
    strip_query            = false
    redirect_response_code = "MOVED_PERMANENTLY_DEFAULT"
  }
}

resource "google_compute_target_http_proxy" "redirect" {
  count   = var.deploy ? 1 : 0
  name    = "arete-redirect"
  url_map = google_compute_url_map.redirect[0].id
}

resource "google_compute_global_forwarding_rule" "http" {
  count                 = var.deploy ? 1 : 0
  name                  = "arete-http"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.lb.id
  port_range            = "80"
  target                = google_compute_target_http_proxy.redirect[0].id
}
