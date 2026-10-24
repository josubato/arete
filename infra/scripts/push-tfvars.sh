#!/usr/bin/env bash
# terraform.tfvars nie trafia do repo (maile, sekret klienta OAuth). CI bierze
# go z Secret Managera - ten skrypt wgrywa aktualna lokalna wersje.
#   PROJECT=kuba-2026 ./infra/scripts/push-tfvars.sh
set -euo pipefail
PROJECT="${PROJECT:-kuba-2026}"
FILE="$(dirname "$0")/../terraform/terraform.tfvars"

if ! gcloud secrets describe arete-tfvars --project="$PROJECT" >/dev/null 2>&1; then
  gcloud secrets create arete-tfvars --project="$PROJECT" \
    --replication-policy=user-managed --locations=europe-central2 >/dev/null
fi
gcloud secrets versions add arete-tfvars --project="$PROJECT" --data-file="$FILE" >/dev/null
echo "ok: terraform.tfvars -> arete-tfvars"
