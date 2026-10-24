# Kazda usluga ma wlasne konto serwisowe - wyciek z jednej maszyny nie daje
# dostepu do sekretow pozostalych.

locals {
  services = ["api", "web", "worker", "monitoring"]

  common_roles = ["roles/logging.logWriter", "roles/monitoring.metricWriter"]
  extra_roles = {
    monitoring = ["roles/compute.viewer"] # Prometheus odkrywa maszyny (gce_sd_configs)
  }
  svc_roles = merge([
    for svc in local.services : {
      for role in concat(local.common_roles, lookup(local.extra_roles, svc, [])) :
      "${svc}/${role}" => { svc = svc, role = role }
    }
  ]...)
}

resource "google_service_account" "svc" {
  for_each     = toset(local.services)
  account_id   = "arete-${each.key}"
  display_name = "Arete ${each.key}"
}

resource "google_project_iam_member" "svc" {
  for_each = local.svc_roles
  project  = var.project_id
  role     = each.value.role
  member   = "serviceAccount:${google_service_account.svc[each.value.svc].email}"
}

# maszyna, na ktorej Packer piecze obrazy - musi sciagnac kontenery z rejestru
resource "google_service_account" "packer" {
  account_id   = "arete-packer"
  display_name = "Arete Packer (budowanie obrazow)"
}

resource "google_project_iam_member" "packer" {
  for_each = toset(["roles/artifactregistry.reader", "roles/logging.logWriter"])
  project  = var.project_id
  role     = each.key
  member   = "serviceAccount:${google_service_account.packer.email}"
}
