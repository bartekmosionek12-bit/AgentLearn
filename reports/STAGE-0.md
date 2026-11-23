# Raport Etapu 0 — agent-defense-range

Data: 2026-11-23. Zakres: model, katalog, deterministyczna analiza, API, CLI i zapis lokalny. Zatrzymanie przed Etapem 1; dalsze prace wymagają akceptacji użytkownika.

## Wykonane

- FastAPI + Pydantic: 10 typów węzłów, 9 relacji, walidacja referencji i kierunków, jednoznaczne ID, obowiązkowy host agenta/MCP, tożsamości dostawcy, kontrolki na węzłach i krawędziach.
- SQLite z transakcjami, WAL i parametryzowanymi zapytaniami. JSON/YAML: import, walidacja, zapis, odczyt, konwersja; eksport ryzyk do JSON i Markdown.
- 11 reguł w YAML, 13 kontrolek, 10 opisów typów. Każdy opis ma sources i review_status; etykieta „szkic - do weryfikacji” jest widoczna w raporcie Markdown.
- Generyczny matcher podgrafów: konkretne dowody, stabilne identyfikatory, kontrolki wyłączalne, alternatywy zabezpieczeń z wymaganiami AND, rozróżnienie open/reduced/mitigated.
- Dwa szablony customer-service: bez kontrolek i z czterema kontrolkami. Fikcyjne sekrety DEMO_, domeny example.invalid; brak wykonywania narzędzi lub połączeń do usług modelowanych w grafie.
- Docker Compose: localhost, limit RAM 512 MiB, użytkownik 10001, filesystem read-only poza wolumenem i tmpfs, drop capabilities. Obraz Python przypięty także do digestu; uv.lock i produkcyjny requirements.lock z hashami.
- Dokumentacja: README, diagram Mermaid, docs/MODEL.md, docs/CONTENT.md, raporty JSON/Markdown i autentyczny zrzut API.

Repo było puste (jedynie katalog .git bez commitów). Nie było wcześniejszej wersji, którą należało zachować lub przerobić. Praca jest na lokalnej gałęzi `codex/stage-0`. Commity są podpisane techniczną tożsamością Codex, ponieważ w repo nie skonfigurowano autora; nie zmieniono globalnej konfiguracji Git i niczego nie wysłano do zdalnego repozytorium.

## Reguły i wynik porównania

Liczba znalezisk jest liczbą podgrafów dowodowych, nie liczbą różnych reguł. Przykładowo anonimowy klient i dokument RAG dają dwa niezależne niezaufane wejścia.

| ID | Warunek ryzyka | Bez kontrolek | Po czterech kontrolkach |
|---|---|---:|---|
| R01 | Wrażliwe dane + niezaufane wejście + zewnętrzna komunikacja | 2 high | 2 medium, reduced |
| R02 | Niezaufane wejście + payment/destructive/communication | 4 high | 4 mitigated — bramka zgody |
| R03 | Jawny odczyt sekretu przez agenta | 1 high | 1 mitigated — broker |
| R04 | MCP bez przypięcia lub podpisu | 1 high | 1 high, open |
| R05 | Brak tożsamości agenta | 1 high | 1 high, open |
| R06 | Wspólna tożsamość dwóch agentów | 0 | 0; dodatni przypadek w testach |
| R07 | Pamięć długoterminowa + niezaufane wejście | 2 high | 2 high, open |
| R08 | Narzędzie code_exec na MCP bez izolacji hosta | 0 | 0; dodatni przypadek w testach |
| R09 | Delegacja bez ograniczenia zakresu | 0 | 0; dodatni przypadek w testach |
| R10 | Wywołanie narzędzia bez audytu | 4 medium | 4 mitigated — audyt |
| R11 | Host agenta osiągalny z internetu + narzędzie write | 1 high | 1 high, open |

**Przed:** 16 open — 12 high i 4 medium.

**Po:** 5 open, 2 reduced, 9 mitigated. Aktywne ryzyka: **5 high i 2 medium**. Znaleziska mitigated zachowujemy jako wyjaśnienie skutku kontrolek; nie wchodzą do liczby aktywnych ryzyk.

Cztery instancje kontrolek:

1. `human_approval` na agencie support: bramka dla jego wywołań. Koszt: opóźnienie obsługi i praca operatora. Blokuje brak zgody, lecz nie gwarantuje właściwej decyzji człowieka.
2. `egress_proxy` na call-mail: ogranicza kanał wysyłki. Koszt: utrzymanie listy odbiorców. Pozostaje wyciek do dozwolonego odbiorcy, dlatego R01 tylko spada do medium.
3. `secret_broker` na payment-key: deklaruje separację poświadczenia od agenta. Koszt: broker, rotacja i obsługa jego awarii. Ta obietnica nie jest jeszcze egzekwowana przez żywy komponent.
4. `audit` na support: zewnętrzny audyt wywołań. Koszt: przechowywanie, redakcja danych i monitoring. Audyt nie zmniejsza R01/R02 ani innych ryzyk wykonania.

Pełne wyniki: [przed — Markdown](customer-service-before.md), [po — Markdown](customer-service-after.md), [przed — JSON](customer-service-before.json), [po — JSON](customer-service-after.json).

## Testy i weryfikacja uruchomienia

