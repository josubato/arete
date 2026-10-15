#!/usr/bin/env bash
# Instaluje demona synchronizacji jako usluge systemd.
# Uruchom z katalogu worker:  sudo ./install-sync.sh
set -euo pipefail

WORKER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_USER="${SUDO_USER:-$USER}"
UNIT=/etc/systemd/system/arete-sync.service

if [ ! -x "$WORKER_DIR/.venv/bin/python" ]; then
  echo "Brak venva w $WORKER_DIR/.venv"
  echo "Utworz go: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
fi

if [ ! -f "$WORKER_DIR/../.env" ]; then
  echo "Brak pliku .env w $(dirname "$WORKER_DIR")"
  exit 1
fi

sed -e "s|UZYTKOWNIK|$RUN_USER|g" \
    -e "s|/home/$RUN_USER/arete/worker|$WORKER_DIR|g" \
    "$WORKER_DIR/arete-sync.service" > "$UNIT"

systemctl daemon-reload
systemctl enable --now arete-sync

echo
echo "Gotowe. Uzytkownik: $RUN_USER, katalog: $WORKER_DIR"
echo
systemctl --no-pager status arete-sync | head -12
echo
echo "Podglad na zywo:  journalctl -u arete-sync -f"
