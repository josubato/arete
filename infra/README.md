# Arete na GCP

Projekt `kuba-2026`, region `europe-central2` (Warszawa). Kredyty: 1100 zł do **23.01.2027**.
Budżet ustawiony na 300 zł/mies. z mailami przy 50 / 80 / 100% i prognozie przekroczenia.

## Architektura

```
              internet
                 │  https://<ip>.sslip.io
        ┌────────▼─────────┐
        │ HTTPS LB + IAP   │  logowanie kontem Google (tylko iap_members)
        └──┬──────┬─────┬──┘
     /     │ /api/*      │ /grafana/*
   ┌───────▼┐ ┌──▼────┐ ┌▼───────────┐
   │ MIG web│ │MIG api│ │MIG monitor.│ Prometheus + Grafana + postgres-exporter
   │ 1-2 vm │ │1-2 vm │ │ 1 vm + dysk│
   └────────┘ └──┬────┘ └─────┬──────┘
                 │  prywatny IP, TLS
         ┌───────▼────────────▼┐
         │ Cloud SQL Postgres 16│   kopie co noc, 7 dni
         └───────▲─────────────┘
                 │ (przez API)
   ┌─────────────┴┐
   │ MIG worker   │ ── Cloud NAT ──► Garmin Connect
   │ 1 vm + dysk  │   (tokeny sesji na dysku danych)
   └──────────────┘
```

- Żadna maszyna nie ma publicznego IP. Ruch wchodzi przez load balancer, a wychodzi przez Cloud NAT.
- Każda usługa działa na własnym koncie serwisowym i czyta tylko swoje sekrety.
- Worker woła API przez load balancer tokenem OIDC swojego konta, bo IAP wpuszcza go tylko do `/api`.
- SSH jest dostępny wyłącznie tunelem IAP.

### Odpowiedniki z AWS

| AWS | GCP | Gdzie |
|---|---|---|
| AMI z Packera | custom image, rodzina `arete-<usługa>` | `infra/packer` |
| Launch Template | instance template | `modules/service` |
| Auto Scaling Group + instance refresh | Managed Instance Group + rolling update | `modules/service` |
| ALB + Cognito | HTTPS Load Balancer + Identity-Aware Proxy | `lb.tf` |
| RDS | Cloud SQL | `database.tf` |
| Secrets Manager | Secret Manager | `secrets.tf` |
| ECR | Artifact Registry | `registry.tf` |
| OIDC role dla GitHuba | Workload Identity Federation | `cicd.tf` |

## Koszt (szacunek)

| Pozycja | zł / mies. |
|---|---|
| Load balancer (reguły przekierowania) | ~75 |
| Cloud SQL db-f1-micro + 10 GB SSD + kopie | ~50 |
| 3× e2-small Spot + 1× e2-micro Spot | ~70 |
| Dyski, obrazy maszyn, NAT, logi, rejestr | ~35 |
| **Razem** | **~230** |

Za trzy miesiące wychodzi około 700 zł, więc z 1100 zł zostaje zapas.

**Spot.** Maszyny Spot są o ~60–70% tańsze. Google może je wyłączyć w dowolnej chwili, ale MIG odtwarza je sam. Jeśli przeszkadza, ustaw `spot = false` (koszt maszyn rośnie mniej więcej trzykrotnie).

**Gdy budżet się kończy.** Największą pozycją jest load balancer. Można go wyłączyć (`deploy = false`) i wejść tunelem IAP.

## Pierwsze wdrożenie

### 1. Bootstrap (zrobione 24.10)

```bash
PROJECT=kuba-2026 BILLING=<id konta> BUDGET_PLN=300 ./infra/scripts/bootstrap.sh
```

### 2. Klient OAuth dla IAP (ręcznie w konsoli, raz)

Projekt nie ma organizacji, więc IAP potrzebuje własnego klienta OAuth:

1. Konsola → **Google Auth Platform → Branding**: nazwa „Arete”, Twój mail, typ odbiorców **External**. Na ekranie **Audience** dodaj siebie jako *test user*.
2. **Clients → Create client → Web application**, nazwa `arete-iap`.
3. Po utworzeniu wróć do klienta i dodaj *Authorized redirect URI*:
   `https://iap.googleapis.com/v1/oauth/clientIds/<CLIENT_ID>:handleRedirect`
4. Wpisz client ID i secret do `infra/terraform/terraform.tfvars` (jest w `.gitignore`), według `terraform.tfvars.example`.

### 3. Fundament

Sieć, Cloud SQL, sekrety, rejestr i CI:

```bash
cd infra/terraform
terraform init
terraform apply -var deploy=false
```

### 4. Sekrety i dane

```bash
./infra/scripts/push-secrets.sh         # Garmin z .env -> Secret Manager
./infra/scripts/seed-garmin-tokens.sh   # tokeny sesji (bez ponownego MFA)
./infra/scripts/migrate-db.sh import    # lokalna baza -> Cloud SQL
./infra/scripts/push-tfvars.sh          # tfvars dla CI
```

Import bazy rób przed pierwszym startem API. API przy starcie samo zakłada tabele, a import do istniejących tabel się wyłoży.

### 5. Obrazy maszyn i reszta

```bash
packer init infra/packer
packer build -var project_id=kuba-2026 -var service=api -var image_tag=<tag> infra/packer
# ... web, worker, monitoring (na Windowsie dodaj: -var iap_ext=.cmd -var iap_hashbang=)
terraform apply        # deploy = true: MIG-i, load balancer, IAP
```

Certyfikat HTTPS wystawia się 15–60 minut po pierwszym `apply`.

### 6. CI

Ustaw zmienne repozytorium z `terraform output github_variables`. Od tej chwili każdy push na `main` przechodzi taki pipeline:

```
testy ─► obrazy kontenerów (tylko zmienione usługi) ─► Packer ─► terraform apply ─► rolling update ─► smoke test ─► sprzątanie starych obrazów
```

## Na co dzień

| Co | Komenda |
|---|---|
| Hasło admina Grafany | `gcloud secrets versions access latest --secret=arete-grafana-admin-password` |
| SSH na maszynę | `gcloud compute ssh arete-api-xxxx --zone europe-central2-a --tunnel-through-iap` |
| Logi kontenerów | Konsola → Logging, filtr `resource.type="gce_instance"`, albo na maszynie `docker compose -f /opt/arete/compose.yml logs -f` |
| UI Prometheusa | `gcloud compute ssh arete-monitoring-xxxx --tunnel-through-iap -- -L 9090:localhost:9090`, potem http://localhost:9090 |
| Rollback | `gcloud compute images deprecate <najnowszy> --state=DEPRECATED`, potem `terraform apply` (rodzina wskaże poprzedni obraz) |
| Ponowne logowanie do Garmina | SSH na workera: `sudo docker compose -f /opt/arete/compose.yml run --rm worker python garmin_sync.py` |

## Przeprowadzka na nowe konto (styczeń 2027)

1. `./infra/scripts/migrate-db.sh export`, a potem pobierz plik z bucketu na dysk.
2. Na nowym koncie: nowy projekt → `bootstrap.sh` → zmień `project_id` i nazwę bucketu stanu w `versions.tf`.
3. Kroki 2–6 z „Pierwszego wdrożenia”. Import bazy z pobranego pliku.
4. Stary projekt: `gcloud projects delete kuba-2026`.
