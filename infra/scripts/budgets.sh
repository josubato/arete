#!/usr/bin/env bash
# Budzety i wylacznik awaryjny. Puszczac po `terraform apply` (temat Pub/Sub
# arete-budget musi juz istniec). Idempotentne: istniejace budzety o tych
# nazwach sa usuwane i zakladane od nowa.
#
#   PROJECT=kuba-2026 BILLING=XXXXXX-XXXXXX-XXXXXX ./infra/scripts/budgets.sh
#
# Dwa budzety, oba liczone brutto (bez odejmowania kredytow - widac, ile ich schodzi):
#   arete-miesiac  - 300 PLN / miesiac kalendarzowy, maile 50/80/95% i prognoza.
#                    Wczesne ostrzezenie, ze cos zjada wiecej niz zwykle.
#   arete-kredyty  - cala pula kredytow do ich konca, maile 50/80/95%,
#                    a komunikaty na Pub/Sub -> funkcja arete-killswitch
#                    odpina billing przy 98%.
#
# Uwaga: dane o kosztach docieraja z opoznieniem kilku godzin, wiec wylacznik
# moze zadzialac troche za progiem - stad 98%, a nie 100%.
set -euo pipefail

PROJECT="${PROJECT:?ustaw PROJECT}"
BILLING="${BILLING:?ustaw BILLING}"
MONTHLY_PLN="${MONTHLY_PLN:-300}"
CREDITS_PLN="${CREDITS_PLN:-1100}"
CREDITS_START="${CREDITS_START:-2026-10-24}"
CREDITS_END="${CREDITS_END:-2027-01-23}"
TOPIC="projects/$PROJECT/topics/arete-budget"

recreate() {
  local name=$1; shift
  for id in $(gcloud billing budgets list --billing-account="$BILLING" \
                --filter="displayName=$name" --format="value(name)"); do
    gcloud billing budgets delete "$id" --quiet >/dev/null
  done
  gcloud billing budgets create --billing-account="$BILLING" --display-name="$name" \
    --filter-projects="projects/$PROJECT" --credit-types-treatment=exclude-all-credits \
    "$@" >/dev/null
  echo "ok: $name"
}

recreate arete-miesiac \
  --budget-amount="${MONTHLY_PLN}PLN" --calendar-period=month \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.8 \
  --threshold-rule=percent=0.95 \
  --threshold-rule=percent=0.95,basis=forecasted-spend

recreate arete-kredyty \
  --budget-amount="${CREDITS_PLN}PLN" \
  --start-date="$CREDITS_START" --end-date="$CREDITS_END" \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.8 \
  --threshold-rule=percent=0.95 \
  --notifications-rule-pubsub-topic="$TOPIC"

# stary budzet z pierwszego bootstrapu
for id in $(gcloud billing budgets list --billing-account="$BILLING" \
              --filter="displayName=arete-$PROJECT" --format="value(name)"); do
  gcloud billing budgets delete "$id" --quiet >/dev/null && echo "usuniety stary budzet arete-$PROJECT"
done
