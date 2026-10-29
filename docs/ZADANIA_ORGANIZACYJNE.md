# Arete — zadania organizacyjne (poza kodem)

Lista rzeczy do załatwienia równolegle z pracą nad kodem. Faza startupowa:
najpierw to, co odblokowuje pracę albo nic nie kosztuje; wydatki dopiero wtedy,
gdy są potrzebne.

Ceny są orientacyjne (stan na 10.2026) — sprawdź przed zakupem.

---

## Kolejność w skrócie

1. Spółka i umowa wspólników → od nich zależy konto Apple jako firma i wniosek do Garmina.
2. D-U-N-S (bezpłatny) → potrzebny do konta Apple jako firma.
3. Garmin Connect Developer Program → najdłużej czeka się na akceptację, złóż wniosek jak najwcześniej.
4. Apple Developer Program → bez niego nie przetestujemy HealthKit na telefonie.
5. Kredyty chmurowe i kontrola kosztów → zanim skończą się darmowe kredyty GCP.
6. Reszta (znak towarowy, RODO, płatności) → przed publicznym startem.

---

## 1. Firma

- [ ] **Forma prawna.** Przy dwóch wspólnikach zwykle spółka z o.o. (przez S24 online:
      opłaty rzędu kilkuset zł, kapitał minimum 5 000 zł). Jednoosobowa działalność jest
      tańsza, ale nie pasuje do dwóch właścicieli.
      Koszt: kilkaset zł + kapitał zakładowy.
- [ ] **Umowa wspólników:** podział udziałów, kto co robi, co gdy ktoś odchodzi
      (vesting, odkup udziałów). Najtańsza rzecz, która najczęściej ratuje startupy.
      Koszt: 0 zł (wzór) do ~1–3 tys. zł (prawnik).
- [ ] **Przeniesienie praw do kodu na spółkę.** Repozytorium jest dziś prywatne; inwestor,
      Apple i Garmin rozmawiają z firmą, więc kod (i nazwa) powinny do niej należeć.
      Koszt: 0 zł (zapis w umowie).
- [ ] **Konto firmowe w banku** — wiele banków ma darmowe konta dla nowych firm.
      Koszt: 0 zł.
- [ ] **Księgowość** — biuro rachunkowe albo księgowość online.
      Koszt: ok. 200–500 zł/mies. przy małej liczbie dokumentów.

## 2. Garmin Connect Developer Program

Oficjalny dostęp do danych Garmina (Health API, Activity API) i wysyłki treningów
(Training API). Zastąpi logowanie hasłem użytkownika, które łamie regulamin Garmina.

- [ ] Złożyć wniosek na developer.garmin.com (Connect Developer Program) jako firma,
      z opisem zastosowania: codzienna decyzja treningowa na podstawie snu, HRV,
      tętna spoczynkowego i aktywności; wysyłka treningów siłowych na zegarek.
- [ ] Wskazać potrzebne API: **Health**, **Activity**, **Training**.
- [ ] Po akceptacji: dostęp do środowiska testowego, klucze aplikacji → przekazać do
      Secret Managera (nie do repozytorium, nie mailem).
- [ ] Przeczytać warunki licencji: wymagania co do prywatności, wyświetlania marki
      Garmin, przechowywania danych.

Koszt: program jest bezpłatny dla zatwierdzonych firm — potwierdź w warunkach.
Czas: akceptacja może trwać tygodnie; nic nie stoi na przeszkodzie, żeby złożyć wniosek przed założeniem spółki, jeśli Garmin na to pozwala.

## 3. Apple Developer Program

Bez płatnego konta HealthKit nie zadziała na prawdziwym iPhonie, nie będzie
TestFlight ani App Store.

