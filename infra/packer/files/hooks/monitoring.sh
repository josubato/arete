# Hak monitoringu: katalogi danych na dysku z wlascicielami jak w obrazach
# (prometheus = nobody 65534, grafana = 472).
mkdir -p /data/prometheus /data/grafana
chown -R 65534:65534 /data/prometheus
chown -R 472:0 /data/grafana
