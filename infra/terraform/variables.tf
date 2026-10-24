variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "europe-central2" # Warszawa
}

variable "zone" {
  type    = string
  default = "europe-central2-a"
}

variable "github_repo" {
  description = "Repozytorium, ktore moze wdrazac przez Workload Identity Federation."
  type        = string
  default     = "josubato/arete"
}

variable "deploy" {
  description = <<-EOT
    false = tylko fundament (siec, baza, sekrety, rejestr, CI). Pierwsze apply
    robimy z false, bo MIG-i potrzebuja obrazow, ktore buduje dopiero Packer.
  EOT
  type        = bool
  default     = true
}

variable "domain" {
  description = "Domena aplikacji. Pusta = <ip>.sslip.io (certyfikat Google i tak sie wystawi)."
  type        = string
  default     = ""
}

variable "iap_members" {
  description = "Kto moze wejsc przez IAP, np. [\"user:ktos@gmail.com\"]. Trzymane poza repo."
  type        = list(string)
  default     = []
}

variable "iap_oauth_client_id" {
  description = "Klient OAuth dla IAP (konsola: APIs & Services -> Credentials). Projekt bez organizacji go wymaga."
  type        = string
  default     = ""
}

variable "iap_oauth_client_secret" {
  type      = string
  default   = ""
  sensitive = true
}

variable "spot" {
  description = "Maszyny Spot (~60-70% taniej). MIG sam odtwarza wywlaszczone instancje."
  type        = bool
  default     = true
}

variable "machine_types" {
  type = map(string)
  default = {
    api        = "e2-small"
    web        = "e2-small"
    worker     = "e2-micro"
    monitoring = "e2-small"
  }
}

variable "sql_tier" {
  description = "db-f1-micro: wspoldzielony rdzen, 0.6 GB RAM - dla jednej osoby w zupelnosci."
  type        = string
  default     = "db-f1-micro"
}
