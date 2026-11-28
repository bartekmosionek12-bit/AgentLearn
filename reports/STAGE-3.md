# Raport Etapu 3 — ścieżka szkoleniowa

Data: 2026-11-28. Zakończony zakres: pięć lekcji, wymagania biznesowe, ocena, omówienia i lokalny postęp. STOP przed Etapem 4.

## Lekcje i wyniki referencyjne

Każda lekcja zawiera własny szablon infrastruktury, cel obronny, wymagania, wskazówkę, omówienie i alternatywy. Kolejne zadania rozszerzają liczbę zależności i zagrożeń. Wszystkie są dostępne bez blokady kolejności.

| Lekcja | Główna zachowana funkcja | Węzły | Wysokie przed | Wysokie po | Pozostałe średnie | Kontrole biznesowe |
|---|---|---:|---:|---:|---:|---:|
| Obsługa klienta | automatyczny odczyt CRM i aktualizacja zamówień | 8 | 1 | 0 | 3 | 28 |
| Agent wewnętrzny | odczyt repozytorium i wykonywanie testów kodu | 8 | 3 | 0 | 5 | 27 |
| Finanse | automatyczny zwrot z użyciem danych finansowych | 10 | 4 | 0 | 5 | 31 |
| Delegacja | drugi agent, delegacja i dostęp delegata do zwrotu | 12 | 6 | 0 | 8 | 41 |
| Pamięć | długoterminowa pamięć, raporty, finanse i delegacja | 15 | 13 | 0 | 16 | 54 |

„Po” oznacza warianty referencyjne z `tests/test_lessons.py`. Wszystkie spełniają komplet kontroli biznesowych; nie są jedynymi akceptowanymi rozwiązaniami. Wysokie ryzyka zostały obniżone lub zneutralizowane, a nie ukryte przez usunięcie funkcji.

## Ocena i postęp

- Serwer wybiera definicję zadania z katalogu; klient przesyła wyłącznie projekt do oceny. Zaliczenie wymaga braku aktywnych wysokich ryzyk i spełnienia wszystkich warunków biznesowych.
- Zachowywane są elementy bazowe, relacje i ich zaufanie oraz pola opisujące funkcję: m.in. autonomia, pamięć, wrażliwość danych, klasa narzędzia i wymagane uprawnienia. Zmiana ID relacji jest dopuszczalna, zmiana wymaganej relacji nie.
- Ocena odrzuca pusty graf, usunięte funkcje, zmianę danych finansowych na publiczne, oznaczenie niezaufanego wejścia jako zaufanego, wyłączenie pamięci i zastąpienie operacji payment klasą read.
- Lekcje wymagają automatycznego przepływu. Dodanie aktywnej bramki zgody człowieka nie spełnia zadania, nawet jeśli silnik obniżył ryzyko. Wyłączona kontrolka pozostaje tylko deklaracją nieaktywnego zabezpieczenia.
- Dopuszczalne są alternatywy, np. rzeczywiście opisane w modelu indywidualne tożsamości z IdP zamiast kontrolki tożsamości, zmiana izolacji hosta lub pochodzenia MCP.
- UI pokazuje spełnione i niespełnione wymagania, ryzyko szczątkowe, wskazówkę, a po zaliczeniu wyjaśnienie i alternatywy. Po zmianie modelu nie pokazuje starej oceny jako bieżącej.
- SQLite zapisuje atomowo ostatni oceniony projekt, wynik, licznik prób, daty i wcześniejsze zaliczenie. Wznowienie odtwarza ostatnio oceniony projekt. Późniejsze niepowodzenie nie kasuje wcześniejszego zaliczenia tej wersji lekcji.
- Nowszy szkic można zapisać zwykłym mechanizmem projektów, otworzyć lub zaimportować i przypisać do lekcji przyciskiem „Użyj bieżącego projektu”. Zmiana wersji lekcji rozpoczyna nowy postęp; nie ma pełnego archiwum prób ani wielu profili użytkowników.

## Weryfikacja

- **73 testy pytest zaliczone**: 52 dotychczasowe i 21 nowych. Nowe przypadki obejmują pięć scenariuszy bazowych i rozwiązań, puste grafy, siedem sposobów naruszenia funkcji finansowych, pamięć i delegację, warunek łączny kontrolek na obu agentach, alternatywną tożsamość, API, wznowienie bazy, obcy Origin i zmianę wersji lekcji.
- Ruff: adr, tests, scripts — zaliczone. Pozostaje wcześniejsze ostrzeżenie deprecacyjne Starlette/AnyIO w pytest.
- **12 testów Playwright zaliczonych w 51,2 s**: wszystkie dotychczasowe testy edytora i analizy oraz trzy nowe scenariusze lekcji. Sprawdzono rozwiązanie w UI, zapis i wznowienie po odświeżeniu, utrzymanie wcześniejszego zaliczenia po porażce, odrzucenie pustego grafu przy zerze ryzyk, import bieżącego projektu, awarię oceny bez fałszywego postępu oraz widok mobilny 390 px.
- Produkcyjny build Vite lokalnie i w Dockerze: zaliczony. Bundle JS: `index-C8AM3GCC.js`. Nie dodano zależności.
- Końcowy kontener: healthy, port wyłącznie `127.0.0.1:8000`. Strona i najnowszy JS: HTTP 200. Odczyt wszystkich lekcji i analiza pięciu szablonów przez rzeczywiste HTTP: zaliczone, zgodnie z tabelą powyżej.
- Test HTTP na działającym kontenerze nie zapisał użytkownikowi zaliczeń. Testy zapisu i odczytu oceny odbyły się w osobnych bazach testowych.
- Obejście instalacji Chromium/trace na Windows pozostaje jak w Etapie 1. Oceniono wizualnie zrzuty biblioteki, zaliczenia i widoku mobilnego. Historyczne zrzuty Etapów 1–2 zachowano.
- Uzupełniono proxy Vite o `/analyze` i `/lessons`, aby lokalny tryb developerski kierował nowe operacje do API.

## Granice

Ocena sprawdza zadany model, a nie działające zabezpieczenia. Kontrolki nadal nie mają parametrów kwotowych: lekcja finansowa ocenia zachowanie automatycznego zwrotu, nie próg 200 zł. Wymagania strukturalne są celowo ograniczone do zabezpieczania zadanego grafu; całkowite przeprojektowanie architektury może wymagać nowej definicji zadania. Wszystkie treści mają status „szkic - do weryfikacji”.

Nie uruchomiono prawdziwych agentów, narzędzi ani infrastruktury z Etapu 4. Zmiany zapisano na lokalnej gałęzi `codex/stage-3`, z techniczną tożsamością autora Codex, bez publikacji zdalnej.

## Zrzuty

![Biblioteka lekcji](screenshots/stage-3-library.jpg)

![Zaliczenie lekcji](screenshots/stage-3-passed.jpg)

![Niespełnione wymagania biznesowe](screenshots/stage-3-business-checks.jpg)

![Lekcja na małym ekranie](screenshots/stage-3-mobile.jpg)
