# agent-defense-range — Etapy 0–10 i import Terraforma

Lokalne laboratorium projektowania **obrony infrastruktury agentów AI**. Agent jest obiektem w grafie. Podstawowy edytor nie uruchamia modeli ani narzędzi. Opcjonalny eksport Etapu 4 uruchamia rzeczywiste komponenty autoryzacji oraz lokalne atrapy narzędzi. Silnik dopasowuje wzorce z YAML do grafu i wyjaśnia ryzyka oraz wpływ deklarowanych zabezpieczeń.

Zrealizowany zakres: model, katalog, analiza, CLI, API, SQLite i **edytor infrastruktury React + React Flow z analizą na żywo i pięcioma lekcjami**. Etap 3 dodaje cele obronne, ocenę wymagań biznesowych, omówienie rozwiązania i lokalny postęp. Etap 4 dodaje eksport Compose, Keycloak, OPA, OpenBao, proxy i symulator kontraktu akcji. Etap 5 dodaje skanowanie, SBOM, podpisy i dashboard potoku. Raport: [reports/STAGE-5.md](reports/STAGE-5.md).

## Uruchomienie w Windows / Docker Desktop (WSL2)

Wymagania: działający Docker Desktop w trybie kontenerów Linux i Docker Compose v2. W katalogu repo:

```powershell
docker compose up --build
```

Po zbudowaniu obrazu kolejne starty: `docker compose up`. Edytor: <http://127.0.0.1:8000>, dokumentacja API: <http://127.0.0.1:8000/docs>, zdrowie: <http://127.0.0.1:8000/health>. Frontend jest budowany w osobnym etapie Docker; uruchomiony kontener zawiera wyłącznie Python i statyczne zasoby, bez serwera Node i bez dodatkowych portów.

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

Dla lokalnego edytora (poza Dockerem) potrzebny jest także Node ≥22.12 i npm. Przed startem uvicorn zbuduj frontend:

```powershell
cd frontend
npm ci
npm run build
cd ..
```

CLI nie wymaga Node ani zbudowanego frontendu. Po zmianach w JSX/CSS ponów `npm run build`; opcjonalnie `npm run dev` uruchamia Vite na 127.0.0.1:5173, z proxy do API na 127.0.0.1:8000. Tryb Docker serwuje wszystko z jednego originu. Przypięte wersje frontendu i zależności pośrednich zapisano w `frontend/package-lock.json`.

## Korzystanie z edytora

1. Kliknij element w palecie lub przeciągnij go na planszę. Możesz też wczytać szablon customer-service.
2. W panelu właściwości ustaw atrybuty. Compute wymaga strefy, tool wymaga MCP, a agent i MCP wymagają hosta (`Uruchomiony na`).
3. Wybierz relację pod planszą. Przeciągnij prawy uchwyt źródła do lewego uchwytu celu lub użyj formularza `Połącz węzły`. Strzałka `Przyjmuje wejście od` prowadzi od agenta do źródła treści.
4. Zaznacz węzeł lub krawędź i przypnij kontrolkę. `Dlaczego` pokazuje opis, chronioną ścieżkę, kompromisy, źródła i status szkicu.
5. `Sprawdź graf` weryfikuje model; `Zapisz projekt` zapisuje go wraz z pozycjami w SQLite. Błędy walidacji nie usuwają edytowanego szkicu.
6. `Otwórz` wczytuje zapisany projekt. Import przyjmuje JSON/YAML; eksport daje zwalidowany JSON. `Cofnij` odtwarza do 25 ostatnich zmian.

Zmiany pozostają w pamięci strony do zapisu. Edytor ostrzega przed zastąpieniem niezapisanego projektu i przed nadpisaniem istniejącego ID; nie ma autosave ani synchronizacji między kartami. Usunięcie węzła usuwa jego krawędzie i kontrolki; pozostałe referencje wymagające poprawienia ujawni walidacja. Nie używaj rzeczywistych sekretów ani danych osobowych.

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
| `POST /validate` | waliduje JSON/YAML bez zapisu; zwraca projekt lub lokalizacje błędów |
| `POST /live/plan` | manifest profilu wykonawczego dla projektu |
| `POST /live/export` | ZIP Compose i atrap; bez uruchamiania Dockera |
| `GET /catalog` | ryzyka, kontrolki, typy węzłów z opisami |
| `GET /templates/{name}` | `blank`, `customer-service`, `customer-service-hardened` lub `live-demo` |
| `PUT /projects/{id}` | tworzy lub zastępuje projekt JSON/YAML; ID musi zgadzać się z treścią |
| `GET /projects` | identyfikatory i nazwy zapisanych projektów |
| `GET /projects/{id}?format=yaml` | eksport projektu; domyślnie JSON |
| `POST /analyze?format=markdown` | analiza przesłanego JSON/YAML; domyślnie raport JSON; bez zapisu |
| `GET /lessons` | katalog lekcji i podsumowanie lokalnego postępu |
| `GET /lessons/{id}` | lekcja, szablon i ostatnia oceniona próba |
| `POST /lessons/{id}/evaluate` | ocena przesłanego projektu i zapis próby oraz postępu |

