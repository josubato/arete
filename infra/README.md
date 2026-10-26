# Arete na GCP

Projekt `kuba-2026`, region `europe-central2` (Warszawa). Kredyty: 1100 zł do **23.01.2027**.
Dwa budżety (`infra/scripts/budgets.sh`), liczone brutto, żeby było widać, ile kredytów schodzi:

- `arete-miesiac`: 300 zł/mies., maile przy 50 / 80 / 95% i przy prognozie przekroczenia.
- `arete-kredyty`: 1100 zł za okres 24.10.2026–23.01.2027, maile przy 50 / 80 / 95%.
  - **Wyłącznik awaryjny przy 98%.** Funkcja `arete-killswitch` odpina billing od projektu i wszystko, co kosztuje, natychmiast staje.
  - **Odwracalne:** `gcloud billing projects link` i `terraform apply` przywracają całość.
  - **Eksport tylko przed progiem.** Bez billingu nie da się wyeksportować bazy, więc przy mailu o 95% zrób `migrate-db.sh export`.
  - **Opóźnienie.** Dane o kosztach spływają z kilkugodzinnym opóźnieniem, stąd próg 98%, a nie 100%.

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
PROJECT=kuba-2026 BILLING=<id konta> ./infra/scripts/bootstrap.sh
```

Budżety i wyłącznik zakładasz po pierwszym `terraform apply`, bo wymagają tematu Pub/Sub:

```bash
PROJECT=kuba-2026 BILLING=<id konta> ./infra/scripts/budgets.sh
```

### 2. Klient OAuth dla IAP (ręcznie w konsoli, raz)

Projekt nie ma organizacji, więc IAP potrzebuje własnego klienta OAuth:

U góry konsoli wybierz projekt **Arete (kuba-2026)**, nie „My First Project”.

1. **Google Auth Platform → Pomoc w zakresie marki (Branding)**: nazwa „Arete”, Twój mail, odbiorcy **Zewnętrzni**.
2. **Odbiorcy**: dodaj swój mail jako *użytkownika testowego*. To ten sam mail, który wpisujesz w `iap_members`.
3. **Klienci → Utwórz klienta → Aplikacja internetowa**, nazwa `arete-iap`. Dostaniesz:
   - **identyfikator klienta** (`…apps.googleusercontent.com`);
   - **tajny klucz** (`GOCSPX-…`).
4. W tym kliencie dodaj *Autoryzowany identyfikator URI przekierowania*. W miejsce `<CLIENT_ID>` wstaw **identyfikator klienta** (nie tajny klucz, bez nawiasów `<>`):
   `https://iap.googleapis.com/v1/oauth/clientIds/<CLIENT_ID>:handleRedirect`
5. Wpisz wartości do `infra/terraform/terraform.tfvars` (jest w `.gitignore`). Plik ma zawierać tylko te 4 linie:
   ```hcl
   project_id              = "kuba-2026"
   iap_members             = ["user:twoj-mail@gmail.com"]
   iap_oauth_client_id     = "1234-abcd.apps.googleusercontent.com"
   iap_oauth_client_secret = "GOCSPX-..."
   ```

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
terraform apply        # deploy = true: MIG-i, load balancer, IAP, wyłącznik
./infra/scripts/budgets.sh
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
| SSH na maszynę | `gcloud compute ssh arete-prod-api-xxxx --zone europe-central2-a --tunnel-through-iap` |
| Logi kontenerów | Konsola → Logging, filtr `resource.type="gce_instance"`, albo na maszynie `docker compose -f /opt/arete/compose.yml logs -f` |
| UI Prometheusa | `gcloud compute ssh arete-prod-monitoring-xxxx --tunnel-through-iap -- -L 9090:localhost:9090`, potem http://localhost:9090 |
| Rollback | `gcloud compute images deprecate <najnowszy> --state=DEPRECATED`, potem `terraform apply` (rodzina wskaże poprzedni obraz) |
| Ponowne podpięcie Garmina | W aplikacji: Ustawienia → Garmin (login + ewentualny kod MFA) |
| Polecenia kont (create-owner itd.) | SSH na API: `sudo docker compose -f /opt/arete/compose.yml exec api python -m app.cli --help` |

## DEV (dev.aarete.pl) i Grafana (grafana.aarete.pl)

