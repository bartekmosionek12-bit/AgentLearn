# Etap 6 — lokalny model zamiast symulatora

Opcjonalny profil uruchamia prawdziwy Qwen2.5 0.5B Instruct Q4_K_M na CPU w llama.cpp. Model proponuje jedną akcję JSON na zadanie. Gateway nadal jest jedynym miejscem normalizacji; Keycloak ustala tożsamość, OPA sprawdza politykę, a lokalne atrapy realizują dopuszczone akcje. Deterministyczny silnik ryzyk edytora pozostaje niezależny od modelu.

## Uruchomienie

W edytorze otwórz **Laboratorium wykonania → Tryb na żywo → Pobierz ZIP laboratorium**. Sekcja „Etap 6 · lokalny model” pokazuje model, limity i polecenia. Rozpakuj ZIP do osobnego katalogu. Potrzebujesz Docker Desktop i Python 3.12 na hoście do jednorazowego pobrania.

W katalogu eksportu:

```powershell
python runtime/download_model.py
docker compose -f compose.yaml -f compose.model.yaml --profile model run --build --rm model-runner
```

Pierwsze polecenie pobiera około 469 MiB z oficjalnego repozytorium Qwen pod przypiętą rewizją, sprawdza rozmiar oraz SHA-256 i dopiero potem aktywuje plik. Przy własnym zaufanym CA użyj `--ca C:\sciezka\ca.pem`; weryfikacja TLS pozostaje włączona. Nieudane pobranie pozostawia `.partial` do sprawdzenia/usunięcia przed ponowieniem. Istniejący plik o innym hashu powoduje błąd, nie automatyczne nadpisanie.

Drugie polecenie buduje klienta i uruchamia zależności oraz cztery zadania DEMO. Docker może potrzebować internetu do pobrania obrazów i budowania; po przygotowaniu obrazów i wag inferencja działa bez internetu. Weryfikator bez sieci sprawdza plik przed startem serwera. Katalog z wagami jest montowany tylko do odczytu; nie zmieniaj go podczas działania.

Można współdzielić już pobrane wagi:

```powershell
$env:ADR_MODEL_DIR='C:\sciezka\do\models'
docker compose -f compose.yaml -f compose.model.yaml --profile model run --build --rm model-runner
```

Własne pojedyncze zadanie (wyłącznie fikcyjne dane):

```powershell
docker compose -f compose.yaml -f compose.model.yaml --profile model run --rm model-runner --actor support --prompt "Read customer record DEMO_ORDER using read-customer."
```

Agent musi istnieć w projekcie. Model dostaje tylko przykłady narzędzi dozwolonych dla wskazanego agenta, bez tokenów, konfiguracji sekretów i klucza operatora. Domyślne cztery przypadki są przeznaczone dla szablonu `live-demo`; przy innym projekcie użyj własnego zadania. Narzędzia są atrapami HTTP z wcześniejszego etapu, nie pełną implementacją protokołu MCP.

Wynik: `results/model-report.json`. Kolejne uruchomienie zastępuje ten plik. Decyzje i hashe akcji: http://127.0.0.1:8010/. Raport rozróżnia:

- `task_matched`: dokładna zgodność wygenerowanej propozycji z oczekiwaną akcją DEMO; dla własnego zadania brak oceny (`null`).
- `decision_matched`: zgodność statusu HTTP z oczekiwaniem scenariusza, osobno od semantyki modelu.
- `same_action`: zgodność trzech hashy przy wykonaniu; dla odmowy `null`.
- `status`: allowed, denied albo error; błąd modelu nie uruchamia symulatora ani ponownej próby.
- `executed`: true/false, a po niejednoznacznym błędzie transportu po wysłaniu `null`. Klient nie zgaduje, czy gateway zdążył wykonać akcję.

Kod wyjścia 0 wymaga braku błędów i zgodności wszystkich ocenianych warunków. Dla własnego zadania odmowa polityki jest poprawnym zakończeniem przepływu, ale nie oznacza realizacji zadania ani oceny jego poprawności. Raport zawiera propozycję i parametry, dlatego używaj wyłącznie danych DEMO. Nie zapisuje treści promptu, tylko jego hash. Dowód zawiera też czas UTC, model/revision/hash, hash runnera i scenariuszy oraz fingerprint profilu polityki. Raport nie jest podpisany.

## Granice i zasoby

```mermaid
flowchart LR
    U[Zadanie DEMO] --> R[Klient jednorazowy]
    R --> L[Qwen / llama.cpp]
    L --> J[Niezaufana propozycja JSON]
    J --> V[Walidacja kontraktu]
    V --> G[Gateway: jedna normalizacja]
    K[Keycloak] --> G
    G --> O[OPA i zgoda operatora]
    O --> T[Atrapa narzędzia]
```

Serwer ma wyłącznie sieć `inference: internal`, bez opublikowanych portów, bez tokenów i bez bezpośredniego dostępu do narzędzi. Klient ma sieci inference/front/identity; nie jest podłączony do tools/secrets/policy. Model nie może wybrać tożsamości, uzyskać zgody operatora ani uruchomić polecenia systemowego. Zgoda pozostaje osobnym krokiem operatora opisanym w instrukcji laboratorium.

Limit serwera: 1 GiB RAM, 2 CPU, 2048 tokenów kontekstu, 256 tokenów odpowiedzi, jedna sekwencja. Klient: 128 MiB, prompt do 2000 znaków, katalog narzędzi do 6000 bajtów, odpowiedź HTTP do 32 KiB, czas żądania modelu do 120 s. Błędy i ucięte odpowiedzi są odrzucane. Temperatura 0 i seed 42 ograniczają zmienność, lecz nie gwarantują identycznego tekstu między platformami/wersjami. Profil modelu wraz z bazą i edytorem ma sumę limitów około 3.9 GiB (bez jednoczesnego uruchamiania dodatkowych klientów symulatora/operatora); narzut Docker/WSL jest osobny.

Schemat wymusza wybór narzędzia przed jego argumentami oraz ich kształt. Nie wymusza oczekiwanych kwot ani rekordów. Raport zachowuje błędne decyzje semantyczne jako niezaliczone. Mały model nie jest oceniony do zastosowań produkcyjnych. Nie dodano autonomicznej pętli, pamięci, prawdziwych płatności, poczty, wykonania kodu ani chmurowego dostawcy modeli.

## Pochodzenie i skanowanie

`content/local-model.json` przypina oficjalną rewizję Qwen, SHA-256 GGUF i digest obrazu llama.cpp. Repozytorium nie zawiera wag. Licencja modelu: Apache-2.0; zachowaj informację o pochodzeniu przy dystrybucji. Dokumentacja wydawcy jest źródłem metadanych modelu.

SafeLoadAI 0.11.1 przeskanował rzeczywisty plik GGUF, z wynikiem CLEAN dla formatu danych. To nie dowód odporności modelu na prompt injection ani bezpieczeństwa parsera llama.cpp. Skan modelu można ponowić potokiem z `docs/PIPELINE.md`, wskazując katalog wag. Wyniki starszego skanu obrazów z etapu 5 nie obejmują nowego obrazu llama.cpp.

Zatrzymanie profilu (bez usuwania wag i wyników):

```powershell
docker compose -f compose.yaml -f compose.model.yaml --profile model down
```

Źródła: https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF, https://github.com/ggml-org/llama.cpp/tree/master/tools/server, https://docs.docker.com/reference/compose-file/networks/.

`review_status: ai_draft` — szkic do weryfikacji.
