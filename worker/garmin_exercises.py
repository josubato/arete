"""
Arete - pobranie katalogu cwiczen silowych z Garmin Connect.

Zegarek pokazuje animacje tylko dla cwiczen z wbudowanego katalogu, dopasowanych
po parze (kategoria, nazwa). Ten skrypt pobiera pelna liste i zapisuje ja do
pliku, zeby nie zgadywac nazw przy budowaniu treningow.

Uzycie:
  python garmin_exercises.py                 # pobierz i zapisz katalog
  python garmin_exercises.py --search bench  # znajdz cwiczenia po fragmencie nazwy
  python garmin_exercises.py --categories    # same kategorie

Wynik zapisywany jest do worker/exercises.json i worker/exercises.md
(ta druga wersja do czytania).
"""
import argparse
import json
import os
import sys
from collections import defaultdict

from dotenv import load_dotenv

try:
    from garminconnect import Garmin
except ImportError:
    sys.exit("Brak biblioteki: pip install garminconnect")

from garmin_api import describe, raw_get

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_DIR = os.path.expanduser("~/.garth")
OUT_JSON = os.path.join(HERE, "exercises.json")
OUT_MD = os.path.join(HERE, "exercises.md")

# Endpointy, pod ktorymi Garmin trzyma katalog. Nie sa udokumentowane,
# wiec probujemy kilku - ktorys powinien odpowiedziec.
ENDPOINTS = [
    "/activity-service/activity/exerciseTypes",
    "/workout-service/exercise/types",
    "/workout-service/workout/exercise/types",
    "/activity-service/exercise/types",
]


def get_client() -> Garmin:
    client = Garmin(os.getenv("GARMIN_EMAIL"), os.getenv("GARMIN_PASSWORD"))
    try:
        client.login(TOKEN_DIR)
        print("Zalogowano z cache tokenow")
    except Exception:
        print("Logowanie haslem...")
        client.login()
        if hasattr(client, "garth"):
            client.garth.dump(TOKEN_DIR)
    return client


def fetch_catalog(client: Garmin) -> list | dict | None:
    print(f"Dostepne metody dostepu: {describe(client)}\n")
    for ep in ENDPOINTS:
        try:
            data = raw_get(client, ep)
            if data:
                print(f"Katalog pobrany z {ep}")
                return data
            print(f"  {ep} -> pusta odpowiedz")
        except Exception as e:
            print(f"  {ep} -> {str(e).splitlines()[0][:80]}")
    return None


def normalize(data) -> dict[str, list[str]]:
    """
    Garmin zwraca katalog w roznych ksztaltach zaleznie od endpointu.
    Sprowadzamy do postaci: kategoria -> lista nazw cwiczen.
    """
    out: dict[str, list[str]] = defaultdict(list)

    if isinstance(data, dict):
        # {"CATEGORY": ["EXERCISE", ...]}
        for cat, items in data.items():
            if isinstance(items, list):
                for it in items:
                    name = it if isinstance(it, str) else (
                        it.get("exerciseName") or it.get("name") or it.get("key"))
                    if name:
                        out[str(cat)].append(str(name))
        if out:
            return dict(out)
        data = [data]

    if isinstance(data, list):
        for it in data:
            if not isinstance(it, dict):
                continue
            cat = (it.get("category") or it.get("categoryKey")
                   or it.get("exerciseCategory") or "INNE")
            name = (it.get("exerciseName") or it.get("name")
                    or it.get("key") or it.get("exerciseKey"))
            if name:
                out[str(cat)].append(str(name))

    return dict(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", help="szukaj cwiczen zawierajacych ten fragment")
    ap.add_argument("--categories", action="store_true", help="pokaz same kategorie")
    args = ap.parse_args()

    # jesli katalog juz pobrany, korzystamy z pliku
    catalog = None
    if os.path.exists(OUT_JSON) and (args.search or args.categories):
        catalog = json.load(open(OUT_JSON, encoding="utf-8"))
        print(f"Uzywam zapisanego katalogu ({OUT_JSON})\n")
    else:
        client = get_client()
        raw = fetch_catalog(client)
        if raw is None:
            sys.exit(
                "Nie udalo sie pobrac katalogu z zadnego znanego endpointu.\n"
                "Struktura API mogla sie zmienic. Treningi silowe da sie mimo to\n"
                "wyslac - beda bez animacji, z sama nazwa i liczba powtorzen."
            )
        catalog = normalize(raw)
        if not catalog:
            print("Odpowiedz przyszla, ale w nieznanym ksztalcie. Zapisuje surowa postac.")
            json.dump(raw, open(OUT_JSON, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            sys.exit(f"Surowa odpowiedz w {OUT_JSON} - przeslij ja, dopasujemy parser.")

        json.dump(catalog, open(OUT_JSON, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

        lines = ["# Katalog cwiczen Garmin Connect", ""]
        total = 0
        for cat in sorted(catalog):
            names = sorted(set(catalog[cat]))
            total += len(names)
            lines.append(f"## {cat}  ({len(names)})")
            lines.append("")
            for n in names:
                lines.append(f"- `{n}`")
            lines.append("")
        open(OUT_MD, "w", encoding="utf-8").write("\n".join(lines))

        print(f"\nZapisano {total} cwiczen w {len(catalog)} kategoriach")
        print(f"  {OUT_JSON}")
        print(f"  {OUT_MD}")

    if args.categories:
        print("\nKATEGORIE:")
        for cat in sorted(catalog):
            print(f"  {cat:32} {len(set(catalog[cat])):4} cwiczen")
        return

    if args.search:
        q = args.search.lower()
        print(f"\nSZUKAM: {q}\n")
        found = 0
        for cat in sorted(catalog):
            hits = sorted({n for n in catalog[cat] if q in n.lower()})
            if hits:
                print(f"  {cat}:")
                for h in hits:
                    print(f"    {h}")
                found += len(hits)
        print(f"\nZnaleziono: {found}")
        return

    # podglad
    print("\nPODGLAD (pierwsze 5 kategorii):")
    for cat in sorted(catalog)[:5]:
        names = sorted(set(catalog[cat]))
        print(f"\n  {cat} ({len(names)}):")
        for n in names[:8]:
            print(f"    {n}")
        if len(names) > 8:
            print(f"    ... i {len(names) - 8} wiecej")


if __name__ == "__main__":
    main()
