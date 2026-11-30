# Etap 8 — policy packs i Checkov

Data: 2026-11-30. Status treści: `ai_draft`, szkic do weryfikacji. Etap zakończony lokalnie; STOP przed etapem 9.

## Zrobione

- Packi YAML: baseline z pięcioma kontrolkami oraz OWASP Agentic 2026 z ASI01–ASI10 z istniejącego rejestru. ASI08–ASI10 pozostają ręczne, bo brak odpowiadających im reguł automatycznych. NIST AI RMF, ISO 42001 i EU AI Act to wyłącznie puste szkielety.
- Ocena kilku packów istniejącym silnikiem, statusy spełnione/niespełnione/ręczne, ryzyko szczątkowe, źródła, poziomy egzekwowania i instrukcje poprawek. Macierz OWASP × packi, podświetlanie grafu oraz podgląd eksportu IAM z etapu 7. Zmiana modelu ukrywa nieaktualne wyniki. Brak wdrażania zmian.
- Checkov jako opcjonalna kontrola potoku, przypięty tagiem i digestem. Osobny CLI skanuje plan w ograniczonym kontenerze bez sieci. Import raportu do grafu wymaga zgodnego hash planu i mapuje wyniki po adresach Terraform, także na krawędziach IAM.
- API jedynie ocenia dane: limit 1 MiB, 100 węzłów/300 krawędzi, bez uruchamiania procesów i dostępu do GCP. Normalizacja raportu usuwa fragmenty kodu i wartości; zapisuje wyłącznie identyfikatory, statusy, adresy i metadane.

## Uruchomienie

```powershell
docker compose up --build -d --wait
.\.venv\Scripts\python.exe -m scripts.checkov_scan tests/fixtures/terraform/TEST_gcp_plan.json --output data/TEST_checkov.json
```

Obraz Checkov należy pobrać wcześniej według `pipeline/tools.json`. Dla tej celowo niezabezpieczonej próbki CLI zwraca 1 z powodu znalezisk. W aplikacji na `http://127.0.0.1:8000` zaimportuj tę samą próbkę planu, wybierz **Ryzyka → Packi**, załaduj raport i zastosuj wybrane packi. Szczegóły: [PACKS.md](../docs/PACKS.md), [PIPELINE.md](../docs/PIPELINE.md).

## Dowody i testy

- Pytest: **203 passed**, z `ADR_TF_VALIDATE=1` i `ADR_CHECKOV_TEST=1`; rzeczywiste kontenery walidacji Terraform i skanu Checkov bez sieci. Jedno ostrzeżenie deprecacji Starlette/AnyIO.
- Ruff dla `adr scripts tests`: zaliczony. Produkcyjny build Vite i Docker Compose: zaliczone, kontener healthy.
- Playwright: pełny zestaw 24 scenariuszy, w tym packi, macierz, podświetlanie, eksport IAM i odrzucenie raportu innego planu. Pierwszy przebieg: 23/24; starszy test miał niejednoznaczny selektor dwóch zapisanych projektów o tej samej nazwie. Test wybiera teraz ID faktycznie zapisanego projektu. Wynik ponownego przebiegu odnotowano po zakończeniu poniżej.
- Każda z 15 kontrolek ma test konfiguracji przed/po; dla trzech bez automatycznej reguły obie konfiguracje muszą pozostać ręczne. Dodatkowo: zakres pustego grafu, ryzyko obniżone, schematy i limity, brak procesów/sieci, unmapped, błędne i niepełne raporty, opcjonalna bramka Checkov.
- Rzeczywisty Checkov: **20 kontroli, 10 passed, 10 failed, 0 skipped; wszystkie odwzorowane w grafie**. [Raport skanera](stage-8-checkov.json), [ocena obu packów](stage-8-packs.json). Baseline: 4 niespełnione/1 spełniona; Agentic: 4 niespełnione/3 spełnione/3 ręczne.
- Zrzuty obejrzane: [packi](screenshots/stage-8-packs.jpg), [macierz](screenshots/stage-8-matrix.jpg), [Checkov](screenshots/stage-8-checkov.jpg).

## Zmiany istniejącego kodu

API otrzymało dwa endpointy, panel analizy zakładkę Packi i obsługę podświetlania ścieżek. Dashboard/bramka potoku obsługują opcjonalny szósty skaner; workflow przekazuje fikcyjny plan. Nie zmieniano silnika ryzyka ani modelu grafu. Dwie istniejące próbki planu uzupełniono o natywne pola `resource_changes` (m.in. before/after/type/provider), których Checkov wymaga; wartości zasobów pozostały fikcyjne. Próbki mają LF, ponieważ hash dotyczy tekstu planu, łącznie z końcami linii. Test zapisanych projektów przestał zakładać unikalność nazwy.

## Ograniczenia i świadomie odłożone prace

Wynik oznacza pokrycie kontrolek technicznych, **nie certyfikację ani ocenę zgodności prawnej**. Spełnienie w modelu nie dowodzi egzekwowania w działającej chmurze. Wspólne reguły packów nie są niezależnymi dowodami. Przesłany raport Checkov jest niezaufaną deklaracją, bez weryfikacji podpisu; hash nie uwierzytelnia skanera.

Nie tworzono własnego katalogu CIS ani nie deklarujemy pełnego pokrycia CIS Google Cloud. Zapisane identyfikatory to kontrole Checkov. Obraz `bridgecrew/checkov:3.2.495@sha256:4c2c3b67f09867ef2843a03d8ba82adf712eb93ea3584c1708c24ed584f6da17` zgłasza wewnętrznie wersję **3.2.494**; raport zachowuje obie informacje.

Nie wywołujemy `live_runtime/policy.rego`: ocenia pojedyncze akcje runtime, a packi statyczny graf. Reużycie istniejącego matchera zachowuje jego dowody i semantykę ryzyka szczątkowego. Pack LLM i treści NIST/ISO/EU wymagają osobnego etapu/przeglądu. Nie dodano identyfikatorów ATLAS.

Nie powtarzano pełnego potoku Trivy/Syft/Gitleaks/cosign/SafeLoadAI ani nie uruchamiano zmienionego workflow na GitHub. Testy nie oznaczają zaliczenia bramki bezpieczeństwa całych obrazów; wcześniejsze znaleziska pozostają osobnym wynikiem. Sprawdzono rzeczywisty samodzielny skan Checkov i integrację bramki testami. Nie rozpoczęto OTel, CAI ani wykrywania dryfu.

Ponowny pełny przebieg Playwright: **24 passed (1.6m)**. Endpoint `/packs` przebudowanej aplikacji zwrócił pięć definicji (dwa packi i trzy szkielety). Historyczne zrzuty wcześniejszych etapów przywrócono po testach; nowe zrzuty etapu 8 zachowano.

Źródła i instrukcje: [PACKS.md](../docs/PACKS.md), pliki `content/packs/*.yaml`, rejestr `content/frameworks.yaml`.