Przesyłanie projektu przez API jest ograniczone do 1 MiB; graf do 100 węzłów i 300 krawędzi. Nie ma logowania użytkowników: granicą jest lokalny komputer. Middleware odrzuca obce nagłówki Origin, cross-site oraz nieznany Host. To nie zastępuje autoryzacji w przyszłym wdrożeniu wieloużytkownikowym. Dokumentacja Swagger pobiera zasoby z CDN; sama analiza i API nie wymagają połączenia z internetem. Bez sieci użyj CLI lub `/openapi.json`.

## Architektura

```mermaid
flowchart LR
    File[Projekt JSON lub YAML] --> Validation[Pydantic i walidacja grafu]
    CLI[CLI] --> Validation
    UI[React i React Flow] --> HTTP[FastAPI na loopback]
    HTTP --> Validation
    Validation --> Engine[Deterministyczny matcher grafu]
    Catalog[Katalog YAML: wzorce i treści] --> Engine
    Engine --> Report[JSON i Markdown: dowody i kontrolki]
    HTTP <--> SQLite[(SQLite: projekty)]
    Pipeline[CLI lub CI: Trivy, Syft, Gitleaks, SafeLoadAI] --> Evidence[SBOM i wyniki skanów]
    Evidence --> Signing[cosign: manifest DEMO]
    Signing --> Dashboard[Raport lokalny read-only]
    Dashboard --> HTTP
```

Model: [docs/MODEL.md](docs/MODEL.md). Rozszerzanie katalogu bez kodowania: [docs/CONTENT.md](docs/CONTENT.md). Raporty: [Etap 0](reports/STAGE-0.md), [Etap 1](reports/STAGE-1.md), [Etap 2](reports/STAGE-2.md), [Etap 3](reports/STAGE-3.md), [Etap 4](reports/STAGE-4.md), [Etap 5](reports/STAGE-5.md).

## Tryb wykonania

Wybierz **Otwórz → Laboratorium wykonania → Tryb na żywo**. Pobierz i rozpakuj ZIP, następnie uruchom w nim `docker compose up --build -d --wait` oraz `docker compose --profile tools run --rm simulator`. Podgląd decyzji: <http://127.0.0.1:8010/>. [Instrukcja, architektura i ograniczenia profilu](docs/LIVE.md).

## Ścieżka szkoleniowa

Kliknij **Lekcje** w nagłówku. Kolejność: obsługa klienta, agent z dostępem do kodu, finanse, delegacja dwóch agentów, pamięć długoterminowa. Wszystkie lekcje są dostępne bez blokad; zalecana kolejność odpowiada rosnącej trudności.

„Rozpocznij” wczytuje szablon. W panelu **Lekcja** znajdziesz cel i wymagania. Korzystaj z panelu ryzyk oraz edytora, a następnie wybierz **Oceń rozwiązanie**. Zaliczenie wymaga zera aktywnych ryzyk wysokich i spełnienia wszystkich wymagań biznesowych. Usunięcie funkcji, zmiana klasy danych lub wejścia na zaufane nie stanowi rozwiązania. W tych lekcjach przepływ ma być automatyczny, więc aktywna zgoda człowieka narusza wymaganie.

Ocena zapisuje ostatni oceniony projekt, wynik, liczbę prób i informację o wcześniejszym zaliczeniu w SQLite. **Wznów** przywraca ostatnią ocenioną próbę. Nowy nieoceniony szkic zapisuj przez **Zapisz projekt**; po jego otwarciu lub imporcie wybierz w katalogu lekcji **Użyj bieżącego projektu**. Rozpoczęcie od szablonu nie kasuje zaliczenia. Późniejsza nieudana próba też go nie kasuje, ale bieżąca ocena jasno wskazuje niepowodzenie. Zmiana modelu ukrywa nieaktualną ocenę do ponownego sprawdzenia.

Ocena prezentuje ryzyko szczątkowe, niespełnione warunki i wskazówkę; po zaliczeniu także wyjaśnienie i alternatywy. Model nie sprawdza kwot, rzeczywistej dostępności usługi ani wykonania polityk. Lekcja finansowa dotyczy zachowania automatycznego zwrotu, nie egzekwowania progu 200 zł.

