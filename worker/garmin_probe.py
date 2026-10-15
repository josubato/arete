"""
Arete - rozpoznanie, jak w zainstalowanej wersji biblioteki wykonac
surowe zapytanie do Garmin Connect.

Biblioteka garminconnect zmieniala sposob dostepu do niskopoziomowego klienta
miedzy wersjami: raz byl to atrybut `garth`, raz metoda `connectapi`, raz
`modern_rest_client`. Zamiast zgadywac, sprawdzamy co jest dostepne.

Uzycie:
  python garmin_probe.py
"""
import os
import sys

from dotenv import load_dotenv

try:
    import garminconnect
    from garminconnect import Garmin
except ImportError:
    sys.exit("Brak biblioteki: pip install garminconnect")

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
TOKEN_DIR = os.path.expanduser("~/.garth")


def main():
    print(f"garminconnect: {getattr(garminconnect, '__version__', 'wersja nieznana')}")
    try:
        import garth
        print(f"garth:         {getattr(garth, '__version__', 'wersja nieznana')}")
    except ImportError:
        print("garth:         niezainstalowany")

    client = Garmin(os.getenv("GARMIN_EMAIL"), os.getenv("GARMIN_PASSWORD"))
    try:
        client.login(TOKEN_DIR)
        print("Zalogowano z cache tokenow\n")
    except Exception:
        client.login()
        client.garth.dump(TOKEN_DIR) if hasattr(client, "garth") else None
        print("Zalogowano haslem\n")

    # --- co udostepnia obiekt klienta ---
    print("ATRYBUTY KLIENTA zwiazane z dostepem do API:")
    interesting = []
    for a in dir(client):
        if a.startswith("_"):
            continue
        low = a.lower()
        if any(k in low for k in ("garth", "connectapi", "rest", "client",
                                  "request", "get", "post", "session", "api")):
            interesting.append(a)
    for a in sorted(interesting)[:40]:
        kind = "metoda" if callable(getattr(client, a, None)) else "atrybut"
        print(f"  {a:38} {kind}")

    # --- metody zwiazane z trenigami i cwiczeniami ---
    print("\nMETODY DOTYCZACE TRENINGOW / CWICZEN:")
    found = [a for a in dir(client)
             if not a.startswith("_")
             and any(k in a.lower() for k in ("workout", "exercise", "schedule"))]
    if found:
        for a in sorted(found):
            print(f"  {a}")
    else:
        print("  brak - ta wersja moze nie wspierac tworzenia treningow")

    # --- proba wykonania surowego zapytania ---
    print("\nPROBA SUROWEGO ZAPYTANIA (/userprofile-service/socialProfile):")
    test_path = "/userprofile-service/socialProfile"
    ways = []

    if hasattr(client, "connectapi"):
        ways.append(("client.connectapi(path)",
                     lambda: client.connectapi(test_path)))
    if hasattr(client, "garth"):
        ways.append(("client.garth.connectapi(path)",
                     lambda: client.garth.connectapi(test_path)))
    if hasattr(client, "modern_rest_client"):
        ways.append(("client.modern_rest_client.get(path)",
                     lambda: client.modern_rest_client.get(test_path).json()))
    try:
        import garth as _g
        ways.append(("garth.connectapi(path)", lambda: _g.connectapi(test_path)))
        if hasattr(_g, "client"):
            ways.append(("garth.client.connectapi(path)",
                         lambda: _g.client.connectapi(test_path)))
    except ImportError:
        pass

    working = []
    for label, fn in ways:
        try:
            r = fn()
            preview = str(r)[:70].replace("\n", " ")
            print(f"  DZIALA   {label}")
            print(f"           -> {preview}...")
            working.append(label)
        except Exception as e:
            print(f"  blad     {label}: {str(e)[:70]}")

    print("\n" + "=" * 62)
    if working:
        print("DZIALAJACE SPOSOBY DOSTEPU:")
        for w in working:
            print(f"  {w}")
        print("\nPrzeslij ta liste - dopasuje garmin_push.py i garmin_exercises.py.")
    else:
        print("Zaden ze sprawdzonych sposobow nie zadzialal.")
        print("Przeslij cala powyzsza liste atrybutow - poszukamy innej drogi.")


if __name__ == "__main__":
    main()
