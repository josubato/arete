# Wypiekanie obrazu maszyny dla jednej uslugi (odpowiednik AMI z Packera w AWS).
#
#   packer init infra/packer
#   packer build -var project_id=kuba-2026 -var service=api -var image_tag=<sha> infra/packer
#
# Obraz zawiera wszystko, czego maszyna potrzebuje do pracy: Dockera, node_exporter,
# sciagniety juz kontener uslugi w konkretnej wersji i jednostki systemd. Przy
# starcie maszyna tylko czyta sekrety i odpala kontener - nie ma "pull latest",
# wiec kazda instancja z danego obrazu dziala identycznie.

packer {
  required_plugins {
    googlecompute = {
      source  = "github.com/hashicorp/googlecompute"
      version = "~> 1.1"
    }
  }
}

variable "project_id" {
  type = string
}

variable "zone" {
  type    = string
  default = "europe-central2-a"
}

variable "service" {
  type = string
  validation {
    condition     = contains(["api", "web", "worker", "monitoring"], var.service)
    error_message = "Usluga musi byc jedna z: api, web, worker, monitoring."
  }
}

variable "stage" {
  description = "prod -> rodzina arete-<usluga>, dev -> arete-dev-<usluga> (galaz dev, infra/terraform/dev.tf)."
  type        = string
  default     = "prod"
  validation {
    condition     = contains(["prod", "dev"], var.stage)
    error_message = "Dozwolone stage: prod albo dev."
  }
}

variable "image_tag" {
  description = "Wersja kontenera z Artifact Registry (sha commita). Dla monitoringu tylko etykieta."
  type        = string
}

variable "registry" {
  type    = string
  default = ""
}

variable "service_account" {
  description = "Konto maszyny budujacej (arete-packer) - czyta rejestr kontenerow."
  type        = string
  default     = ""
}

variable "access_token" {
  description = "Opcjonalnie: token OAuth zamiast ADC (np. lokalnie: gcloud auth print-access-token)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "use_iap" {
  description = "SSH do maszyny budujacej tunelem IAP (wymaga gcloud). false = publiczne IP."
  type        = bool
  default     = true
}

# Packer odpala tunel IAP skryptem; na Windowsie musi to byc .cmd bez hashbanga:
#   -var iap_ext=.cmd -var iap_hashbang=
variable "iap_ext" {
  type    = string
  default = ".sh"
}

variable "iap_hashbang" {
  type    = string
  default = "/bin/sh"
}

locals {
  ts         = formatdate("YYYYMMDDhhmmss", timestamp())
  registry   = var.registry != "" ? var.registry : "${regex("^[a-z]+-[a-z]+[0-9]", var.zone)}-docker.pkg.dev/${var.project_id}/arete"
  container  = var.service == "monitoring" ? "" : "${local.registry}/${var.service}:${var.image_tag}"
  short_tag  = substr(var.image_tag, 0, 12)
  family     = var.stage == "prod" ? "arete-${var.service}" : "arete-${var.stage}-${var.service}"
  account_sa = var.service_account != "" ? var.service_account : "arete-packer@${var.project_id}.iam.gserviceaccount.com"
}

source "googlecompute" "arete" {
  project_id   = var.project_id
  zone         = var.zone
  access_token = var.access_token

  source_image_family     = "debian-12"
  source_image_project_id = ["debian-cloud"]

  image_name        = "${local.family}-${local.short_tag}-${local.ts}"
  image_family      = local.family
  image_description = "Arete ${var.service} @ ${var.image_tag}"
  image_labels = {
    app     = "arete"
    service = var.service
    stage   = var.stage
    git_sha = local.short_tag
  }
  image_storage_locations = [regex("^[a-z]+-[a-z]+[0-9]", var.zone)]

  machine_type = "e2-standard-2"
  disk_size    = 10
  disk_type    = "pd-balanced"
  subnetwork   = "arete-${regex("^[a-z]+-[a-z]+[0-9]", var.zone)}"
  tags         = ["packer"]

  omit_external_ip = var.use_iap
  use_internal_ip  = var.use_iap
  use_iap          = var.use_iap
  iap_ext          = var.iap_ext
  iap_hashbang     = var.iap_hashbang

  service_account_email = local.account_sa
  scopes                = ["https://www.googleapis.com/auth/cloud-platform"]

  ssh_username       = "packer"
  enable_secure_boot = true
}

build {
  sources = ["source.googlecompute.arete"]

  provisioner "shell" {
    inline = ["mkdir -p /tmp/arete"]
  }

  provisioner "file" {
    source      = "${path.root}/files/"
    destination = "/tmp/arete"
  }

  # konfiguracja Prometheusa i Grafany z repo (te same pliki co lokalnie)
  provisioner "file" {
    source      = "${path.root}/../../monitoring"
    destination = "/tmp/arete"
  }

  provisioner "shell" {
    script          = "${path.root}/scripts/provision.sh"
    execute_command = "sudo {{ .Vars }} bash '{{ .Path }}'"
    environment_vars = [
      "SERVICE=${var.service}",
      "IMAGE=${local.container}",
      "REGISTRY_HOST=${split("/", local.registry)[0]}",
    ]
  }
}
