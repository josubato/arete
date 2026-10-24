#!/usr/bin/env bash
# Przenosi dane logowania z lokalnego .env do Secret Managera. Wartosci ida
# prosto z pliku do gcloud przez stdin - nie pojawiaja sie w terminalu ani w historii.
#   PROJECT=kuba-2026 ./infra/scripts/push-secrets.sh
set -euo pipefail
PROJECT="${PROJECT:-kuba-2026}"
ENV_FILE="$(dirname "$0")/../../.env"

declare -A MAP=(
  [GARMIN_EMAIL]=arete-garmin-email
  [GARMIN_PASSWORD]=arete-garmin-password
  [GARMIN_PERSONAL_API_KEY]=arete-garmin-personal-api-key
  # klucz API Resend (SMTP) - dopisz SMTP_PASSWORD=... do .env po zalozeniu konta w resend.com
  [SMTP_PASSWORD]=arete-smtp-password
)

for key in "${!MAP[@]}"; do
  secret="${MAP[$key]}"
  value=$(grep -E "^${key}=" "$ENV_FILE" | head -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//" | tr -d '\r')
  if [ -z "$value" ]; then
    echo "pomijam $key - brak w .env"
    continue
  fi
  printf '%s' "$value" | gcloud secrets versions add "$secret" --project="$PROJECT" --data-file=- >/dev/null
  echo "ok: $key -> $secret"
done
