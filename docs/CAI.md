# Cloud Asset Inventory i porównanie warstw — Etap 10

Status treści: `ai_draft`, szkic do weryfikacji. Import działa offline, bez poświadczeń, uruchamiania `gcloud`/Terraforma ani zmian w GCP.

## Przykład w aplikacji

1. Uruchom aplikację: `docker compose up --build -d --wait`.
2. Zaimportuj `tests/fixtures/cai/TEST_plan.json` przyciskiem **Terraform**. Alternatywnie wczytaj przygotowany `TEST_project.json`.
3. Otwórz **CAI / dryf**. Wybierz `TEST_assets.json`, mapowanie `TEST_bindings.json` i opcjonalnie `TEST_trace.json`.
4. Kliknij **Porównaj warstwy**. Przełączaj **KOD**, **STAN**, **ZACHOWANIE** na jednym grafie porównawczym. Lista różnic podświetla elementy. Kolory wskazują pochodzenie; etykieta węzła pokazuje wszystkie warstwy, w których występuje.
5. **Wczytaj graf stanu CAI** zastępuje bieżący projekt stanem, po zwykłym sprawdzeniu niezapisanych zmian. Uruchamia istniejącą analizę ryzyka; graf można zapisać/eksportować. Przegląd porównawczy jest tylko do odczytu i sam nie zmienia projektu.

Warstwa KOD oznacza bieżący graf. Do porównania kodu infrastruktury należy najpierw wczytać plan/stan Terraforma. Pusty graf pozwala obejrzeć sam CAI. Ręczny graf można porównać, ale nie staje się przez to dowodem pochodzenia z Terraforma.

## Obsługiwany format CAI

Importer przyjmuje pełne rekordy `Asset`: tablicę JSON, obiekt `{ "assets": [...] }`, pojedynczy rekord albo JSONL z jednym rekordem na linię. Pola identyfikacyjne to `name` (pełna nazwa zaczynająca się od `//`) i `assetType`; konfiguracja pochodzi z `resource.data`. Rekordy RESOURCE i IAM_POLICY tego samego zasobu mogą być połączone w pliku, jeśli ich pola się nie wykluczają. Sprzeczne duplikaty są odrzucane.

Wyniki `search-all-resources` (`results` albo tablica) są rozpoznawane, ale bez `resource.data` pozostają **unmapped**. Nie rekonstruujemy konfiguracji z niestabilnego `additionalAttributes`. `nextPageToken` oznacza niekompletny eksport i powoduje odrzucenie pliku. Wynik `analyze-iam-policy` nie jest rekordem Asset i nie jest obsługiwany przez ten adapter. Użytkownik może przygotować eksport CAI poza aplikacją; importer niczego nie pobiera.

| CAI assetType | Wspólne mapowanie modelu |
| --- | --- |
| `run.googleapis.com/Service` | Cloud Run v1/v2 → compute, zone; agent/MCP/tool według wybranych etykiet |
| `iam.googleapis.com/ServiceAccount` | identity |
| `storage.googleapis.com/Bucket` | data_store |
| `firestore.googleapis.com/Database` | data_store |
| `secretmanager.googleapis.com/Secret` | secret, wyłącznie metadane |
| `compute.googleapis.com/Network`, `Subnetwork` | network_zone |
| `vpcaccess.googleapis.com/Connector` | network_zone |
| `compute.googleapis.com/Firewall` | ograniczone reguły network_reachable lub unmapped |

Adapter przekłada wyłącznie potrzebne pola na wewnętrzny format zgodny z istniejącym mapperem Terraforma, po czym oznacza wynik `provenance: cai` i `ImportMetadata.source: cai`, `kind: state`. Nie czyta plików `.tf`. Nie tworzy deklaracji Terraform do wdrożenia. Model nadal ma wersję 1.1.

Cloud Run wymaga `resource.version` równego `v1` lub `v2`. v1 korzysta z `metadata`, `spec.template` i adnotacji Run; v2 z `template`, `serviceAccount`, `vpcAccess` i `ingress`. Brak pola egress nie jest traktowany jako dowód połączenia z internetem. Kontenery, wartości środowiska, zawartość sekretów i dowolne payloady nie trafiają do grafu. Referencje sekretów Cloud Run pozostają poza tym adapterem — raport wskazuje tę lukę.

Wspólne mapowanie odczytuje wybrane etykiety: `agent_role`, `tool_class`, `mcp_server`, `sensitivity`. Są to niezaufane deklaracje semantyki, nie dowód zachowania aplikacji. Inne etykiety nie są importowane. Domyślne wartości modelu i uproszczenia sieci/IAM pozostają jawne w ostrzeżeniach.

