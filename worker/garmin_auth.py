"""
Logowanie do Garmin Connect, wspolne dla skryptow workera.

Demon (sync_daemon.py) uruchamia skrypty osobno dla kazdego konta: tokeny
tej osoby zapisuje do prywatnego katalogu tymczasowego i podaje go w
GARMINTOKENS, a konto Arete w ARETE_USER_ID (naglowek X-Arete-User).
Biblioteka odswieza tokeny w tym samym katalogu - demon odsyla je potem do API.

Haslem logujemy sie tylko przy recznym uruchomieniu z GARMIN_EMAIL i
GARMIN_PASSWORD w srodowisku (np. diagnostyka na wlasnym koncie).
"""
import os

from garminconnect import Garmin

TOKEN_DIR = os.getenv("GARMINTOKENS") or os.path.expanduser("~/.garth")


def get_client(verbose: bool = True) -> Garmin:
    email, password = os.getenv("GARMIN_EMAIL"), os.getenv("GARMIN_PASSWORD")
    client = Garmin(email, password)
    try:
        client.login(TOKEN_DIR)
        if verbose:
            print("Zalogowano z tokenow")
    except Exception:
        if not (email and password):
            raise SystemExit("Tokeny Garmina wygasly - podepnij Garmina ponownie w ustawieniach konta")
        print("Tokeny nieaktualne - logowanie haslem...")
        client.login()
        client.client.dump(TOKEN_DIR)
    return client
