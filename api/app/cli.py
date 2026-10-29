"""
Polecenia administracyjne (jako wlasciciel schematu, z pominieciem RLS).

    python -m app.cli adopt-legacy <username>
        dane sprzed kont (konto _legacy) dolaczaja do konta <username>
        (bez kasowania tego, co juz ma), a ono zostaje wlascicielem
    python -m app.cli create-owner <username> <email>
        konto wlasciciela od razu potwierdzone (bez maila - zanim dziala poczta)
        i przepiecie na nie danych sprzed kont; haslo wpisuje sie ukryte

Lokalnie:  docker compose exec api python -m app.cli create-owner <nazwa> <mail>
W chmurze: na maszynie API ->
    sudo docker compose -f /opt/arete/compose.yml exec api python -m app.cli create-owner <nazwa> <mail>
"""
import argparse
import getpass
import sys
import uuid

from sqlalchemy import text

from .crypto import credentials_aad, decrypt, email_index, encrypt, normalize_email
from .db import admin_engine
from .security import RESERVED, USERNAME_RE, hash_password, password_problems, pwned_count

LEGACY_ID = "00000000-0000-4000-8000-000000000001"


def _columns(conn, table: str) -> list[str]:
    return [r[0] for r in conn.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t"
    ), {"t": table})]


def adopt_legacy(username: str) -> None:
    """
    Laczy dane sprzed kont z kontem <username> i robi z niego wlasciciela.

    Nic z nowego konta nie ginie:
      - dni metryk: wiersze z obu kont skladane pole po polu (nowe wygrywa,
        puste uzupelnia stare - np. VO2max i prognozy, ktorych nie daje
        Personal API); dni tylko ze starego konta dochodza w calosci,
      - aktywnosci: stare dochodza, jesli tej samej (source, external_id)
        nowe konto jeszcze nie ma; trasy ida za aktywnosciami,
      - plan, profil, pomiary, treningi z Kreatora, grafik zmian: ze starego,
      - dni wg dostawcy: stare dochodza tam, gdzie nowe ich nie ma; surowe
        dane starego konta przepadaja (szyfrogram jest zwiazany z kontem,
        a worker pobierze je ponownie),
      - podpiecie dostawcow i stan synchronizacji: zostaja z nowego konta.
    """
    with admin_engine.begin() as conn:
        user = conn.execute(text("SELECT id, email_verified_at FROM users WHERE username = :u"),
                            {"u": username.lower()}).first()
        if not user:
            sys.exit(f"Nie ma konta {username}")
        if not user.email_verified_at:
            sys.exit("Najpierw potwierdz mail tego konta")
        if not conn.execute(text("SELECT 1 FROM users WHERE id = :l"), {"l": LEGACY_ID}).first():
            sys.exit("Danych sprzed kont juz nie ma (przepiete wczesniej)")
        p = {"u": user.id, "l": LEGACY_ID}

        def run(label: str, sql: str) -> None:
            n = conn.execute(text(sql), p).rowcount
            print(f"  {label}: {n}")

        # dni metryk: najpierw uzupelnienie wspolnych dni, potem reszta starych
        cols = [c for c in _columns(conn, "daily_metrics") if c not in ("user_id", "date", "source")]
        sets = ", ".join(f"{c} = COALESCE(n.{c}, o.{c})" for c in cols)
        run("daily_metrics (uzupelnione pola)", f"""
            UPDATE daily_metrics n SET {sets} FROM daily_metrics o
            WHERE n.user_id = :u AND o.user_id = :l AND o.date = n.date""")
        run("daily_metrics (dodane dni)", """
            UPDATE daily_metrics o SET user_id = :u WHERE o.user_id = :l
              AND NOT EXISTS (SELECT 1 FROM daily_metrics n WHERE n.user_id = :u AND n.date = o.date)""")
        for t in ("daily_recommendations", "shift_schedule"):
            run(t, f"""
                UPDATE {t} o SET user_id = :u WHERE o.user_id = :l
                  AND NOT EXISTS (SELECT 1 FROM {t} n WHERE n.user_id = :u AND n.date = o.date)""")

        run("daily_metrics_by_source", """
            UPDATE daily_metrics_by_source o SET user_id = :u WHERE o.user_id = :l
              AND NOT EXISTS (SELECT 1 FROM daily_metrics_by_source n
                              WHERE n.user_id = :u AND n.source = o.source AND n.date = o.date)""")

        # aktywnosci: plan (bez external_id) i te, ktorych nowe konto nie ma
        run("workouts", """
            UPDATE workouts o SET user_id = :u WHERE o.user_id = :l
              AND (o.external_id IS NULL OR NOT EXISTS (
                SELECT 1 FROM workouts n WHERE n.user_id = :u AND n.source = o.source
                                           AND n.external_id = o.external_id))"""
        )
        run("activity_routes", """
            UPDATE activity_routes r SET user_id = :u
            WHERE r.user_id = :l AND EXISTS (SELECT 1 FROM workouts w WHERE w.id = r.workout_id AND w.user_id = :u)""")

        # ustawienia i rzeczy wpisywane recznie - ze starego konta
        conn.execute(text("""DELETE FROM user_profile WHERE user_id = :u
                             AND EXISTS (SELECT 1 FROM user_profile WHERE user_id = :l)"""), p)
        run("user_profile", "UPDATE user_profile SET user_id = :u WHERE user_id = :l")
        conn.execute(text("""DELETE FROM training_plans n WHERE n.user_id = :u
                             AND EXISTS (SELECT 1 FROM training_plans o WHERE o.user_id = :l AND o.week_start = n.week_start)"""), p)
        for t in ("training_plans", "nutrition_log", "body_measurements", "custom_workouts"):
            run(t, f"UPDATE {t} SET user_id = :u WHERE user_id = :l")

        # dostawcy i synchronizacja - z nowego konta; stare przechodzi tylko, gdy nowe nie ma.
        # Dane dostepowe sa zwiazane z kontem (AAD), wiec przeszyfrowujemy je dla nowego.
        old = conn.execute(text("""
            SELECT provider, credentials_enc FROM provider_connections o WHERE o.user_id = :l
              AND NOT EXISTS (SELECT 1 FROM provider_connections n
                              WHERE n.user_id = :u AND n.provider = o.provider)"""), p).all()
        for provider, enc in old:
            fresh = (encrypt(decrypt(enc, aad=credentials_aad(provider, LEGACY_ID)),
                             aad=credentials_aad(provider, user.id)) if enc else None)
            conn.execute(text("""UPDATE provider_connections SET user_id = :u, credentials_enc = :c
                                 WHERE user_id = :l AND provider = :pr"""),
                         {**p, "c": fresh, "pr": provider})
        print(f"  provider_connections: {len(old)}")
        run("sync_state", """UPDATE sync_state SET user_id = :u WHERE user_id = :l
                             AND NOT EXISTS (SELECT 1 FROM sync_state WHERE user_id = :u)""")

        conn.execute(text("DELETE FROM invites WHERE created_by = :l"), p)
        conn.execute(text("UPDATE users SET role = 'user' WHERE role = 'owner' AND id <> :u"), p)
        conn.execute(text("UPDATE users SET role = 'owner', onboarded_at = COALESCE(onboarded_at, now()) WHERE id = :u"), p)
        # konto _legacy z tym, co zostalo (duplikaty) - kaskada w bazie
        conn.execute(text("DELETE FROM users WHERE id = :l"), p)
    print(f"Gotowe - dane sprzed kont sa na koncie {username}, a {username} jest wlascicielem.")


