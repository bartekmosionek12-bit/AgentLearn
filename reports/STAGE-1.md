# Raport Etapu 1 — edytor infrastruktury

Zakończenie: 2026-11-28. Zakres: graficzny edytor projektu. STOP przed Etapem 2, zgodnie z podziałem prac w wymaganiach użytkownika.

## Wykonane

- React 19.1.1 i React Flow 12.8.4: paleta 10 typów, przeciąganie i dodawanie kliknięciem, łączenie uchwytami lub formularzem, przesuwanie, zoom i minimapa.
- Panel atrybutów węzła i relacji oparty na schemacie API. Wybór hosta agenta/MCP, ograniczenia kierunków relacji, walidacja projektu z komunikatami błędów.
- Przypinanie i odpinanie kontrolek do węzłów oraz krawędzi. Przycisk „Dlaczego” pokazuje opis, kompromisy, źródła i status szkicu.
- Zapis i ponowne wczytanie z SQLite, biblioteka szablonów, import JSON/YAML, eksport JSON, cofanie zmian, ostrzeżenia przed utratą zmian i nadpisaniem istniejącego projektu.
- Układ węzłów zapisany w opcjonalnym polu `layout`; stare projekty bez układu nadal działają. Układ nie zmienia analizy ryzyka.
- Katalog dziewięciu relacji i domyślne atrybuty typów w YAML. Endpoint `/validate` sprawdza projekt bez zapisywania go.
- Jeden kontener serwuje API i zbudowany frontend. Node jest używany wyłącznie przy budowaniu. Wersje zależności oraz obrazy bazowe są przypięte.

## Weryfikacja

Testy implementacji wykonano 2026-11-23; wdrożenie końcowego kodu i test HTTP powtórzono 2026-11-28.

| Sprawdzenie | Wynik |
|---|---|
| pytest | 52 testy zaliczone; ostrzeżenie deprecacyjne Starlette/AnyIO |
| Ruff: adr, tests, scripts | zaliczone |
| Produkcyjny build Vite | zaliczony lokalnie i w Dockerze |
| Playwright / Chromium | 5 scenariuszy zaliczonych, 22 s |
| npm audit (2026-11-23) | 0 zgłoszonych podatności w tym sprawdzeniu |
| Docker Compose | kontener healthy, port wyłącznie 127.0.0.1:8000 |
| HTTP strony i najnowszego JS | oba 200, bundle `index-BPBbCUpG.js` |
| HTTP: szablon → zapis → odczyt → analiza | zaliczone dla obu wersji customer-service |
| Pamięć kontenera po smoke teście | 49,73 MiB / limit 512 MiB; pomiar chwilowy |

Scenariusze Playwright obejmują budowę od zera, kontrolki węzła i krawędzi, zapis i odczyt wraz z układem; szablon i objaśnienia kontrolek; eksport/import JSON; przeciąganie i łączenie uchwytów z odrzuceniem niewłaściwego typu relacji; import YAML, usuwanie i cofanie oraz zachowanie projektu przy błędnym imporcie; widok mobilny bez poziomego przewijania strony.

W środowisku Windows instalator Playwright zawieszał się podczas rozpakowywania Chromium, a zapis trace podczas tworzenia ZIP. Pobrane oficjalne archiwum Chromium 1193 sprawdzono i rozpakowano lokalnie. Testy uruchomiono z `PLAYWRIGHT_CHROMIUM_EXECUTABLE` wskazującym `data/chromium-test/chrome-win/chrome.exe` i `npm run test:e2e -- --trace off`. Te pliki robocze nie są częścią repozytorium. Standardową instalację i uruchomienie opisuje README.

Smoke test zachował wyniki Etapu 0: szablon bez zabezpieczeń ma 16 otwartych znalezisk (12 wysokich, 4 średnie), wariant z czterema kontrolkami ma 9 zneutralizowanych, 2 obniżone i 5 otwartych. Nie ma jeszcze panelu analizy w UI.

## Zrzuty z testowanej aplikacji

![Szablon customer-service w edytorze](screenshots/stage-1-customer-service.jpg)

![Projekt zbudowany od zera](screenshots/stage-1-built-project.jpg)

![Objaśnienie kontrolki](screenshots/stage-1-control-explanation.jpg)

![Widok mobilny](screenshots/stage-1-mobile.jpg)

## Granice tego etapu

Niepoprawny szkic można edytować, ale zapis wymaga poprawnej walidacji. Nie ma automatycznego zapisu ani współpracy wielu użytkowników. Zapisywane są pozycje węzłów, nie ustawienie kamery. Projekty i dane pozostają lokalne; modelowanie nie uruchamia prawdziwych agentów ani narzędzi.

Analiza po każdej zmianie, panel ryzyk z podświetlaniem ścieżek, tryb „co jeśli” i macierz OWASP należą do Etapu 2. Lekcje, uruchamianie infrastruktury oraz potok bezpieczeństwa pozostają poza tym etapem. Treści edukacyjne mają status szkicu do weryfikacji.

Praca zapisana na lokalnej gałęzi `codex/stage-1`, z techniczną tożsamością autora Codex. Bez publikacji i wysyłania do zdalnego repozytorium.