## Analiza na żywo

Otwórz zakładkę **Ryzyka** w prawym panelu. Analiza rusza po 300 ms bez zmian modelu; samo przesuwanie węzłów nie wymaga przeliczania. Niepoprawny graf lub błąd API ukrywa poprzedni wynik. Można ponowić nieudaną analizę.

Kliknięcie znaleziska podświetla jego węzły i relacje oraz pokazuje opis, ograniczenia, źródła i mapowania OWASP. „Zastosuj opcję” przypina lub włącza wszystkie wymagane kontrolki danej opcji, bez tworzenia duplikatów. Opcje są alternatywami; warunki wewnątrz jednej opcji muszą być spełnione łącznie.

**Co jeśli** pozwala wyłączyć i ponownie włączyć każdą przypiętą kontrolkę. Zmienia model bez usuwania kontrolki; stan utrwala „Zapisz projekt”. Przełączniki są również we właściwościach elementów.

Macierz **OWASP** obejmuje przypięte edycje Agentic 2026 i LLM 2025. „Pokryte” oznacza neutralizację wszystkich znalezionych ryzyk danej kategorii, „Częściowo” — obniżenie lub neutralizację części, „Brak” — wszystkie otwarte. „Nie oceniono” oznacza brak dopasowanych znalezisk. To pokrycie wyników modelu, nie certyfikacja ani pełna ocena kategorii OWASP. Kolumny liczbowe pokazują liczbę reguł w katalogu i znalezisk w projekcie.

## Testy

```powershell
uv sync --locked
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check adr tests
docker compose config --quiet
```

Testy obejmują każdą regułę przed i po zabezpieczeniu, wyłączanie kontrolek, zakres ich działania, walidację grafu i układu, stabilność wyniku, JSON/YAML, CLI i pełny przepływ API ze SQLite w katalogu tymczasowym.

Testy edytora (Chromium/Playwright):

```powershell
cd frontend
npm ci
npm run build
npx playwright install chromium
npm run test:e2e
```

Playwright sam uruchamia osobne API na `127.0.0.1:8011` i korzysta z `data/playwright.sqlite3`, nie z bazy używanej przez Docker. Nie uruchamiaj własnego serwera na tym porcie. Można wskazać istniejące zgodne Chromium przez `PLAYWRIGHT_CHROMIUM_EXECUTABLE`. Raport HTML jest w ignorowanym `frontend/playwright-report/`; zrzuty scenariuszy w `reports/screenshots/`.

Jeśli na Windows zapis archiwum śladu zawiesza proces, uruchom `npm run test:e2e -- --trace off`. Weryfikacja Etapu 1 korzystała z tej opcji; szczegóły środowiska są w raporcie etapu.

## Potok CI (Etap 5)

Przycisk **Potok CI** pokazuje rzeczywiste wyniki Trivy, Syft, Gitleaks, cosign i SafeLoadAI, datę, zakres i status bramki. Skanery uruchamia osobny CLI — instrukcja, limity i weryfikacja podpisanych dowodów: [docs/PIPELINE.md](docs/PIPELINE.md). SafeLoadAI działa na plikach; dołączona próbka DEMO nie jest prawdziwym modelem. Workflow GitHub znajduje się w `.github/workflows/security.yml`.

## Import Terraforma

Przycisk **Terraform** importuje offline JSON `terraform show -json` (plan/stan): Cloud Run, konta usług i IAM, Storage/Firestore, metadane Secret Manager oraz sieci/firewall. Etykiety i opcjonalny YAML dodają semantykę agentów i narzędzi. Podgląd pokazuje unmapped i ostrzeżenia; po wczytaniu grafu automatycznie otwiera się analiza. Pochodzenie plan/stan jest zachowane przy zapisie. [Instrukcja i przykłady](docs/TERRAFORM.md), [raport etapu](reports/STAGE-TERRAFORM.md). Nie parsujemy `.tf`, nie łączymy się z GCP i nie importujemy wartości sekretów.

Osobny adapter Cloud Asset Inventory i porównanie kodu ze stanem są opisane w etapie 10 poniżej. Etap 6 udostępnia opcjonalny lokalny model Qwen2.5 0.5B na CPU zamiast symulatora; gateway i OPA nadal sprawdzają każdą akcję. [Instrukcja](docs/LOCAL-MODEL.md), [raport etapu](reports/STAGE-6.md).

## Treści i źródła

