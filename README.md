# agent-defense-range — Etap 0

Lokalne laboratorium projektowania **obrony infrastruktury agentów AI**. Agent jest obiektem w grafie. Program nie uruchamia modeli, narzędzi MCP ani scenariuszy ataku. Silnik dopasowuje wzorce z YAML do grafu i wyjaśnia ryzyka oraz wpływ deklarowanych zabezpieczeń.

Zrealizowany zakres: model, katalog, analiza, CLI, API, SQLite. **Etap 1 (edytor graficzny) czeka na akceptację.** Swagger to dokumentacja API, nie edytor infrastruktury.

## Uruchomienie w Windows / Docker Desktop (WSL2)

Wymagania: działający Docker Desktop w trybie kontenerów Linux i Docker Compose v2. W katalogu repo:

```powershell
docker compose up --build
```

Po zbudowaniu obrazu kolejne starty: `docker compose up`. API: <http://127.0.0.1:8000>, dokumentacja: <http://127.0.0.1:8000/docs>, zdrowie: <http://127.0.0.1:8000/health>.

Jeśli sieć używa proxy TLS i budowanie zgłasza `CERTIFICATE_VERIFY_FAILED`, można przekazać już zaufane publiczne certyfikaty Windows jako sekret BuildKit (bez wyłączania weryfikacji TLS i bez umieszczania certyfikatów w obrazie):

```powershell
python scripts/export_windows_ca.py
docker compose -f compose.yaml -f compose.ca.yaml build
docker compose up
```

Eksport jest lokalnym plikiem w ignorowanym `data/`; nie zawiera kluczy prywatnych. Alternatywnie ustaw `ADR_BUILD_CA` na zatwierdzony przez administratora plik PEM. Bazowy obraz jest przypięty do wersji i digestu SHA-256.

Port hosta jest publikowany **wyłącznie na 127.0.0.1:8000**. `0.0.0.0` w poleceniu Compose dotyczy wyłącznie przestrzeni sieciowej kontenera, aby przekierowanie portu działało. Nie ma publikacji na interfejsach LAN ani trybu host networking. Lokalny Python domyślnie używa wyłącznie 127.0.0.1. Nie zmieniaj mapowania na `8000:8000`.

Jeden kontener, limit 512 MiB RAM, 1 CPU, użytkownik bez uprawnień root, tylko katalog danych zapisywalny, bez capabilities. Limit 512 MiB dotyczy kontenera; narzut WSL2/Docker Desktop jest osobny i zależy od ustawień hosta. Planowany cały stos mieści się w budżecie ok. 4 GB; nie jest to pomiar na tym komputerze. SQLite pozostaje w nazwanym wolumenie `projects`. Zatrzymanie bez kasowania danych: `docker compose down`.

## Uruchomienie lokalne i analiza bez serwera

Python 3.12 oraz uv; wersje bibliotek i zależności pośrednich są w `uv.lock`, produkcyjny eksport z hashami w `requirements.lock`.

```powershell
uv sync --locked
.\.venv\Scripts\python.exe -m adr.cli validate templates/customer-service.yaml
.\.venv\Scripts\python.exe -m adr.cli analyze templates/customer-service.yaml --format markdown
.\.venv\Scripts\python.exe -m adr.cli analyze templates/customer-service-hardened.yaml --output data/report.json
.\.venv\Scripts\python.exe -m uvicorn adr.api:app --host 127.0.0.1 --port 8000
```

CLI `convert` obsługuje zapis projektu jako JSON/YAML:

```powershell
.\.venv\Scripts\python.exe -m adr.cli convert templates/customer-service.yaml --format json --output data/project.json
```

