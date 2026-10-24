#!/usr/bin/env bash
# Konfiguracja maszyny przy kazdym starcie (arete-config.service, przed arete.service).
#
# 1. montuje dysk danych, jesli maszyna go ma (stateful MIG: worker, monitoring),
# 2. sklada /run/arete/env (tmpfs - znika po wylaczeniu):
#      - PROJECT_ID, ZONE z serwera metadanych,
#      - atrybut metadanych `arete-env` (zwykla konfiguracja z Terraforma),
#      - sekrety z Secret Managera wg atrybutu `arete-secrets` (ZMIENNA=id,...),
# 3. renderuje szablony /opt/arete/templates/*.tmpl do /run/arete/,
# 4. uruchamia /opt/arete/pre-start.sh uslugi, jesli jest.
set -euo pipefail

MD=http://metadata.google.internal/computeMetadata/v1
md() { curl -sf -H 'Metadata-Flavor: Google' "$MD/$1"; }
attr() { md "instance/attributes/$1" || true; }

# ---------- dysk danych ----------
DATA_DEV=/dev/disk/by-id/google-data
if [ -e "$DATA_DEV" ]; then
  blkid "$DATA_DEV" >/dev/null || mkfs.ext4 -q -F -L arete-data "$DATA_DEV"
  mkdir -p /data
  mountpoint -q /data || mount -o discard,defaults "$DATA_DEV" /data
fi

# ---------- zmienne ----------
install -d -m 0700 /run/arete
ENV_FILE=/run/arete/env
umask 077
: > "$ENV_FILE"

PROJECT_ID=$(md project/project-id)
ZONE=$(md instance/zone | awk -F/ '{print $NF}')
export PROJECT_ID ZONE
printf 'PROJECT_ID=%s\nZONE=%s\n' "$PROJECT_ID" "$ZONE" >> "$ENV_FILE"
attr arete-env >> "$ENV_FILE"
echo >> "$ENV_FILE"

TOKEN=$(md instance/service-accounts/default/token | jq -r .access_token)

# wartosc sekretu na stdout; niezerowy kod, gdy sekretu (albo jego wersji) brak
secret() {
  curl -sf -H "Authorization: Bearer $TOKEN" \
    "https://secretmanager.googleapis.com/v1/projects/$PROJECT_ID/secrets/$1/versions/latest:access" \
    | jq -er .payload.data | base64 -d
}

IFS=',' read -ra PAIRS <<< "$(attr arete-secrets)"
for pair in "${PAIRS[@]}"; do
  [ -n "$pair" ] || continue
  name=${pair%%=*}
  id=${pair#*=}
  if value=$(secret "$id"); then
    printf '%s=%s\n' "$name" "$value" >> "$ENV_FILE"
  else
    echo "arete-config: brak wartosci sekretu $id - $name nie bedzie ustawione" >&2
  fi
done

# ---------- szablony ----------
for tmpl in /opt/arete/templates/*.tmpl; do
  [ -e "$tmpl" ] || continue
  out="/run/arete/$(basename "$tmpl" .tmpl)"
  envsubst '${PROJECT_ID} ${ZONE}' < "$tmpl" > "$out"
  chmod 0644 "$out"
done
chmod 0711 /run/arete

# ---------- hak uslugi ----------
if [ -f /opt/arete/pre-start.sh ]; then
  # shellcheck source=/dev/null
  . /opt/arete/pre-start.sh
fi
echo "arete-config: gotowe ($(attr arete-service))"