Wszystkie opisy mają `sources` i `review_status: ai_draft`; raport Markdown pokazuje etykietę **szkic - do weryfikacji**. Późniejszy UI musi zachować tę etykietę. Mapowania są autorskimi propozycjami, a nie oficjalnymi mapowaniami OWASP ani oceną zgodności. Przypięto edycje [Agentic 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) oraz [LLM 2025](https://genai.owasp.org/llm-top-10/). Rejestr źródeł: `content/frameworks.yaml`. Nie dodano niezweryfikowanych identyfikatorów MITRE ATLAS.

## Eksport poprawek IAM (Etap 7)

Model 1.1 wczytuje projekty 1.0 automatycznie i zachowuje pochodzenie zasobów. Wybierz ryzyko z kontrolką infrastruktury → **Eksportuj poprawki**: podgląd osobnego `security_fixes.tf`, instrukcje ręcznego zawężenia ról i porównanie nowego planu przed/po. Eksport dotyczy tylko addytywnych IAM member; aplikacja niczego nie wdraża. [Instrukcja](docs/TERRAFORM-FIXES.md), [raport](reports/STAGE-7.md).

## Policy packs i Checkov (Etap 8)

**Ryzyka → Packi** ocenia baseline oraz OWASP Agentic 2026, pokazuje macierz pokrycia i podświetla ścieżki. Poprawki IAM korzystają z eksportu etapu 7. Osobny CLI skanuje ten sam plan w kontenerze Checkov bez sieci; raport można przypiąć do grafu przez hash i adresy Terraform. Wynik to pokrycie techniczne, nie certyfikacja ani ocena zgodności prawnej. [Instrukcja i format packów](docs/PACKS.md), [raport etapu](reports/STAGE-8.md).

## Ślady OpenTelemetry (Etap 9)

**Ryzyka → Ślady OTel** importuje offline plik OTLP JSON, mapuje spany na istniejący graf i pokazuje oś czasu, niezadeklarowane próby, luki kontekstu oraz kandydatów do przeglądu uprawnień. Redakcja jest zawsze włączona; dostępny jest tryb bez treści. Symulator eksportuje plik spanów. [Instrukcja, format i ograniczenia](docs/OTEL.md), [raport etapu](reports/STAGE-9.md).

## Cloud Asset Inventory i dryf (Etap 10)

Przycisk **CAI / dryf** importuje plik Asset JSON/JSONL i porównuje warstwy KOD (bieżący graf Terraforma), STAN (CAI) i ZACHOWANIE (opcjonalny OTLP). Jawne mapowanie pełnych nazw CAI na adresy Terraform zapobiega zgadywaniu tożsamości zasobów. Różnice są kandydatami dryfu wymagającymi przeglądu zakresu i czasu eksportów. [Instrukcja i limity](docs/CAI.md), [raport](reports/STAGE-10.md).

## Rozszerzenia 11–13

Eksport poprawek zawiera osobną propozycję VPC/firewall dla Cloud Run i instrukcję scalenia ingress/egress. Panel OTel uruchamia lokalny odbiornik JSON z tokenem na 15 minut. Pack OWASP LLM 2025 korzysta z istniejących reguł i ma osobną macierz pokrycia. [Uruchomienie i ograniczenia](docs/EXTENSIONS.md), [raport](reports/STAGE-11-13.md). Model Armor/PAM oraz pełne opracowanie NIST/ISO/EU pozostają poza tym zakresem.


## Checklisty organizacyjne (Etap 14)

**Ryzyka → Packi** zawiera także NIST AI RMF, ISO/IEC 42001 i EU AI Act: łącznie
12 autorskich pozycji z wymaganymi dowodami i źródłami. Ich status pozostaje ręczny,
niezależnie od pomocniczych znalezisk grafu. To przygotowanie do przeglądu, nie pełne
pokrycie frameworków ani ocena zgodności. [Format i zakres](docs/PACKS.md),
[raport etapu](reports/STAGE-14.md).


## Weryfikacja runtime i sesji (Etap 15)

Odczyt i zatrzymanie odbiornika OTel wymagają tokena aktywnej sesji. Opóźnione żądanie
starego panelu nie zatrzymuje nowej sesji. Ponownie sprawdzono działające laboratorium
z symulatorem oraz pełne przepływy UI. [Raport](reports/STAGE-15.md).


## Model Armor i PAM (Etap 16)

W oknie **Eksportuj poprawki** dostępne są osobne propozycje Model Armor i czasowego
PAM dla operatora, z instrukcjami integracji. Eksport nie wdraża zasobów i nie oznacza
kontrolek jako działające. Pełne `terraform validate` pozostaje do powtórzenia z powodu
lokalnego błędu TLS providera. [Instrukcja](docs/SECURITY-EXPORT.md), [raport](reports/STAGE-16.md).
