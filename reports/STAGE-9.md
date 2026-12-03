# Etap 9 — import śladów OpenTelemetry

Zakończenie weryfikacji: 2026-12-03. Treści: `ai_draft`, szkic do weryfikacji. STOP przed etapem 10.

## Zrobione

- Offline importer OTLP JSON i endpoint `POST /otel/import`, bez kolektora, procesów, połączeń z chmurą ani zapisu surowego wejścia.
- Rodzice i dzieci między usługami według trace/span ID, obsługa zapisanego `traceparent` W3C v00, wykrywanie brakujących rodziców i niespójnego kontekstu. Duplikaty i cykle są odrzucane.
- Mapowanie agentów, narzędzi, zasobów i tożsamości na istniejący graf. Atrybuty GenAI sprawdzone w źródłach OTel i ADK; dodatkowe `adr.*` są jawnie własnym kontraktem. Nieznane atrybuty zachowywane po redakcji, niezmapowane operacje widoczne jako unmapped.
- Liczniki `observed` na istniejących relacjach, oznaczenie `OTel ×N`, lista uprawnień bez obserwacji z przejściem do przeglądu IAM etapu 7. Brak automatycznego dodawania lub usuwania uprawnień.
- Ostrzeżenia o niezadeklarowanych próbach, oś czasu i odtwarzanie span po spanie, podświetlanie ścieżek. Wzorzec niezaufane wejście → późniejsze narzędzie wskazuje kandydata przejęcia sterowania oraz istniejące R01/R02 i kontrolki do przeglądu.
- Deterministyczne porównanie fikcyjnego kanarka z wyniku odczytu i argumentów późniejszego narzędzia. Raport odróżnia przepływ wartości w śladzie od potwierdzenia wysłania danych.
- Redakcja zawsze włączona oraz tryb bez treści. Testy obejmują wartości w atrybutach zasobów/spanów, zdarzeniach, cytowanym JSON, nazwy tokenów, nieodbicie błędnego wejścia w API/UI i brak treści w zapisanym projekcie.
- Symulator emituje plik OTLP bez nowej zależności SDK. Zachowano rzeczywisty fikcyjny ślad z lokalnego przebiegu.

## Uruchomienie

```powershell
docker compose up --build -d --wait
```

Otwórz `http://127.0.0.1:8000`, wczytaj `tests/fixtures/otel/TEST_project.json`, następnie **Ryzyka → Ślady OTel** i `TEST_poisoned_readme.json`. **Zastosuj obserwacje do grafu** ustawia agregaty; zapis projektu utrwala jedynie liczniki i zakres czasu. Instrukcja wszystkich pól, API i symulatora: [OTEL.md](../docs/OTEL.md).

Próbki: `TEST_multiagent.json` (orchestrator → agent plików → MCP → agent wyszukiwania → A2A, zasób/tożsamość i unmapped), `TEST_poisoned_readme.json` (neutralna instrukcja szkoleniowa z kanarkiem), `TEST_broken.json` (brak i sprzeczność kontekstu), `TEST_simulator.otlp.json` (rzeczywisty symulator).

## Testy i dowody

- **214 testów Python zaliczonych**, w tym 11 nowych testów OTel oraz rzeczywista walidacja Terraform i skan Checkov przy `ADR_TF_VALIDATE=1`, `ADR_CHECKOV_TEST=1`. Jedno istniejące ostrzeżenie deprecacji Starlette/AnyIO.
- Ruff (`adr scripts tests live_runtime`) i `git diff --check`: zaliczone. Produkcyjny build Vite: zaliczony.
- Pełny przebieg Playwright: 25/26. Jedyny błąd to `ECONNREFUSED` na porcie 8010 wyłączonego laboratorium po wznowieniu sesji. Laboratorium uruchomiono ponownie; test runtime i oba scenariusze OTel powtórzono osobno. Wynik końcowy zapisano poniżej.
- Symulator lokalnego laboratorium: **31/31** sprawdzeń zaliczonych, ponowione również 2026-12-03. Zapisany ślad zawiera **16 spanów i 4 odwzorowane relacje narzędziowe**; korzeń symulatora pozostaje jawnie unmapped, bo nie jest zasobem modelu.
- Próbka README: 3 spany, 1 ślad, 1 obserwowana krawędź; trzy znaleziska: użycie niezadeklarowane, kandydat przejęcia sterowania, przepływ kanarka. Próba wysyłki ma status `error`. [Zredagowany raport](stage-9-otel.json).
- Obejrzane zrzuty: [dowody i ścieżka](screenshots/stage-9-evidence.jpg), [oś czasu](screenshots/stage-9-timeline.jpg). Historyczne zrzuty wcześniejszych etapów przywrócono po testach.

## Minimalne zmiany dotychczasowych elementów

Model pozostaje w wersji 1.1: wykorzystano istniejące `Edge.observed`, bez zmian walidacji deklarowanych uprawnień. `provenance` i metadane importu Terraform pozostają źródłem deklaracji; osobny raport OTel zawiera źródło i hash śladu. Silnik ryzyka nie został zmieniony. API otrzymało jeden endpoint, panel analizy nową zakładkę, etykiety krawędzi pokazują liczniki. Eksport laboratorium pakuje dodatkowy moduł biblioteki standardowej; Dockerfile używa dotychczasowego przypiętego obrazu Pythona. Symulator mierzy próby istniejących scenariuszy, bez zapisywania tokenów lub argumentów.

## Granice i niewykonane elementy

Ślady są niezaufanym wejściem, nie atestacją. Liczniki obejmują także odmowy i mogą uwzględniać podwójną instrumentację klienta/serwera. Brak spanu może wynikać z samplingu, krótkiego okna lub braku instrumentacji, więc nie dowodzi zbędnej roli. Przejście do etapu 7 nie generuje destrukcyjnego Terraform ani automatycznego odebrania uprawnień.

Detekcja przejęcia sterowania jest heurystyką kolejności w powiązanym kontekście. Nie dowodzi przyczynowości, intencji ani skuteczności konkretnej kontrolki. Kanarek potwierdza zgodność wartości w śladzie, nie rzeczywisty transfer. Redakcja wzorcowa nie gwarantuje usunięcia dowolnego sekretu; tryb bez treści ogranicza ekspozycję.

Nie dodano opcjonalnego Jaeger: utrzymujemy jeden zweryfikowany kontrakt OTLP. Nie uruchomiono kolektora na żywo — wymaga osobnej zgody. Symulator eksportuje spany po stronie klienta; nie przedstawiamy ich jako pełnego rozproszonego tracingu gateway/OPA/MCP. Nie dodano połączeń z GCP, CAI, wykrywania dryfu ani etapu 10. Nie uruchamiano pełnego potoku skanowania obrazów i nie deklarujemy zaliczenia jego bramki bezpieczeństwa.

Końcowe powtórzenie Playwright: **3/3 zaliczone** (runtime i dwa OTel). Łącznie wszystkie 26 scenariuszy mają wynik pozytywny po uruchomieniu wymaganego laboratorium. Produkcyjny Docker Compose zbudowany, kontener aplikacji `healthy`.

Źródła i ograniczenia konwencji: [OTEL.md](../docs/OTEL.md), `content/otel.yaml`. Implementację rozpoczęto 2026-11-30; przerwa w testach wynikała z limitu automatycznej weryfikacji uprawnień, a nie z wyniku testów.
