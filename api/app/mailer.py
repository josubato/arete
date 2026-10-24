"""
Maile (potwierdzenie adresu, nowe haslo). SMTP: lokalnie Mailpit
(http://localhost:8025), w chmurze dostawca z domena aarete.pl.
Wysylka w tle (BackgroundTasks) - odpowiedz API nie czeka na serwer poczty.
"""
import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from .config import settings

log = logging.getLogger("arete.mail")

PAPER = "#F2EFE7"
INK = "#15171C"
ACCENT = "#C2410C"


def _layout(title: str, lead: str, button: str, url: str, foot: str, code: str = "") -> str:
    t, l, b, f = (html.escape(x) for x in (title, lead, button, foot))
    u = html.escape(url, quote=True)
    code_row = (f"""<tr><td style="padding:0 24px 24px;font:13px/1.4 Arial,sans-serif;color:#55585F;">albo wpisz kod na stronie:<br>
<span style="display:inline-block;margin-top:8px;font:700 34px/1 'Courier New',monospace;letter-spacing:8px;color:{INK};border:2px dashed {INK};padding:10px 14px;">{html.escape(code)}</span></td></tr>"""
                if code else "")
    return f"""<!doctype html><html lang="pl"><body style="margin:0;background:{PAPER};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};padding:32px 12px;">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#FBFAF6;border:2px solid {INK};">
<tr><td style="padding:14px 24px;border-bottom:2px solid {INK};font:700 13px/1 Arial,sans-serif;letter-spacing:3px;color:{INK};">
ARETE<span style="color:{ACCENT};">.</span></td></tr>
<tr><td style="padding:28px 24px 8px;font:800 30px/1.05 'Arial Narrow',Arial,sans-serif;text-transform:uppercase;color:{INK};">{t}</td></tr>
<tr><td style="padding:8px 24px 24px;font:15px/1.55 Arial,sans-serif;color:#3A3D45;">{l}</td></tr>
<tr><td style="padding:0 24px 28px;">
<a href="{u}" style="display:inline-block;background:{INK};color:{PAPER};text-decoration:none;font:700 14px/1 Arial,sans-serif;letter-spacing:1px;text-transform:uppercase;padding:14px 22px;">{b} &rarr;</a>
</td></tr>
{code_row}
<tr><td style="padding:0 24px 24px;font:12px/1.5 Arial,sans-serif;color:#6B6E76;">Jeśli przycisk nie działa, wklej w przeglądarkę:<br>
<span style="word-break:break-all;color:{INK};">{u}</span></td></tr>
<tr><td style="padding:14px 24px;border-top:1px solid #D9D4C7;font:12px/1.5 Arial,sans-serif;color:#6B6E76;">{f}</td></tr>
</table></td></tr></table></body></html>"""


def send(to: str, subject: str, text_body: str, html_body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=settings.mail_from.split("@")[-1].strip("> "))
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    try:
        if settings.smtp_tls == "ssl":
            smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15,
                                    context=ssl.create_default_context())
        else:
            smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            if settings.smtp_tls == "starttls":
                smtp.starttls(context=ssl.create_default_context())
        with smtp:
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        # adresu nie logujemy - to dana osobowa
        log.error("wysylka maila nie powiodla sie: %s", e.__class__.__name__)


def verify_email(to: str, username: str, url: str, code: str) -> None:
    lead = (f"Cześć {username}! Kliknij, żeby potwierdzić adres i dokończyć zakładanie konta, "
            "albo przepisz kod na stronie rejestracji. Link i kod działają 24 godziny.")
    foot = "To nie Ty zakładasz konto? Zignoruj tę wiadomość - bez potwierdzenia konto nie powstanie."
    send(to, f"{code} - Twój kod do Arete",
         f"{lead}\n\nKod: {code}\n\n{url}\n\n{foot}\n",
         _layout("Potwierdź adres", lead, "Potwierdzam", url, foot, code))


def reset_password(to: str, username: str, url: str) -> None:
    lead = (f"Cześć {username}! Ktoś (mamy nadzieję, że Ty) poprosił o nowe hasło. "
            "Link działa godzinę, a po zmianie hasła wylogujemy Cię ze wszystkich urządzeń.")
    foot = "To nie Ty? Zignoruj tę wiadomość - obecne hasło dalej działa."
    send(to, "Nowe hasło - Arete",
         f"{lead}\n\n{url}\n\n{foot}\n",
         _layout("Nowe hasło", lead, "Ustaw nowe hasło", url, foot))


def already_registered(to: str, url: str) -> None:
    lead = ("Ktoś próbował założyć konto w Arete na ten adres, ale konto już istnieje. "
            "Jeśli to Ty i nie pamiętasz hasła, ustaw nowe.")
    foot = "To nie Ty? Nic nie musisz robić - nikt nie dostał dostępu do Twojego konta."
    send(to, "Konto już istnieje - Arete",
         f"{lead}\n\n{url}\n\n{foot}\n",
         _layout("Masz już konto", lead, "Ustaw nowe hasło", url, foot))
