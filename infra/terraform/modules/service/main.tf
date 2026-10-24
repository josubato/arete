# Jedna usluga = obraz maszyny + instance template + Managed Instance Group.
# Odpowiedniki z AWS: AMI -> image, Launch Template -> instance template,
# Auto Scaling Group -> MIG. Nowy obraz = nowy template = rolling update.

locals {
  stateful = var.data_disk_gb > 0
  metadata = {
    enable-oslogin         = "TRUE"
    block-project-ssh-keys = "TRUE"
    arete-service          = var.name
    arete-env              = join("\n", [for k, v in var.env : "${k}=${v}"])
    arete-secrets          = join(",", [for k, v in var.secrets : "${k}=${v}"])
  }
}

resource "google_compute_instance_template" "this" {
  name_prefix  = "arete-${var.name}-"
  machine_type = var.machine_type
  tags         = concat(["arete"], var.tags)
  metadata     = local.metadata

  labels = {
    arete         = "true"
    arete_service = var.name # po tej etykiecie Prometheus znajduje maszyny
  }

  disk {
    boot         = true
    source_image = var.image
    disk_type    = "pd-standard" # najtanszy; przy tej skali roznicy nie widac
    disk_size_gb = 10
    auto_delete  = true
  }

  dynamic "disk" {
    for_each = local.stateful ? [1] : []
    content {
      device_name  = "data"
      disk_type    = "pd-standard"
      disk_size_gb = var.data_disk_gb
      auto_delete  = false
      boot         = false
    }
  }

  network_interface {
    subnetwork = var.subnetwork # bez access_config = bez publicznego IP
  }

  service_account {
    email  = var.service_account
    scopes = ["cloud-platform"] # o dostepie decyduja role konta, nie scopes
  }

  scheduling {
    provisioning_model          = var.spot ? "SPOT" : "STANDARD"
    preemptible                 = var.spot
    automatic_restart           = !var.spot
    on_host_maintenance         = var.spot ? "TERMINATE" : "MIGRATE"
    instance_termination_action = var.spot ? "STOP" : null
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  lifecycle {
    create_before_destroy = true # MIG przechodzi na nowy template, stary znika potem
  }
}

resource "google_compute_health_check" "this" {
  count               = var.port == null ? 0 : 1
  name                = "arete-${var.name}"
  check_interval_sec  = 10
  timeout_sec         = 5
  healthy_threshold   = 2
  unhealthy_threshold = 3

  http_health_check {
    port         = var.port
    request_path = var.health_path
  }
}

resource "google_compute_instance_group_manager" "this" {
  name               = "arete-${var.name}"
  zone               = var.zone
  base_instance_name = "arete-${var.name}"
  target_size        = var.max_size > var.min_size ? null : var.min_size

  version {
    instance_template = google_compute_instance_template.this.id
  }

  dynamic "named_port" {
    for_each = var.port == null ? [] : [1]
    content {
      name = var.port_name
      port = var.port
    }
  }

  dynamic "auto_healing_policies" {
    for_each = var.port == null ? [] : [1]
    content {
      health_check      = google_compute_health_check.this[0].id
      initial_delay_sec = 180
    }
  }

  dynamic "stateful_disk" {
    for_each = local.stateful ? [1] : []
    content {
      device_name = "data"
      delete_rule = "NEVER"
    }
  }

  # Odpowiednik instance refresh w ASG. Bezstanowe: najpierw nowa maszyna,
  # potem usuniecie starej (zero przestoju). Stanowe: ta sama nazwa i dysk,
  # wiec maszyna jest odtwarzana w miejscu (chwila przerwy).
  update_policy {
    type                           = "PROACTIVE"
    minimal_action                 = "REPLACE"
    most_disruptive_allowed_action = "REPLACE"
    replacement_method             = local.stateful ? "RECREATE" : "SUBSTITUTE"
    max_surge_fixed                = local.stateful ? 0 : 1
    max_unavailable_fixed          = local.stateful ? 1 : 0
  }

  wait_for_instances = false
}

resource "google_compute_autoscaler" "this" {
  count  = var.max_size > var.min_size ? 1 : 0
  name   = "arete-${var.name}"
  zone   = var.zone
  target = google_compute_instance_group_manager.this.id

  autoscaling_policy {
    min_replicas    = var.min_size
    max_replicas    = var.max_size
    cooldown_period = 180

    cpu_utilization {
      target = 0.7
    }
  }
}