def create_owner(username: str, email: str) -> None:
    username, email = username.strip().lower(), normalize_email(email)
    if not USERNAME_RE.match(username) or username in RESERVED:
        sys.exit("Nazwa: 3-24 znaki, male litery, cyfry, kropka, podkreslnik")
    password = getpass.getpass("Haslo: ")
    if getpass.getpass("Powtorz: ") != password:
        sys.exit("Hasla sie roznia")
    problems = password_problems(password, username, email)
    if pwned_count(password):
        problems.append("to haslo bylo w wyciekach")
    if problems:
        sys.exit("Haslo: " + ", ".join(problems))
    uid = uuid.uuid4()
    with admin_engine.begin() as conn:
        taken = conn.execute(text("SELECT 1 FROM users WHERE username = :u OR email_hash = :h"),
                             {"u": username, "h": email_index(email)}).first()
        if taken:
            sys.exit("Taka nazwa albo mail juz jest")
        conn.execute(text("""
            INSERT INTO users (id, username, email_enc, email_hash, password_hash, role, email_verified_at,
                               onboarded_at, watch)
            VALUES (:id, :u, :e, :h, :p, 'user', now(), now(), 'garmin')
        """), {"id": uid, "u": username, "e": encrypt(email, aad=f"email:{uid}"),
               "h": email_index(email), "p": hash_password(password)})
    print(f"Konto {username} gotowe.")
    adopt_legacy(username)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("adopt-legacy")
    a.add_argument("username")
    o = sub.add_parser("create-owner")
    o.add_argument("username")
    o.add_argument("email")
    args = ap.parse_args()
    if args.cmd == "create-owner":
        create_owner(args.username, args.email)
    else:
        adopt_legacy(args.username)


if __name__ == "__main__":
    main()
