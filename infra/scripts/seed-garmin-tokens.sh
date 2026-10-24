#!/usr/bin/env bash
# Kopiuje tokeny sesji Garmina z lokalnego wolumenu dockera do Secret Managera.
# Worker w chmurze odtwarza je przy pierwszym starcie i nie musi logowac sie
# od nowa (logowanie haslem moze wymagac kodu MFA z maila, a tam nie ma terminala).
#   PROJECT=kuba-2026 ./infra/scripts/seed-garmin-tokens.sh
set -euo pipefail
PROJECT="${PROJECT:-kuba-2026}"
VOLUME="${VOLUME:-arete_garmin_tokens}"

MSYS_NO_PATHCONV=1 docker run --rm -v "$VOLUME:/t:ro" alpine sh -c 'tar cz -C /t . | base64 -w0' \
  | gcloud secrets versions add arete-garmin-tokens --project="$PROJECT" --data-file=- >/dev/null
echo "ok: tokeny z wolumenu $VOLUME -> arete-garmin-tokens"
