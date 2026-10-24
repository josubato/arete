#!/usr/bin/env bash
# Przeniesienie bazy miedzy laptopem a Cloud SQL przez bucket z kopiami.
#
#   ./infra/scripts/migrate-db.sh import   # lokalny Postgres (docker) -> Cloud SQL
#   ./infra/scripts/migrate-db.sh export   # Cloud SQL -> plik .sql.gz w buckecie
#
# Eksport przydaje sie przed przeprowadzka na nowe konto (kredyty do 23.01.2027):
# eksport tutaj, bootstrap + terraform na nowym projekcie, import tam.
set -euo pipefail
PROJECT="${PROJECT:-kuba-2026}"
BUCKET="${BUCKET:-${PROJECT}-arete-backups}"
INSTANCE="${INSTANCE:-$(gcloud sql instances list --project="$PROJECT" --filter='name~^arete-pg' --format='value(name)' | head -1)}"
STAMP=$(date +%Y%m%d-%H%M%S)

case "${1:-}" in
  import)
    FILE="arete-local-$STAMP.sql.gz"
    # bez wlascicieli i uprawnien: w Cloud SQL tabele naleza do uzytkownika arete
    docker compose exec -T db pg_dump -U arete -d arete --no-owner --no-privileges \
      | gzip > "/tmp/$FILE"
    gcloud storage cp "/tmp/$FILE" "gs://$BUCKET/$FILE" --project="$PROJECT"
    rm -f "/tmp/$FILE"
    gcloud sql import sql "$INSTANCE" "gs://$BUCKET/$FILE" --database=arete --user=arete \
      --project="$PROJECT" --quiet
    echo "ok: zaimportowano $FILE do $INSTANCE"
    ;;
  export)
    FILE="arete-cloudsql-$STAMP.sql.gz"
    gcloud sql export sql "$INSTANCE" "gs://$BUCKET/$FILE" --database=arete \
      --project="$PROJECT" --quiet
    echo "ok: gs://$BUCKET/$FILE"
    ;;
  *)
    echo "uzycie: $0 import|export" >&2
    exit 1
    ;;
esac
