#!/usr/bin/env bash
# Jednorazowe przygotowanie projektu GCP pod Terraforma. Idempotentne - mozna
# puszczac wielokrotnie (np. w styczniu na nowym koncie z nowymi kredytami).
#
#   PROJECT=kuba-2026 BILLING=XXXXXX-XXXXXX-XXXXXX ./infra/scripts/bootstrap.sh
#
# Robi to, czego Terraform nie powinien robic sam sobie:
#   1. podpina konto rozliczeniowe,
#   2. wlacza API,
#   3. zaklada bucket na stan Terraforma (wersjonowany, bez dostepu publicznego),
# Budzety z alertami i wylacznikiem: infra/scripts/budgets.sh (po terraform apply).
set -euo pipefail

PROJECT="${PROJECT:?ustaw PROJECT}"
BILLING="${BILLING:?ustaw BILLING (gcloud billing accounts list)}"
REGION="${REGION:-europe-central2}"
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
  logging.googleapis.com monitoring.googleapis.com storage.googleapis.com \
  pubsub.googleapis.com cloudfunctions.googleapis.com cloudbuild.googleapis.com \
  run.googleapis.com eventarc.googleapis.com

echo "==> bucket stanu gs://$STATE_BUCKET"
if ! gcloud storage buckets describe "gs://$STATE_BUCKET" --project="$PROJECT" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://$STATE_BUCKET" --project="$PROJECT" \
    --location="$REGION" --uniform-bucket-level-access --public-access-prevention
fi
gcloud storage buckets update "gs://$STATE_BUCKET" --versioning >/dev/null

echo "gotowe. Dalej: cd infra/terraform && terraform init, potem infra/scripts/budgets.sh"
