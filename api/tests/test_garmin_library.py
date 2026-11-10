"""Porzadki w bibliotece Garmin Connect: co jest z Arete, co jest stare, co usunac."""
from datetime import date

from app.services import garmin_library as lib

TODAY = date(2026, 11, 10)


def item(wid, name, created="2026-10-20T19:03:11.0"):
    return {"id": wid, "name": name, "sport": "strength_training", "created": created, "updated": created}


def test_stamp_date_same_year():
    assert lib.stamp_date("24.10 Siłownia A", date(2026, 10, 20)) == date(2026, 10, 24)


def test_stamp_date_across_new_year():
    # wyslane 28.12 na 3 stycznia - to juz nastepny rok
    assert lib.stamp_date("03.01 Długi bieg", date(2026, 12, 28)) == date(2027, 1, 3)
    # wyslane 2.01 na 30.12 (spoznione) - poprzedni rok
    assert lib.stamp_date("30.12 Bieg Z2", date(2027, 1, 2)) == date(2026, 12, 30)


def test_stamp_date_ignores_other_names_and_bad_dates():
    assert lib.stamp_date("Moja siłownia", date(2026, 10, 20)) is None
    assert lib.stamp_date("31.02 Bieg", date(2026, 10, 20)) is None
    assert lib.stamp_date("24.10 Bieg", None) is None


def test_describe_marks_origin_and_old():
    items = [
        item("1", "24.10 Siłownia A"),                       # zapomniany przez baze, z data
        item("2", "Interwały 6x800"),                        # wlasny trening uzytkownika
        item("3", "07.11 Bieg Z2", "2026-11-01T08:00:00"),   # z Arete, swiezy (3 dni)
        item("4", "Siłownia z Kreatora"),                     # z Kreatora, bez daty
        item("5", "Cokolwiek"),                               # sesja planu wg bazy
    ]
    known = {"4": ("kreator", None), "5": ("plan", date(2026, 10, 1))}
    d = {i["id"]: i for i in lib.describe(items, known, TODAY, delete_ids=["2"])}

    assert d["1"]["origin"] == "arete" and d["1"]["old"]
    assert d["2"]["origin"] is None and not d["2"]["old"] and d["2"]["pending_delete"]
    assert d["3"]["origin"] == "arete" and not d["3"]["old"]
    assert d["4"]["origin"] == "kreator" and not d["4"]["old"]   # bez daty nie znika sam
    assert d["5"]["origin"] == "plan" and d["5"]["date"] == "2026-10-01" and d["5"]["old"]


def test_keep_days_boundary():
    # dokladnie 7 dni temu jeszcze zostaje, 8 dni temu - do kosza
    d = lib.describe([item("a", "03.11 Bieg", "2026-11-01T08:00:00"),
                      item("b", "02.11 Bieg", "2026-11-01T08:00:00")], {}, TODAY, [])
    old = {i["id"]: i["old"] for i in d}
    assert old == {"a": False, "b": True}


def test_to_delete_respects_auto_clean():
    d = lib.describe([item("1", "24.10 Siłownia A"), item("2", "Mój bieg")], {}, TODAY, ["2"])
    assert set(lib.to_delete(d, auto_clean=True)) == {"1", "2"}
    assert lib.to_delete(d, auto_clean=False) == ["2"]   # wlasne zaznaczenie zawsze


def test_to_delete_is_capped():
    d = lib.describe([item(str(n), "01.10 Bieg") for n in range(200)], {}, TODAY, [])
    assert len(lib.to_delete(d, auto_clean=True)) == lib.MAX_DELETE
