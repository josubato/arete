# Hak workera (wczytywany przez arete-config, ma dostep do funkcji secret).
# Tokeny sesji Garmina leza na dysku danych. Na pustym dysku (pierwsze
# uruchomienie) odtwarzamy je z sekretu arete-garmin-tokens, zeby nie
# logowac sie od nowa z kodem MFA.
mkdir -p /data/garth /data/logs
if [ -z "$(ls -A /data/garth)" ]; then
  if secret arete-garmin-tokens | base64 -d | tar xz -C /data/garth; then
    echo "worker: tokeny Garmina odtworzone z Secret Managera"
  else
    echo "worker: brak tokenow Garmina - infra/scripts/seed-garmin-tokens.sh" >&2
  fi
fi
chmod 700 /data/garth
# kontener dziala jako app (uid 10001) - pliki musza byc jego
chown -R 10001:10001 /data/garth /data/logs
