# Etap 15 — izolacja sesji OTel i laboratorium

Data: 2026-12-05.

## Poprawka cyklu sesji

Opóźnione żądanie zatrzymania ze starego panelu mogło zatrzymać nową sesję,
ponieważ odczyt i stop nie identyfikowały właściciela tokenem. Teraz oba endpointy
wymagają `X-AgentLearn-Token`, a sprawdzenie i operacja odbywają się pod tą samą
blokadą. Stary token nie odczytuje raportu i nie zatrzymuje nowej sesji.

Panel wysyła token również podczas odpytywania i sprzątania sesji, rozpoznaje 403,
blokuje wielokrotne kliknięcie start/stop podczas żądania i zatrzymuje sesję,
której uruchomienie zakończyło się po zamknięciu panelu lub zmianie grafu.
Nowa sesja nadal świadomie zastępuje poprzednią: to jeden lokalny odbiornik.

Zmiana kontraktu API: skrypty korzystające z `GET /otel/live` lub
`POST /otel/live/stop` muszą dodać nagłówek tokena. Szczegóły:
[EXTENSIONS](../docs/EXTENSIONS.md).

## Laboratorium

Uruchomiono istniejący eksport `data/live-demo/compose.yaml`, z fikcyjnymi
danymi DEMO/TEST i izolowanymi sieciami Dockera. Symulator osiągnął **31/31**
oczekiwanych wyników, w tym odrzucenie braku tożsamości, niedozwolonych uprawnień,
wyjścia poza allowlistę i niepoprawnych argumentów.

Uruchomienie:

```powershell
docker compose -f data/live-demo/compose.yaml up -d --wait
docker compose -f data/live-demo/compose.yaml --profile tools run --rm --no-deps simulator
```

Podgląd aplikacji: http://127.0.0.1:8000/; laboratorium: http://127.0.0.1:8010/.
Nie wdrażano niczego do GCP i nie zmieniano polityk ani wersji kontenerów laboratorium.

## Weryfikacja

- Pytest z Terraform validate i Checkov: **259 passed**.
- Ruff i build Vite: poprawne.
- Symulator działającego laboratorium: **31/31**.
- Testy przeglądarkowe uruchomiono z `LIVE_RANGE_URL=http://127.0.0.1:8010`,
  obejmując również wcześniej pomijany runtime, zastąpienie sesji w drugiej karcie
  i zmianę projektu. Pierwszy bieg: 32 passed, 2 failed z powodu synchronizacji
  testów (brak akceptacji zastąpienia projektu i brak oczekiwania na zakończenie
  importu). Po poprawieniu testów: 8/8 w powtórzeniu OTel/rozszerzeń/runtime.
  Łącznie **34 różne testy UI przeszły**, bez pominiętych scenariuszy.
  Test zapisu OTel akceptuje teraz potwierdzenie nadpisania istniejącego projektu,
  dzięki czemu ponowny bieg rzeczywiście sprawdza zapis.
- Przebudowana aplikacja Docker osiągnęła stan healthy.

Ograniczenia odbiornika pozostają bez zmian: jeden proces, OTLP JSON, ostatnia paczka,
15 minut sesji, bez łączenia spanów między paczkami. Wyniki lokalnych testów nie
potwierdzają działania infrastruktury GCP ani usunięcia znalezisk całego potoku skanerów.
