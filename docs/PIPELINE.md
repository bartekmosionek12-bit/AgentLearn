# Potok bezpieczeństwa

Potok działa na hoście przez CLI, kolejno uruchamiając ograniczone kontenery. API tylko czyta `data/security-reports/latest.json` przez mount read-only. Nie ma Docker socket, polecenia uruchomienia skanerów ani uploadu plików modeli przez HTTP.

## Uruchomienie lokalne

W katalogu głównym repozytorium, po zbudowaniu aplikacji i eksportu Etapu 4:

```powershell
docker compose up --build -d --wait
docker build -t adr-safeloadai:0.11.1 pipeline
.\.venv\Scripts\python.exe -m scripts.security_pipeline --image nauka-api --compose data/live-demo/compose.yaml --models tests/fixtures/models
```

Jeśli używasz zaufanego firmowego CA: build skanera z `--secret id=build_ca,src=data/build-ca.pem`, aplikacji według `compose.ca.yaml`, a potok z `--ca data/build-ca.pem`. Nie wyłączaj weryfikacji TLS. Bez `--models` kontrola modeli zwraca `no_input`. Wskazany katalog skanuje **wszystkie pliki**, także o nieznanym rozszerzeniu (maks. 100, każdy do 128 MiB). Katalog ma zawierać wyłącznie zamierzone artefakty modeli.

`tests/fixtures/models/DEMO_weights.pkl` jest listą trzech liczb, bez kodu i bez prawdziwego modelu. Jego wynik sprawdza integrację skanera, nie model produkcyjny. Nie uruchamiamy `safe_load`, nie używamy `--deep`, wyjątków ani automatycznej akceptacji podejrzanych plików.

Otwórz „Potok CI” w aplikacji i kliknij „Odśwież wyniki”. Kod wyjścia CLI **0** oznacza zaliczoną bramkę; **1** oznacza znaleziska, błąd lub niepełne pokrycie. Raport zapisuje się również przy niezaliczeniu skanów. Błąd przygotowania źródeł/profilu/Compose może przerwać przebieg przed publikacją — wtedy dashboard nadal pokazuje wcześniejszy raport z jego datą, nie raport nowego przebiegu.

## Co jest sprawdzane

- Trivy 0.76.2: archiwa lokalnych obrazów Docker, podatności OS i bibliotek; HIGH/CRITICAL blokują także bez dostępnej poprawki. Baza pobierana z weryfikacją TLS, cache w `data/trivy-cache`. Inne poziomy są pokazywane, nie blokują.
- Syft 1.57.2: CycloneDX JSON dla każdego obrazu. SBOM jest inwentarzem, nie wynikiem skanu CVE.
- Gitleaks 8.30.1: domyślne reguły, osobno kopia śledzonych/nieignorowanych plików roboczych i historia Git; raporty `--redact=100`. Nie dodano globalnych wyjątków dla DEMO. Ignorowane pliki robocze nie należą do zakresu.
- cosign 2.6.2: podpis manifestu zawierającego hashe raportów, SBOM i spisu źródeł. Klucz efemeryczny DEMO, usuwany z katalogiem tymczasowym; prywatny klucz nigdy nie trafia do katalogu raportów. Weryfikacja pozytywna i odrzucenie zmienionego manifestu. Bez publikowania obrazu, podpisu lub wpisu do Rekor.
- SafeLoadAI **0.11.1**, safeloadai-runtime **0.1.0**, wasmtime **49.0.0**: oficjalne pakiety wheel z PyPI, wersje i SHA-256 w lockfile. Instalacja wymaga `--only-binary=:all: --require-hashes`; nie wykonuje budowania pakietu ze źródeł. Aktualizacja wymaga nowego lockfile i testów.

Trivy ma sieć do pobrania baz; pozostałe skanery `--network none`. Żaden nie dostaje Docker socket. Każdy ma limit 1536 MiB, CPU 1, PID 128, user 10001, read-only rootfs, drop ALL i no-new-privileges. Obrazy skanowane kolejno; limit pamięci razem z laboratorium mieści się w założeniu około 4 GiB. Archiwa obrazów są tymczasowe. Raporty i cache pozostają lokalnie; usuwa je świadomie operator.

Zarezerwuj co najmniej 10 GiB wolnego dysku na obrazy, archiwa i bazy Trivy. Pobieranie Java DB korzysta z osobnego, tymczasowego katalogu dyskowego (`TMPDIR`), aby nie przepełniać 512 MiB RAM-backed `/tmp`. Trivy ma dostęp tylko do tego katalogu, własnego cache, konkretnego archiwum obrazu i katalogu danego przebiegu.

