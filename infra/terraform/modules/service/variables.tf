variable "name" {
  description = "Nazwa uslugi: api, web, worker, monitoring."
  type        = string
}

variable "zone" {
  type = string
}

variable "subnetwork" {
  type = string
}

variable "image" {
  description = "Obraz maszyny z Packera: self_link (PROD) albo rodzina, np. projects/P/global/images/family/arete-dev-api (DEV - nowa maszyna bierze najnowszy)."
  type        = string
}

variable "machine_type" {
  type = string
}

variable "service_account" {
  type = string
}

variable "spot" {
  type = bool
}

variable "tags" {
  type    = list(string)
  default = []
}

variable "env" {
  description = "Zwykla konfiguracja (KLUCZ => wartosc) - trafia do metadanych maszyny."
  type        = map(string)
  default     = {}
}

variable "secrets" {
  description = "ZMIENNA => id sekretu w Secret Managerze; czytane przy starcie maszyny."
  type        = map(string)
  default     = {}
}

variable "port" {
  description = "Port HTTP uslugi (null = brak, np. worker). Wlacza health check i autohealing."
  type        = number
  default     = null
}

variable "port_name" {
  type    = string
  default = "http"
}

variable "health_path" {
  type    = string
  default = "/"
}

variable "min_size" {
  type    = number
  default = 1
}

variable "max_size" {
  description = "Wiecej niz min_size = autoskaler po CPU (jak ASG z target tracking)."
  type        = number
  default     = 1
}

variable "data_disk_gb" {
  description = "Dysk danych zachowywany miedzy wersjami obrazu (stateful MIG). 0 = brak."
  type        = number
  default     = 0
}

variable "stage" {
  description = "Srodowisko w nazwach maszyn: arete-<stage>-<usluga>-xxxx (prod, dev)."
  type        = string
  default     = "prod"
}
