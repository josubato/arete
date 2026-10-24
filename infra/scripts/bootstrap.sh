#!/usr/bin/env bash
# Jednorazowe przygotowanie projektu GCP pod Terraforma. Idempotentne - mozna
# puszczac wielokrotnie (np. w styczniu na nowym koncie z nowymi kredytami).
#
#   PROJECT=kuba-2026 BILLING=XXXXXX-XXXXXX-XXXXXX BUDGET_PLN=300 ./infra/scripts/bootstrap.sh
#
# Robi to, czego Terraform nie powinien robic sam sobie:
#   1. podpina konto rozliczeniowe,
#   2. wlacza API,
#   3. zaklada bucket na stan Terraforma (wersjonowany, bez dostepu publicznego),
#   4. zaklada budzet z alertami mailowymi (CI nie ma uprawnien do billingu).
set -euo pipefail

PROJECT="${PROJECT:?ustaw PROJECT}"
BILLING="${BILLING:?ustaw BILLING (gcloud billing accounts list)}"
REGION="${REGION:-europe-central2}"
BUDGET_PLN="${BUDGET_PLN:-300}"
STATE_BUCKET="${PROJECT}-tfstate"

echo "==> billing"
gcloud billing projects link "$PROJECT" --billing-account="$BILLING" >/dev/null

echo "==> API"
gcloud services enable --project="$PROJECT" \
  serviceusage.googleapis.com cloudresourcemanager.googleapis.com \
  compute.googleapis.com sqladmin.googleapis.com servicenetworking.googleapis.com \
  secretmanager.googleapis.com artifactregistry.googleapis.com iap.googleapis.com \
  iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  billingbudgets.googleapis.com cloudbilling.googleapis.com \
  logging.googleapis.com monitoring.googleapis.com storage.googleapis.com

echo "==> bucket stanu gs://$STATE_BUCKET"
if ! gcloud storage buckets describe "gs://$STATE_BUCKET" --project="$PROJECT" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://$STATE_BUCKET" --project="$PROJECT" \
    --location="$REGION" --uniform-bucket-level-access --public-access-prevention
fi
gcloud storage buckets update "gs://$STATE_BUCKET" --versioning >/dev/null

echo "==> budzet ${BUDGET_PLN} PLN / miesiac"
if ! gcloud billing budgets list --billing-account="$BILLING" --format="value(displayName)" \
     | grep -qx "arete-${PROJECT}"; then
  # Kwota brutto, bez odejmowania kredytow - alert ma mowic, ile kredytow
  # zjadamy, a nie pokazywac 0 zl do konca triala.
  gcloud billing budgets create --billing-account="$BILLING" \
    --display-name="arete-${PROJECT}" \
    --budget-amount="${BUDGET_PLN}PLN" \
    --filter-projects="projects/${PROJECT}" \
    --credit-types-treatment=exclude-all-credits \
    --threshold-rule=percent=0.5 \
    --threshold-rule=percent=0.8 \
    --threshold-rule=percent=1.0 \
    --threshold-rule=percent=1.0,basis=forecasted-spend
fi

echo "gotowe. Dalej: cd infra/terraform && terraform init"