- [ ] **Decyzja: konto firmowe czy osobiste.**
  - Firmowe: w App Store widnieje nazwa spółki; wymaga numeru **D-U-N-S** (bezpłatny,
    wniosek przez stronę Apple, czeka się do ok. 2 tygodni).
  - Osobiste: od ręki, ale w App Store widnieje imię i nazwisko. Aplikację da się
    później przenieść na konto firmowe.
  - Zalecenie: jeśli spółka powstanie w ciągu 1–2 miesięcy — od razu firmowe;
    jeśli później — osobiste teraz, żeby nie blokować prac nad iOS.
- [ ] Opłacić program. Koszt: **99 USD/rok**.
- [ ] Zgłosić się do **App Store Small Business Program** — prowizja Apple 15% zamiast
      30% przy przychodach do 1 mln USD rocznie. Koszt: 0 zł.
- [ ] Sprzęt do testów: Mac (jest), iPhone i Apple Watch (wysyłka treningów przez
      WorkoutKit wymaga zegarka). Na start wystarczy jeden zestaw, np. używany.
- [ ] Testy z użytkownikami przez **TestFlight** (bezpłatnie, do 10 000 testerów).

## 4. Koszty chmury

Darmowe kredyty GCP skończą się po 90 dniach — wtedy rachunek przyjdzie naprawdę.

- [ ] **Sprawdzić w konsoli GCP, ile wynosi obecny miesięczny koszt** i kiedy kończą
      się kredyty. Budżety i wyłącznik awaryjny (killswitch) już są w Terraformie —
      upewnić się, że progi są ustawione na realne kwoty.
- [ ] Złożyć wniosek do **Google for Startups Cloud Program** (kredyty na GCP dla
      startupów; wymaga zwykle firmy i strony www). Koszt: 0 zł.
- [ ] Sentry (zbieranie błędów) — darmowy plan, region danych EU. Koszt: 0 zł.
- [ ] **Region US dopiero, gdy będą użytkownicy z USA.** Architektura to przewiduje,
      ale druga komórka to mniej więcej podwójny koszt stałej infrastruktury.

## 5. Nazwa i marka

- [ ] Sprawdzić, czy „Arete” nie koliduje z istniejącymi znakami towarowymi w
      branży fitness/aplikacji — bezpłatnie w **TMview** (wszystkie urzędy UE)
      i w bazie USPTO. Nazwa jest popularna, lepiej wiedzieć przed wydaniem
      pieniędzy na markę.
- [ ] Zgłoszenie znaku towarowego — dopiero gdy nazwa jest pewna.
      Koszt: znak unijny (EUIPO) od 850 EUR za jedną klasę; polski (UPRP) taniej.
- [ ] Domeny: aarete.pl jest. Rozważyć domenę globalną (.com / .app) pod rynek US,
      jeśli wolna w rozsądnej cenie.

## 6. Prawo i dane (przed publicznym startem, nie teraz)

- [ ] Konsultacja RODO: dane o zdrowiu (art. 9), DPIA, umowy powierzenia
      (GCP, Resend, Sentry), polityka prywatności i regulamin.
      Koszt: najtaniej pakiet „start-up” u kancelarii, rzędu kilku tys. zł.
- [ ] Polityka prywatności pod wymagania Apple (HealthKit) i Garmina — obie firmy
      jej wymagają przy publikacji.
- [ ] Regulamin z zastrzeżeniem, że aplikacja nie jest wyrobem medycznym.

## 7. Płatności (gdy będzie co sprzedawać)

- [ ] Model: subskrypcja w aplikacji iOS (przez Apple, 15% prowizji) i/lub na stronie
      (Stripe — bez opłat stałych, prowizja od transakcji).
- [ ] Faktury/VAT dla sprzedaży do konsumentów w UE (procedura OSS) — z księgową.

---

## Czego potrzebujemy od Ciebie po stronie kodu

| Kiedy | Co | Do czego |
|---|---|---|
| Po akceptacji Garmina | klucze aplikacji Garmin (do Secret Managera) | adapter oficjalnego API i webhooki |
| Po opłaceniu Apple | dostęp do konta (rola Developer) | aplikacja iOS, HealthKit, TestFlight |
| Po założeniu spółki | dane firmy | polityka prywatności, regulamin, stopka |
