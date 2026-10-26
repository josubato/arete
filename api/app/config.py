from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://arete:arete_dev_password@localhost:5432/arete"
    # haslo roli aplikacji (praca API pod row level security); puste = bez RLS
    app_db_password: str = ""
    # nazwa tej roli. Role sa wspolne dla calej instancji Postgresa, wiec DEV
    # na tej samej instancji co PROD ma wlasna (arete_dev_app) - inaczej
    # migracje DEV ustawialyby haslo roli produkcji
    app_db_role: str = "arete_app"
    anthropic_api_key: str = ""
    timezone: str = "Europe/Warsaw"

    # klucz glowny danych (32 bajty w base64): szyfrowanie maili i tokenow
    # Garmina + HMAC do wyszukiwania. Zgubiony klucz = nieczytelne maile.
    data_key: str = ""

    # adres, pod ktorym ludzie otwieraja strone - linki w mailach, kontrola Origin
    public_url: str = "http://localhost:3000"
    # dodatkowe dozwolone Origin (po przecinku), np. adres w sieci domowej
    extra_origins: str = ""
    # ciasteczko tylko po HTTPS (w chmurze zawsze; lokalnie po http - wylaczone)
    cookie_secure: bool = False
    session_days: int = 30

    # poczta (lokalnie Mailpit, w chmurze np. Resend przez SMTP)
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: str = "none"          # none | starttls | ssl
    mail_from: str = "Arete <no-reply@aarete.pl>"

    # worker -> API: lokalnie wspolny sekret, w chmurze token tozsamosci Google
    # (OIDC z serwera metadanych) wystawiony dla konta serwisowego workera
    service_token: str = ""
    service_audience: str = ""
    service_accounts: str = ""      # dozwolone konta serwisowe, po przecinku

    # ile proxy dopisuje sie do X-Forwarded-For (load balancer GCP = 2:
    # "<klient>, <LB>"); 0 = adres polaczenia
    trusted_proxy_hops: int = 0

    # sprawdzanie hasel w wyciekach (Have I Been Pwned, k-anonimowosc:
    # wysylamy tylko 5 znakow skrotu SHA-1)
    hibp_check: bool = True


settings = Settings()