DEV to okrojona kopia aplikacji do sprawdzania zmian przed produkcją: maszyny
api + web (e2-micro spot), osobna baza `arete_dev` na tej samej instancji Cloud SQL,
osobne konta serwisowe i sekrety, wszystko za IAP (widzą tylko `iap_members`).
Ten sam load balancer i IP co PROD - bez drugiego LB. Szacunek: ~25-35 zł/mies.
Szczegóły w `terraform/dev.tf`.

Gałęzie: `main` -> PROD (terraform apply), `dev` -> DEV (CI piecze obrazy
`arete-dev-*` i wymienia maszyny DEV; zmian infrastruktury z `dev` nie wdraża).

Pierwsze włączenie:

1. Cloudflare -> DNS: rekordy A `dev` i `grafana` -> IP load balancera
   (`terraform output lb_ip`), **szara chmurka** (DNS only).
2. Gałąź `dev` w GitHubie i obrazy DEV:
   `git push origin main:dev`, potem Actions -> deploy -> Run workflow ->
   gałąź `dev`, zaznacz „Przebuduj wszystkie obrazy”.
3. `terraform.tfvars`: `dev_enabled = true`, `grafana_host = true`,
   `infra/scripts/push-tfvars.sh`, potem `terraform apply` (albo push na main).
4. Certyfikat `dev.` i `grafana.` wystawia się do ~60 min.

Na co dzień: zmiany na `dev` -> sprawdzasz na dev.aarete.pl -> merge `dev` do `main`.
Worker w DEV jest domyślnie wyłączony (`dev_worker`): ten sam Garmin w DEV i PROD
synchronizowałby się dwa razy i dublował treningi na zegarku.

## Konta użytkowników

API trzyma dane wielu osób. Izolację wymusza Postgres (row level security, migracja
`api/app/migrations/versions/0002_accounts.py`): API pracuje jako rola `arete_app`,
która widzi tylko wiersze zalogowanej osoby. Maile i tokeny Garmina są szyfrowane
kluczem `arete-data-key`, a z haseł zostaje skrót Argon2id.

Wdrożenie, krok po kroku:

1. **Push i deploy** (IAP zostaje, `public_app = false`). Przy starcie API migruje bazę.
   Dotychczasowe dane trafiają na tymczasowe konto `_legacy`.
2. **Twoje konto bez maila.** SSH na API, potem
   `sudo docker compose -f /opt/arete/compose.yml exec api python -m app.cli create-owner <nazwa> <mail>`.
   Hasło wpisujesz ukryte. Komenda przepina dane `_legacy` na Twoje konto, a worker sam
   przypisze Ci tokeny Garmina z dysku.
3. **Poczta.** Załóż konto w resend.com i dodaj domenę `aarete.pl`. Rekordy DNS
   (SPF, DKIM) wpisujesz u rejestratora albo w Cloudflare. Potem `SMTP_PASSWORD=<klucz API>`
   w `.env` i `./infra/scripts/push-secrets.sh`.
4. **Domena.** W tfvars ustaw `domain = "aarete.pl"`, a w DNS rekord A na IP load balancera.
   Certyfikat Google wystawi się sam.
5. **Otwarcie.** W tfvars ustaw `public_app = true`. Od tej chwili strona i API są publiczne
   (logowanie kontami Arete), a Grafana dalej stoi za IAP.
6. **Rejestracja jest otwarta**: mail z linkiem albo 6-cyfrowym kodem. Po pierwszym logowaniu pop-up z wyborem zegarka i podpięciem Garmina (oficjalny klucz Personal API albo pełny login).

**Klucz danych:** `arete-data-key` przy przeprowadzce przenieś razem z bazą. Nowy klucz
oznacza, że maile i tokeny Garmina będą nie do odczytu.

## Przeprowadzka na nowe konto (styczeń 2027)

1. `./infra/scripts/migrate-db.sh export`, a potem pobierz plik z bucketu na dysk.
2. Na nowym koncie: nowy projekt → `bootstrap.sh` → zmień `project_id` i nazwę bucketu stanu w `versions.tf`.
3. Kroki 2–6 z „Pierwszego wdrożenia”. Import bazy z pobranego pliku. **Przed** pierwszym
   startem API wgraj stary klucz danych:
   `gcloud secrets versions access latest --secret=arete-data-key --project=kuba-2026 | gcloud secrets versions add arete-data-key --data-file=- --project=<nowy>`
   (i `terraform import` / pomiń generowanie, żeby nie nadpisać go nowym).
4. Stary projekt: `gcloud projects delete kuba-2026`.
