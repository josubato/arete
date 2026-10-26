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

variable "public_app" {
  description = <<-EOT
    true = strona i API bez Identity-Aware Proxy, dla kazdego z internetu
    (logowanie kontami Arete). Grafana zostaje za IAP zawsze. Wlaczamy, gdy
    dziala domena i poczta (linki potwierdzajace), czyli na koncu.
  EOT
  type        = bool
  default     = false
}

# poczta wychodzaca (potwierdzenie maila, reset hasla); haslo SMTP w sekrecie
# arete-smtp-password (infra/scripts/push-secrets.sh). Domyslnie Resend.
variable "smtp" {
  type = object({
    host = string
    port = number
    user = string
    tls  = string # none | starttls | ssl
    from = string
  })
  default = {
    host = "smtp.resend.com"
    port = 465
    user = "resend"
    tls  = "ssl"
    from = "Arete <no-reply@aarete.pl>"
  }
}

variable "stage" {
  description = "Nazwa srodowiska w nazwach maszyn (prod; dev - gdy powstanie osobne srodowisko)."
  type        = string
  default     = "prod"
}

# ---------- DEV ----------

variable "dev_enabled" {
  description = <<-EOT
    Srodowisko DEV pod dev.<domain>: osobne maszyny api + web (obrazy z galezi
    dev), osobna baza arete_dev na tej samej instancji Cloud SQL, osobne konta
    serwisowe i sekrety, caly ruch przez IAP (tylko iap_members). Wymaga domeny,
    rekordu DNS dev.<domain> i obrazow arete-dev-* (pierwszy push na galaz dev).
  EOT
  type        = bool
  default     = false
}

variable "dev_worker" {
  description = "Worker w DEV. Domyslnie wylaczony: ten sam Garmin podpiety w DEV i PROD synchronizowalby sie dwa razy i dublowal treningi na zegarku."
  type        = bool
  default     = false
}

variable "dev_machine_type" {
  type    = string
  default = "e2-micro"
}

variable "grafana_host" {
  description = "Grafana pod grafana.<domain> (za IAP) zamiast <domain>/grafana. Wymaga rekordu DNS grafana.<domain>."
  type        = bool
  default     = false
}
