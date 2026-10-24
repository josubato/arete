"""
Polecenia administracyjne (jako wlasciciel schematu, z pominieciem RLS).

    python -m app.cli adopt-legacy <username>
        dane sprzed kont (konto _legacy) przechodza na <username>, ktory
        zostaje wlascicielem (plan, Grafana)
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

from .crypto import email_index, encrypt, normalize_email
from .db import admin_engine
from .security import RESERVED, USERNAME_RE, hash_password, password_problems, pwned_count

LEGACY_ID = "00000000-0000-4000-8000-000000000001"
OWNED = ["user_profile", "daily_metrics", "workouts", "training_plans",
         "daily_recommendations", "nutrition_log", "shift_schedule",
         "body_measurements", "custom_workouts", "sync_state", "activity_routes",
         "garmin_accounts", "garmin_link_requests"]


def adopt_legacy(username: str) -> None:
    with admin_engine.begin() as conn:
        user = conn.execute(text("SELECT id, email_verified_at FROM users WHERE username = :u"),
                            {"u": username.lower()}).first()
        if not user:
            sys.exit(f"Nie ma konta {username}")
        if not user.email_verified_at:
            sys.exit("Najpierw potwierdz mail tego konta")
        if not conn.execute(text("SELECT 1 FROM users WHERE id = :l"), {"l": LEGACY_ID}).first():
            sys.exit("Danych sprzed kont juz nie ma (przepiete wczesniej)")
        uid = user.id
        # swiezo zalozone konto moglo juz dostac wlasne wiersze (np. profil) - stare wygrywaja
        for t in OWNED:
            conn.execute(text(f"DELETE FROM {t} WHERE user_id = :u"), {"u": uid})
            n = conn.execute(text(f"UPDATE {t} SET user_id = :u WHERE user_id = :l"),
                             {"u": uid, "l": LEGACY_ID}).rowcount
            print(f"  {t}: {n}")
        conn.execute(text("DELETE FROM invites WHERE created_by = :l"), {"l": LEGACY_ID})
        conn.execute(text("UPDATE users SET role = 'user' WHERE role = 'owner' AND id <> :u"), {"u": uid})
        conn.execute(text("UPDATE users SET role = 'owner' WHERE id = :u"), {"u": uid})
        conn.execute(text("DELETE FROM users WHERE id = :l"), {"l": LEGACY_ID})
    print(f"Gotowe - {username} jest wlascicielem danych sprzed kont.")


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