`iamPolicy.bindings` dla Storage, Secret Manager i Cloud Run korzysta z istniejącego katalogu ról. Powstają krawędzie modelu, nie pliki IAM binding. Warunki, nieznane role, nierozwiązane podmioty oraz nieobsługiwane cele wymagają ręcznego przeglądu. Brak dziedziczenia organizacji/folderów/projektów, deny policies i obliczania pełnych efektywnych uprawnień.

## Jawne mapowanie do kodu

Graf Terraforma przechowuje adresy zasobów, które nie są nazwami zasobów GCP. Aby nie utożsamiać przypadkowo podobnych nazw z różnych projektów/regionów, połączenie warstw wymaga pliku JSON:

```json
{
  "//storage.googleapis.com/TEST_data": "google_storage_bucket.TEST_data",
  "//run.googleapis.com/projects/am-training-demo/locations/europe-west1/services/am-agent": "google_cloud_run_v2_service.am_agent"
}
```

Każda nazwa musi istnieć w CAI, a adres w bieżącym grafie. Typ zasobu musi się zgadzać; wiele nazw nie może wskazywać jednego adresu. Brak mapowania zachowuje zasób osobno — nie zgadujemy po krótkiej nazwie. Samo mapowanie jest deklaracją operatora i wymaga przeglądu.

Jawnie powiązany zasób zachowuje `tf_address`; zasoby tylko w CAI go nie otrzymują. Wewnętrzne adresy pomocnicze nie trafiają do `tf_address` jako rzekomy kod użytkownika. Nie gwarantujemy porównywania semantyki ręcznie zmienionych ID węzłów; najlepiej pracować na świeżym imporcie Terraforma.

## Interpretacja różnic

- **W stanie, nie w kodzie**: kandydat zmiany poza kodem. Może również oznaczać brak mapowania lub niepełny kod.
- **W kodzie, nie w stanie**: możliwe niewdrożenie, ale również brak uprawnień eksportera, niepełny zakres/strona lub inny czas migawki.
- **Różna konfiguracja / role / relacje**: różnica pól ograniczonego modelu, nie pełny diff wszystkich pól GCP. Wspólny węzeł pokazuje wersję kodu; znalezisko wskazuje różne pola. Stan można wczytać osobno do edytora.
- **Zachowanie poza kodem i stanem**: istniejący importer OTel ocenia plik względem sumy obu grafów, zawsze w trybie bez treści. Niezmapowane spany i niezadeklarowane próby otrzymują pomarańczowy znacznik `otel` w widoku. To również może wynikać z braku adnotacji; znacznik nie przyznaje uprawnienia ani nie jest automatycznie zapisany w modelu.

Te wyniki są kandydatami dryfu, nie dowodem ręcznej zmiany. Porównuj ten sam zakres i zbliżony czas eksportów. Nie uzupełniamy brakujących danych domysłami. Obserwacje obejmują również odmowy, a OTel pozostaje niezaufanym wejściem. Sam brak różnic nie oznacza zgodności prawnej ani certyfikacji.

## API, limity i bezpieczeństwo

`POST /cai/compare` przyjmuje `{project, cai: "tekst JSON/JSONL", bindings: {...}, trace?: "tekst OTLP"}`. `project` może być pustym poprawnym grafem przy samodzielnym imporcie stanu. Wynik zawiera graf CAI, ostrzeżenia, elementy widoku trzech warstw oraz listę różnic.

Całe żądanie: 1 MiB. Maksymalnie 200 rekordów wejściowych i 200 zasobów po rozwinięciu IAM przez wspólny mapper. Suma grafów i znaczników OTel: maks. 100 węzłów/300 krawędzi. OTel zachowuje własne limity etapu 9. Przekroczenie limitu powoduje czytelne odrzucenie; podziel eksporty według spójnego zakresu. Dane nie są wykonywane, błędy API/UI nie odbijają wejścia. Import nie zapisuje surowych plików; zapis grafu używa dotychczasowej parametryzowanej ścieżki SQLite.

Nie dodano SDK, narzędzi ani obrazów wymagających nowych wersji. Nie wykonujemy `terraform apply`, zmian IAM, napraw dryfu ani połączeń z GCP. Odbiór OTel na żywo, eksport sieci/Model Armor/PAM i treści NIST/ISO/EU pozostają osobnymi, nieuruchomionymi pracami.

Źródła: [CAI Asset i Resource](https://cloud.google.com/asset-inventory/docs/reference/rest/v1/Asset), [eksport do Cloud Storage](https://cloud.google.com/asset-inventory/docs/exporting-to-cloud-storage), [Cloud Run v2](https://cloud.google.com/run/docs/reference/rest/v2/projects.locations.services), [Cloud Run v1](https://cloud.google.com/run/docs/reference/rest/v1/namespaces.services), [OTLP](https://opentelemetry.io/docs/specs/otlp/).