SQLite wybrałem zamiast Postgresa: aplikacja jest lokalna, projekty są niewielkimi dokumentami, a dodatkowy serwer nie wnosi wartości w Etapie 0. Zapis jest transakcyjny, zapytania parametryzowane, tryb WAL umożliwia równoczesny odczyt. API zapisuje cały projekt jako dokument z wersją schematu. Ścieżkę można zmienić przez zmienną środowiskową `ADR_DB`. Plik `.env.example` dokumentuje ustawienie; aplikacja nie ładuje `.env` automatycznie. Nigdy nie wkładaj prawdziwych sekretów do projektów, także do etykiet lub opisów. Pole sekretu dopuszcza tylko `DEMO_…`; to walidacja formatu, nie skaner poufności dowolnego tekstu.

## API — główny przepływ

```powershell
$project = Invoke-RestMethod http://127.0.0.1:8000/templates/customer-service
$json = $project | ConvertTo-Json -Depth 30
Invoke-RestMethod -Method Put -Uri http://127.0.0.1:8000/projects/customer-service -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json))
Invoke-RestMethod http://127.0.0.1:8000/projects/customer-service
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/analyze -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json))
```

| Metoda i ścieżka | Wynik |
|---|---|
| `GET /health` | stan procesu |
| `GET /schema` | pełny JSON Schema projektu |
| `GET /catalog` | ryzyka, kontrolki, typy węzłów z opisami |
| `GET /templates/{name}` | `customer-service` lub `customer-service-hardened` |
| `PUT /projects/{id}` | tworzy lub zastępuje projekt JSON/YAML; ID musi zgadzać się z treścią |
| `GET /projects` | identyfikatory i nazwy zapisanych projektów |
| `GET /projects/{id}?format=yaml` | eksport projektu; domyślnie JSON |
| `POST /analyze?format=markdown` | analiza przesłanego JSON/YAML; domyślnie raport JSON; bez zapisu |

Przesyłanie projektu przez API jest ograniczone do 1 MiB; graf do 100 węzłów i 300 krawędzi. Nie ma logowania użytkowników: granicą jest lokalny komputer. Middleware odrzuca obce nagłówki Origin, cross-site oraz nieznany Host. To nie zastępuje autoryzacji w przyszłym wdrożeniu wieloużytkownikowym. Dokumentacja Swagger pobiera zasoby z CDN; sama analiza i API nie wymagają połączenia z internetem. Bez sieci użyj CLI lub `/openapi.json`.

## Architektura

```mermaid
flowchart LR
    File[Projekt JSON lub YAML] --> Validation[Pydantic i walidacja grafu]
    CLI[CLI] --> Validation
    HTTP[FastAPI na loopback] --> Validation
    Validation --> Engine[Deterministyczny matcher grafu]
    Catalog[Katalog YAML: wzorce i treści] --> Engine
    Engine --> Report[JSON i Markdown: dowody i kontrolki]
    HTTP <--> SQLite[(SQLite: projekty)]
```

Model: [docs/MODEL.md](docs/MODEL.md). Rozszerzanie katalogu bez kodowania: [docs/CONTENT.md](docs/CONTENT.md). Raport etapu i ograniczenia: [reports/STAGE-0.md](reports/STAGE-0.md).

## Testy

```powershell
uv sync --locked
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check adr tests
docker compose config --quiet
```

Testy obejmują każdą regułę przed i po zabezpieczeniu, wyłączanie kontrolek, zakres ich działania, walidację grafu, stabilność wyniku, JSON/YAML, CLI i pełny przepływ API ze SQLite w katalogu tymczasowym. Testy Playwright edytora należą do Etapu 1 — na tym etapie edytor nie istnieje.

## Treści i źródła

Wszystkie opisy mają `sources` i `review_status: ai_draft`; raport Markdown pokazuje etykietę **szkic - do weryfikacji**. Późniejszy UI musi zachować tę etykietę. Mapowania są autorskimi propozycjami, a nie oficjalnymi mapowaniami OWASP ani oceną zgodności. Przypięto edycje [Agentic 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) oraz [LLM 2025](https://genai.owasp.org/llm-top-10/). Rejestr źródeł: `content/frameworks.yaml`. Nie dodano niezweryfikowanych identyfikatorów MITRE ATLAS.