| Sprawdzenie | Wynik |
|---|---|
| pytest | **46 passed**; 1 ostrzeżenie deprecacji BlockingPortal w zależności Starlette/AnyIO |
| Każda reguła: przed → kontrolka → disabled | 11/11 reguł pokrytych |
| Zakres kontroli, błędne referencje, JSON/YAML, CLI, stabilność, budżet | PASS |
| Pełny przepływ API/SQLite przez TestClient | PASS |
| Ruff | All checks passed |
| docker compose config --quiet | PASS |
| Budowanie przypiętego obrazu | PASS z opcjonalnym build_ca |
| docker compose up -d --wait | PASS; healthy |
| Realny HTTP: template → PUT → GET → analyze | PASS dla obu szablonów |
| Trwałość SQLite po restarcie kontenera | PASS; oba projekty nadal dostępne |
| Publikacja portu | wyłącznie 127.0.0.1:8000 → 8000/tcp |
| Użytkownik kontenera | uid=10001, gid=10001; bez root |
| Sekret CA w uruchomionym kontenerze | nieobecny |
| Pamięć kontenera po analizie | 34.83 MiB / limit 512 MiB; pojedynczy pomiar, bez narzutu Docker/WSL2 |

Pierwszy start testów API wewnątrz sandboxa zawieszał tworzenie lokalnego socketpair przez asyncio w Windows. Testy uruchomione poza sandboxem przeszły; nie zmieniono kodu aplikacji w celu obchodzenia testów. Python lokalny 3.12.6; w obrazie 3.12.10; Docker Engine 29.9.3.

Docker Desktop początkowo nie działał. Został uruchomiony. Pierwsze budowanie wykazało brak zaufanego certyfikatu proxy TLS w obrazie. Dodano opcjonalny `compose.ca.yaml` i eksport publicznych certyfikatów już zaufanych przez Windows do ignorowanego katalogu data. BuildKit przekazuje je tylko na czas instalacji; weryfikacja TLS i hashy pakietów pozostała włączona. Nie zmieniono systemowego magazynu zaufania.

## Jak uruchomić i obejrzeć

W katalogu repo:

```powershell
docker compose up
```

API: <http://127.0.0.1:8000/docs>. Kontener pozostawiono uruchomiony do obejrzenia. Lokalny serwer Python użyty wcześniej do zrzutu ekranu został zatrzymany, aby zwolnić port dla kontenera.

Jeśli odtwarzasz obraz w tej sieci od zera:

```powershell
python scripts/export_windows_ca.py
docker compose -f compose.yaml -f compose.ca.yaml build
docker compose up
```

Analiza bez kontenerów i bez serwera:

```powershell
uv sync --locked
.\.venv\Scripts\python.exe -m adr.cli analyze templates/customer-service.yaml --format markdown
.\.venv\Scripts\python.exe -m adr.cli analyze templates/customer-service-hardened.yaml --format markdown
```

Powtórzenie testu na realnym HTTP: `python scripts/smoke_http.py` — zapisuje wyłącznie dwa projekty demonstracyjne. Przed startem lokalnego uvicorn zatrzymaj kontener poleceniem `docker compose down`, aby zwolnić port; nie dodawaj `--volumes`, jeśli chcesz zachować zapisane projekty.

## Zrzut ekranu

Autentyczny zrzut dokumentacji działającego API na localhost. To Swagger z Etapu 0, nie obiecany edytor infrastruktury z Etapu 1. Zrzut wykonano przy lokalnym uruchomieniu identycznego backendu; test kontenera wykonano osobno przez HTTP i healthcheck.

![Dokumentacja lokalnego API](screenshots/api-docs.jpg)

## Źródła i decyzje merytoryczne

Identyfikatory sprawdzono 2026-11-23 w oficjalnym [Agentic Top 10 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) oraz oficjalnej stronie [LLM Top 10 2025](https://genai.owasp.org/llm-top-10/). Wersje są jawnie przypięte; nie twierdzimy, że LLM 2025 jest najnowszą istniejącą edycją. Publikacja [wprowadzająca Agentic Top 10](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/) była dodatkowym potwierdzeniem. Próba pobrania PDF przez narzędzie web zakończyła się timeoutem, więc identyfikatory zweryfikowano ze strony HTML i wyników oficjalnej domeny.

Opisy i przyporządkowanie naszych wzorców do OWASP są autorskimi szkicami (`ai_draft`), wymagającymi weryfikacji człowieka. Nie są oficjalną oceną OWASP. MITRE ATLAS pozostawiono jako TODO w rejestrze źródeł, ponieważ mapowanie ATLAS nie było wymagane w Etapie 0; nie wpisano zgadywanych identyfikatorów.

## Czego nie wykonano i dlaczego

- **Etapy 1–6:** nie rozpoczęto — wymagany STOP po Etapie 0.
- **Playwright edytora:** brak edytora w tym etapie. Zastępuje go pełny test integracyjny API; zrzut Swagger nie jest testem E2E przyszłego UI.
- **Realne OPA/Keycloak/sejf/MCP/model:** nie uruchamiano. Kontrolki są deklaracjami, a ich egzekwowanie to osobny, późniejszy etap.
- **Pełne pokrycie OWASP i dowolnych grafów:** nie obiecano. Jawne ograniczenia R01/R03/R04/R07, brak tranzytywnej analizy sieci i parametryzacji kontroli opisano w docs/MODEL.md. Wynik nie jest dowodem bezpieczeństwa.
- **Skan zależności/CI, SBOM, podpisy obrazów:** zgodnie z planem przyszłego Etapu 5; wersje i hashe są przypięte, lecz nie oznacza to audytu podatności.
- **Zdalne repo/publikacja:** nie proszono o utworzenie zdalnego repozytorium ani publikację. Zapisano lokalne commity.

**STOP: Etap 0 do akceptacji.**
