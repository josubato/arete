import Link from "next/link";

export const metadata = { title: "Prywatność - Arete" };

const POINTS: [string, string][] = [
  ["Co zbieramy", "Nazwę użytkownika, e-mail, hasło (tylko jako skrót), wybrany zegarek i dane z Twojego Garmina: sen, HRV, tętno, Body Battery, kroki, wagę i aktywności z trasą GPS. Nic więcej."],
  ["Po co", "Żeby codziennie podpowiadać trening, liczyć metryki i pokazywać aktywności znajomym, którym na to pozwolisz. Nie sprzedajemy danych, nie ma reklam ani śledzących skryptów."],
  ["Szyfrowanie w drodze", "Każde połączenie idzie przez HTTPS (TLS) z HSTS - przeglądarka nie zgodzi się na wersję nieszyfrowaną. Ciasteczko sesji jest HttpOnly i Secure, niedostępne dla skryptów."],
  ["Szyfrowanie w bazie", "E-mail i tokeny Garmina są szyfrowane AES-256-GCM, zanim trafią do bazy. Z hasła zostaje tylko skrót Argon2id - nikt, także administrator, nie odczyta go z powrotem. Hasła do Garmina nie przechowujemy wcale, a klucz oficjalnego API Garmina trzymamy zaszyfrowany - odwołasz go w Garmin Connect."],
  ["Izolacja kont", "Baza sama pilnuje, by każdy widział tylko swoje dane (row level security w PostgreSQL)."],
  ["Co widzą inni", "Przy publicznym profilu (domyślnie włączony, wyłączysz go w ustawieniach) inni użytkownicy widzą Twoją nazwę, aktywności w skrócie - sport, datę, czas, dystans, kalorie - i tygodniowe sumy w rankingu. Mapy, tętno, sen i inne metryki widzą wyłącznie obserwujący, których prośbę zaakceptujesz, i tylko to, co zaznaczysz."],
  ["Trasy", "Znajomym ucinamy domyślnie pierwsze i ostatnie 300 m każdej trasy, żeby nie zdradzić adresu. Każdą aktywność możesz też ukryć całkiem."],
  ["Gdzie leżą dane", "W Google Cloud, region Warszawa (europe-central2), z kopiami zapasowymi w tym samym regionie."],
  ["Twoje prawa", "Konto i wszystkie dane usuniesz jednym przyciskiem w ustawieniach - od razu i bezpowrotnie. Możesz też odpiąć Garmina albo zmienić, co widzą znajomi."],
];

export default function PrivacyPage() {
  return (
    <main className="max-w-3xl mx-auto px-5 sm:px-8 py-12">
      <Link href="/" className="label hover:text-ink">← Arete</Link>
      <h1 className="display-xl text-[64px] sm:text-[104px] mt-6">Prywatność</h1>
      <p className="mt-4 text-lg max-w-prose">Dane o zdrowiu to szczególna kategoria danych (art. 9 RODO). Tak się z nimi obchodzimy.</p>
      <dl className="mt-12">
        {POINTS.map(([k, v]) => (
          <div key={k} className="grid sm:grid-cols-[220px_1fr] gap-2 sm:gap-8 border-t-2 border-ink py-6">
            <dt className="font-display text-2xl">{k}</dt>
            <dd className="text-[17px] leading-relaxed">{v}</dd>
          </div>
        ))}
      </dl>
    </main>
  );
}
