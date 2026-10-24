/*
  Adres API wyznaczany w przegladarce, nie na etapie budowania.

  Zmienne NEXT_PUBLIC_* sa wkompilowywane podczas `npm run build`, wiec
  ustawienie ich w sekcji `environment` docker-compose nic nie daje dla kodu
  klienta - do paczki trafialby wtedy fallback localhost. Przy wejsciu
  z telefonu "localhost" oznacza sam telefon i zapytania nie maja dokad trafic.

  Dlatego adres bierzemy z hosta, pod ktorym otwarto strone: wejscie na
  localhost:3000 kieruje do localhost:8000, a wejscie na 192.168.1.15:3000
  do 192.168.1.15:8000. Zmiana adresu w sieci nie wymaga przebudowy.

  NEXT_PUBLIC_API_URL nadal ma pierwszenstwo, jesli ktos ustawi go jako
  argument budowania - przydatne, gdy API stoi pod inna domena.
*/

const API_PORT = "8000";

export function apiUrl(): string {
  const fromEnv = process.env.NEXT_PUBLIC_API_URL;
  if (fromEnv) return fromEnv;

  if (typeof window !== "undefined") {
    const { protocol, hostname, port, origin } = window.location;
    // Bez portu w adresie (80/443) strona stoi za load balancerem w chmurze,
    // ktory kieruje /api/* do API - wtedy ten sam adres co strona.
    if (!port) return origin;
    return `${protocol}//${hostname}:${API_PORT}`;
  }

  // render po stronie serwera - wartosc i tak nie jest wtedy uzywana
  return `http://localhost:${API_PORT}`;
}
