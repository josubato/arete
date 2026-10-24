#!/usr/bin/env bash
# Przygotowanie obrazu maszyny dla jednej uslugi Arete. Uruchamia Packer (root).
#   SERVICE        api | web | worker | monitoring
#   IMAGE          kontener uslugi z Artifact Registry (pusty dla monitoringu)
#   REGISTRY_HOST  np. europe-central2-docker.pkg.dev
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
SRC=/tmp/arete

# ---------- system ----------
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl jq gettext-base \
  prometheus-node-exporter

# Docker z oficjalnego repo (compose plugin w aktualnej wersji - potrzebny env_file format: raw)
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian bookworm stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-compose-plugin

# logi kontenerow prosto do Cloud Logging (docker logs dalej dziala dzieki cache)
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "log-driver": "gcplogs",
  "log-opts": { "gcp-log-cmd": "false" }
}
EOF
systemctl restart docker

# ---------- usluga ----------
install -d -m 0755 /opt/arete /opt/arete/templates
install -m 0755 "$SRC/arete-config.sh" /usr/local/bin/arete-config
install -m 0644 "$SRC/arete-config.service" /etc/systemd/system/arete-config.service
install -m 0644 "$SRC/arete.service" /etc/systemd/system/arete.service
if [ -f "$SRC/hooks/$SERVICE.sh" ]; then
  install -m 0644 "$SRC/hooks/$SERVICE.sh" /opt/arete/pre-start.sh
fi

# compose z wpisana konkretna wersja kontenera
IMAGE="$IMAGE" envsubst '${IMAGE}' < "$SRC/compose/$SERVICE.yml" > /opt/arete/compose.yml

if [ "$SERVICE" = "monitoring" ]; then
  cp -r "$SRC/monitoring" /opt/arete/monitoring
  # konfiguracja Prometheusa z adresami z GCP renderowana przy starcie (projekt, strefa)
  mv /opt/arete/monitoring/prometheus/prometheus.gcp.yml.tmpl /opt/arete/templates/prometheus.yml.tmpl
  rm -rf /opt/arete/monitoring/grafana/build_dashboards.py
  chmod -R a+rX /opt/arete/monitoring
fi

# ---------- kontenery wypiekane w obraz ----------
if [ -n "$IMAGE" ]; then
  TOKEN=$(curl -sf -H 'Metadata-Flavor: Google' \
    http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token \
    | jq -r .access_token)
  echo "$TOKEN" | docker login -u oauth2accesstoken --password-stdin "https://$REGISTRY_HOST"
fi
docker compose -f /opt/arete/compose.yml pull
docker logout "https://$REGISTRY_HOST" || true
rm -rf /root/.docker

systemctl daemon-reload
systemctl enable arete-config.service arete.service prometheus-node-exporter.service

# ---------- sprzatanie ----------
apt-get clean
rm -rf /var/lib/apt/lists/* "$SRC"
echo "obraz $SERVICE gotowy"