## Dowody, zakres i weryfikacja

Każdy przebieg ma UUID i katalog `data/security-reports/<run_id>`. `latest.json` wymieniany jest atomowo po zakończeniu. Raport pokazuje image ID, commit, stan dirty, hash spisu aktualnych plików i fingerprint profilu wykonawczego. Wiele tagów tego samego image ID jest skanowanych raz. Fingerprint jest powiązaniem z wybranym projektem, **nie dowodem pochodzenia obrazu ani zdalną atestacją uruchomionego kontenera**. Zmiana grafu nie unieważnia automatycznie skanów innych artefaktów; UI pokazuje niezgodność profilu. Raport po 24 h jest oznaczony jako stary.

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_pipeline data/security-reports/<run_id>
```

Weryfikator sprawdza podpis oraz każdy hash artefaktu, zgodność pól raportu i podpisanych wyników. Opcjonalne `--key ścieżka.pub` pozwala podać klucz z niezależnego źródła. Domyślny `demo.pub` w tym samym katalogu daje wyłącznie demonstrację integralności; ktoś mogący podmienić cały katalog może podmienić również klucz. Opcje cosign `--offline --insecure-ignore-tlog=true` są świadomym profilem lokalnego podpisu bez publicznego logu, nie obejściem weryfikacji TLS.

Dashboard nie wykonuje kryptografii; ufa lokalnemu plikowi po walidacji schematu i limitu 1 MiB. Nie jest mechanizmem admission control. Nie pokazuje fragmentów znalezionych sekretów. Skanowanie nie aktualizuje automatycznie zależności, nie modyfikuje deklarowanych kontrolek grafu i nie usuwa ryzyka R04 tylko dlatego, że podpis DEMO jest poprawny.

## CI

`.github/workflows/security.yml` buduje obrazy aplikacji, eksportowanego laboratorium i skanera; nie startuje usług ani nie publikuje obrazów. Potok uruchamia się na PR lub ręcznie. Bramka niezaliczona powoduje czerwony job, ale dowody są zachowywane jako artefakt przez 7 dni. Akcje są przypięte do SHA, checkout bez utrwalonych credentials, uprawnienia tylko contents:read. Nie wymaga sekretów ani OIDC. Przed użyciem na prywatnym projekcie sprawdź, czy udostępnianie SBOM i metadanych zależności odbiorcom artefaktów CI jest zamierzone.

Repozytorium zdalne: `bartekmosionek12-bit/AgentLearn`. Zmieniony workflow etapu 8 nie został jeszcze zweryfikowany na GitHub. Lokalny przebieg używa tego samego skryptu.

## Opcjonalny Checkov (Etap 8)

Dodaj `--terraform-plan tests/fixtures/terraform/TEST_gcp_plan.json` do polecenia potoku. Workflow zawiera tę opcję. Checkov jest przypięty tagiem i digestem w `pipeline/tools.json`, działa bez sieci na tym samym JSON planu co importer. Bez opcji nie jest deklarowany jako wykonany skaner. Gdy jest deklarowany, brak wyniku, błąd, pominięcia lub niezaliczone kontrole blokują bramkę. Znormalizowany `checkov.json` i jego hash trafiają do podpisanego manifestu; nie zapisujemy fragmentów planu ani wartości zasobów. Pełny potok nadal podlega pozostałym kontrolom i ich znaleziskom.

Samodzielny skan, import raportu do grafu oraz ograniczenia pokrycia CIS opisuje [PACKS.md](PACKS.md). W etapie 8 wykonano rzeczywisty samodzielny skan Checkov; nie powtarzano pełnego skanu wszystkich obrazów Trivy/Syft.

## Źródła i przegląd

Treści edukacyjne: `content/pipeline.yaml`, status `ai_draft` (szkic do weryfikacji).

- https://github.com/aquasecurity/trivy/releases/tag/v0.76.2
- https://github.com/anchore/syft/releases/tag/v1.57.2
- https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1
- https://github.com/sigstore/cosign/releases/tag/v2.6.2
- https://docs.sigstore.dev/cosign/signing/signing_with_blobs/
- https://github.com/bartekmosionek12-bit/Sandbox
- https://pypi.org/project/safeloadai/0.11.1/
