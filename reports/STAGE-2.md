# Raport Etapu 2 — analiza na żywo i edukacja

Data: 2026-11-28. Zakres zakończony; STOP przed Etapem 3 (ścieżką szkoleniową).

## Działające funkcje

- Automatyczna analiza po zmianie modelu, z opóźnieniem 300 ms ograniczającym liczbę żądań podczas pisania. Zmiany układu nie wpływają na ocenę i nie uruchamiają analizy.
- Prawy panel „Ryzyka”: liczby otwartych, obniżonych i zneutralizowanych znalezisk, poziomy ryzyka oraz lista wyników.
- Kliknięcie znaleziska podświetla węzły i krawędzie dowodowe oraz dopasowuje widok grafu. Szczegóły zawierają „dlaczego”, ograniczenia, mapowania OWASP i źródła.
- Opcje zabezpieczeń dodawane jednym kliknięciem. Wszystkie wymagania opcji są stosowane razem; już istniejąca wyłączona kontrolka jest włączana zamiast duplikowana. Opisy pokazują kompromisy oraz odsyłacz „Dlaczego”.
- Tryb „Co jeśli”: włączanie i wyłączanie każdej przypiętej kontrolki bez jej usuwania; nowy wynik analizy i możliwość zapisania stanu. Przełącznik dostępny również we właściwościach elementu.
- Macierz wszystkich 20 pozycji przypiętych edycji OWASP, oparta na wersjonowanych identyfikatorach z katalogu. Statusy: pokryte, częściowo, brak i nie oceniono. Pokazuje również liczbę reguł oraz znalezisk.
- Widoczne oznaczenia „szkic - do weryfikacji” przy wynikach, kontrolkach i macierzy. Mapowania pozostają autorskimi propozycjami.

## Poprawność i granice oceny

Wynik jest powiązany z wersją analizowanego modelu. Po zmianie poprzedni wynik nie jest prezentowany jako aktualny. Żądania nieaktualne są anulowane, a spóźnione odpowiedzi ignorowane. Błąd walidacji lub API pokazuje komunikat zamiast starych ryzyk; można ponowić analizę.

„Pokryte” w macierzy oznacza wyłącznie neutralizację wszystkich **znalezionych** ryzyk kategorii. Przy braku znalezisk pojawia się „Nie oceniono”, nawet jeśli katalog zawiera regułę dla tej kategorii. Stan nie stanowi oceny zgodności ani dowodu bezpieczeństwa. Aplikacja nie uruchamia prawdziwych zabezpieczeń.

## Testy

- Backend: **52 testy zaliczone**, w tym weryfikacja metadanych edycji OWASP i poprawności identyfikatorów mapowań. Pozostaje ostrzeżenie deprecacyjne Starlette/AnyIO.
- Ruff: adr, tests, scripts — zaliczone.
- Vite: build lokalny i Docker — zaliczone; końcowy JS `index-C6Xd0aeV.js`.
- Playwright: **5 dotychczasowych scenariuszy edytora zaliczonych** oraz **4 nowe testy zaliczone** (trzy scenariusze przeglądarkowe i test agregacji macierzy). Nowy zestaw po poprawieniu oczekiwania testowego: 4/4 w 21,5 s.
- Nowe scenariusze: podświetlanie dowodów, opcja zabezpieczeń, przełączanie i utrwalenie stanu, ponowne włączenie bez duplikatu, błędny szkic bez starego wyniku, awaria API i ponowienie, spóźniona odpowiedź po zmianie projektu oraz macierz na ekranie 390 px bez poziomego przepełnienia.
- Kontrola wizualna autentycznych zrzutów panelu ryzyk i macierzy OWASP.
- Końcowy kontener Docker: healthy, wyłącznie `127.0.0.1:8000`. Strona i najnowszy plik JS zwracają HTTP 200, katalog udostępnia metadane OWASP. Smoke test szablon → zapis → odczyt → analiza zaliczony dla obu wariantów customer-service; wyniki Etapu 0 zachowane.

Pierwszy przebieg ujawnił konieczność aktualizacji testu struktury `/catalog` po dodaniu metadanych frameworków oraz błędne oczekiwanie pełnego pokrycia ASI02 po dodaniu jednej kontrolki. Macierz prawidłowo wskazuje częściowe pokrycie, ponieważ inne reguły tej kategorii nadal zwracają otwarte wyniki. Oba oczekiwania poprawiono i ponowne testy przeszły.

Playwright używa lokalnego Chromium i `--trace off` zgodnie z obejściem problemu Windows opisanym w Etapie 1. Pięć testów regresyjnych nadpisuje historyczne zrzuty Etapu 1; w repo zachowano pierwotne zrzuty, a nowe materiały zapisano osobno.

## Przykład

Szablon customer-service rozpoczyna z 16 otwartymi znaleziskami. Zastosowanie zgody człowieka na agencie z opcji R02 daje 12 otwartych i 4 zneutralizowane. Wyłączenie tej samej kontrolki przywraca 16 otwartych. Po ponownym włączeniu nie powstaje drugi wpis kontrolki.

![Ryzyko i podświetlone dowody](screenshots/stage-2-risks.jpg)

![Macierz OWASP](screenshots/stage-2-coverage.jpg)

![Tryb Co jeśli](screenshots/stage-2-whatif.jpg)

Etap 3 nie został rozpoczęty. Bez nowych zależności, zmian schematu projektów ani publikacji zdalnej. Praca zapisana na lokalnej gałęzi `codex/stage-2` z techniczną tożsamością autora Codex.
