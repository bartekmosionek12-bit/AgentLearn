# Import infrastruktury z Terraforma

Importer działa offline. Przyjmuje **wyłącznie JSON `terraform show -json`**, plan albo stan. Nie uruchamia Terraforma, nie parsuje HCL `.tf`, nie loguje się do GCP i nie wykonuje zmian w chmurze.

## Przygotowanie i użycie

Na swoim stanowisku przygotuj JSON istniejącego planu lub stanu:

```text
terraform show -json plan.tfplan > plan.json
terraform show -json terraform.tfstate > state.json
```

Importer nie wykonuje tych poleceń. JSON Terraforma może zawierać jawne sekrety mimo oznaczenia sensitive — nie dodawaj rzeczywistych plików planu/stanu do repozytorium. Import odczytuje tylko potrzebne metadane, pomija env.value, secret_data, outputs, konfigurację providerów i klucze. Nie zapisuje surowego JSON ani adnotacji; w zapisanym projekcie pozostają graf, pochodzenie i raport. Nazwy/adresy zasobów, podmioty IAM i role są metadanymi i pozostają widoczne.

W edytorze: **Terraform → plan/stan JSON → opcjonalne adnotacje YAML → Sprawdź import → Wczytaj graf do edytora**. W podglądzie sprawdź unmapped i ostrzeżenia. Istniejący graf zostaje zastąpiony dopiero po wczytaniu; niepoprawny import go nie zmienia. Po wczytaniu istniejąca analiza uruchamia się automatycznie. Zapisz projekt, aby zachować graf i oznaczenie pochodzenia. Kliknięcie „Źródło: plan/stan Terraform” otwiera raport także po ponownym odczycie projektu.

CLI z fikcyjnym przykładem:

```powershell
.\.venv\Scripts\python.exe -m adr.cli terraform-import tests/fixtures/terraform/TEST_gcp_plan.json --annotations tests/fixtures/terraform/TEST_annotations.yaml --output data/terraform-demo.json --import-report data/terraform-import.json
.\.venv\Scripts\python.exe -m adr.cli analyze data/terraform-demo.json --format markdown --output data/terraform-risks.md
```

API `POST /terraform/import`: obiekt JSON z polami `terraform` (tekst oryginalnego JSON) i opcjonalnym `annotations` (tekst YAML). Zwraca `project`, `report`, `education`; nie zapisuje automatycznie w bazie. Później `/analyze` i `/projects` działają jak dla innych projektów.

## Format i limity

- Terraform show JSON `format_version` 1.x. Plan: `planned_values.root_module`; stan: `values.root_module`. Moduły zagnieżdżone: `child_modules`.
- Plan reprezentuje wartości **po planowanych zmianach**, nie `prior_state`. Zasoby tylko usuwane nie stają się aktywnymi węzłami; replacement pozostaje docelowym zasobem. Nie obsługujemy surowego state JSON z polem `resources` na najwyższym poziomie, strumienia komunikatów CLI ani samego `resource_changes` bez planned_values.
- `after_unknown`, `after_sensitive`, `sensitive_values` są respektowane. Nieznane tożsamości i referencje nie są zgadywane. Nie ewaluujemy wyrażeń `configuration`, interpolacji ani wartości `(known after apply)`.
- JSON maks. 4 MiB, adnotacje 128 KiB, całe żądanie HTTP 9 MiB (z uwzględnieniem escapowania tekstu), głębokość JSON 50, zasoby 200, wynikowy graf 100 węzłów / 300 krawędzi. Duży import należy podzielić; brak cichego obcinania.
- Klucze JSON muszą być unikalne, NaN/Infinity odrzucane. YAML jest ładowany bezpiecznie, bez aliasów i duplikatów. Błędy API/CLI nie odzwierciedlają wartości z wejścia.

## Mapowanie

| Zasób | Węzły i relacje |
|---|---|
| `google_cloud_run_v2_service` | `compute_unit` i strefa; opcjonalnie agent, MCP i tool według semantyki poniżej; proces → host przez `runs_on` |
| `google_service_account` | nowy typ `identity`, z podmiotem i rolami; host/proces → konto przez `authenticates_via`; konto **nie jest** hostem ani dostawcą tożsamości |
| `google_*_iam_member`, `google_*_iam_binding` | znane role → `reads`, `writes`, `calls` z `iam_roles`; krawędzie konta oraz usług/procesów korzystających z tego konta; duplikaty relacji łączą listę ról |
| `google_storage_bucket`, `google_firestore_database` | `data_store`; wrażliwość z etykiety/YAML, bez niej internal i ostrzeżenie o nieznanej wrażliwości |
| `google_secret_manager_secret` | `secret` z metadanymi vault/static i stałym znacznikiem `DEMO_NOT_IMPORTED`; nigdy wartość |
| `google_compute_network`, `google_compute_subnetwork`, `google_vpc_access_connector` | strefy; relacja do rozwiązanej sieci nadrzędnej; nie dowodzą segmentacji |
| `google_compute_firewall` | prosty aktywny ingress allow z `0.0.0.0/0`, bez selektorów i deny → potencjalne wejście internet → strefa z ostrzeżeniem o uproszczeniu; pozostałe unmapped |
| pozostałe, w tym `google_secret_manager_secret_version` | unmapped; wartości są ignorowane, import pozostałych zasobów trwa |

Cloud Run `INGRESS_TRAFFIC_ALL` tworzy publiczną osiągalność hosta. IAM `allUsers`/`allAuthenticatedUsers` z `roles/run.invoker` osobno modeluje niezaufane wejście klienta. Publiczny endpoint nie oznacza anonimowego dostępu. `INTERNAL_ONLY` nie tworzy publicznej krawędzi; wariant load balancer dostaje ostrzeżenie o analizie LB poza zakresem.

Bez VPC albo przy `PRIVATE_RANGES_ONLY` modelowana jest możliwość bezpośredniego wyjścia do internetu (i `writes` agenta do abstrakcyjnej usługi internetowej). `ALL_TRAFFIC` tworzy tylko relację do znanej VPC — nie dowodzi ani blokady, ani dostępu przez NAT. Nieznane wartości planu nie są zamieniane w pewność egress. Referencje sekretów z env.value_source/volumes tworzą `reads` usługi i jej procesów, bez kopiowania env.value.

Role obsługiwane są jawnie jako dane w `content/terraform.yaml`: owner, editor, viewer, storage.objectViewer/objectCreator/objectAdmin, datastore.viewer/user/owner, secretmanager.secretAccessor, run.invoker. Role produktowe mają ograniczone typy celów; rola storage nie daje odczytu Firestore. IAM projektu jest ograniczony do zasobów tego samego projektu w wejściu. Owner/editor to uproszczona szeroka projekcja do danych/usług, nie kompletna tabela wszystkich uprawnień Google. Nie wnioskujemy odczytu wartości sekretów z samego owner/editor. Warunki, role niestandardowe/nieznane, nierozwiązani członkowie/cel trafiają do ostrzeżeń/unmapped. `mapped` oznacza odwzorowanie w zakresie importera, nie pełną ocenę zasobu.

Nie wyliczamy dziedziczenia organizacji/folderów, IAM deny, członkostwa grup, impersonacji, uprawnień innych projektów ani efektywnego routingu. Firewall to potencjalna reguła, bez rozstrzygania priorytetów, polityk hierarchicznych, portów i protokołów. Domyślna strefa `deny` jest ustawieniem modelu, nie zaimportowaną kontrolką.

## Semantyka agentów

Na zasobach udostępniających etykiety `labels`:

```json
{"agent_role":"customer_service"}
{"mcp_server":"true","tool_class":"write"}
{"sensitivity":"pii"}
```

Nie przepisujemy wszystkich etykiet. Obsługiwane: `agent_role`, `mcp_server` (tekst `true`), `tool_class`, `sensitivity`. `tool_class` tworzy również MCP, do którego narzędzie należy. Brak etykiety agenta nie tworzy domyślnie agenta. Startowe właściwości agenta autonomous/none/remote i MCP none/own/bez wersji są jawnie opisane w ostrzeżeniach — wymagają uzupełnienia w edytorze. Nie wyprowadzamy protokołu MCP z samego IAM Cloud Run.

Opcjonalny YAML (przykład w `tests/fixtures/terraform/TEST_annotations.yaml`):

```yaml
version: "1"
resources:
  google_cloud_run_v2_service.am_agent:
    agent_role: customer_service
    service_account: google_service_account.am_agent
    controls: [audit]
  google_cloud_run_v2_service.am_tools:
    mcp_server: true
    tool_class: write
  google_storage_bucket.am_data:
    sensitivity: pii
links:
  - source: google_cloud_run_v2_service.am_agent#agent
    target: google_cloud_run_v2_service.am_tools#tool
    relation: calls
```

Klucze `resources` to **pełne adresy zasobów** z JSON, także `module...` i indeksy `[...]`, nie niejednoznaczne krótkie nazwy. Jawnie podana wartość YAML nadpisuje odpowiednią etykietę; pominięte wartości jej nie nadpisują. Nieznane pola lub adresy są błędem.

Końcówki referencji: `#compute`, `#zone`, `#agent`, `#mcp`, `#tool`, `#identity`, `#data`, `#secret`. Bez końcówki wybierany jest pierwszy istniejący element w kolejności: agent, tool, mcp, data, secret, identity, compute, zone. Zalecane są jawne końcówki w połączeniach. A2A używa `relation: delegates_to` między agentami. MCP używa `calls` do konkretnego tool. `receives_input_from` wymaga `trust` i `input_kind` zgodnych ze schematem projektu. Walidator odrzuca relację o niepoprawnych końcach.

`controls` przypina istniejące kontrolki katalogu do domyślnego elementu zasobu. Każda dostaje ostrzeżenie „deklaracja operatora”. Import nie uważa obecności sejfu za broker sekretów ani identyfikatora konta za dowód minimalnych uprawnień.

## Analiza i zgodność

R01 ma dodatkowy wzorzec bezpośredniego odczytu danych i wyjścia agenta. Nadal działa R03 oraz R11. Dodano R12 (szerokie nazwy ról konta), R13 (host czyta sekret i ma egress), R14 (publiczny ingress hosta). Ich definicje i mitygacje są w YAML, każda reguła ma test przed/po kontrolce. Nowe ogólne reguły GCP nie otrzymały zgadywanych mapowań OWASP/ATLAS; listy OWASP są puste, status `ai_draft`.

R14 obejmuje także starsze projekty, więc przykładowy customer-service ma dodatkowe znalezisko publicznego ingressu. Import nie jest pełnym audytem GCP, a zero dopasowań nie oznacza kompletnego pokrycia.

Rozszerzenia schematu 1.0 są addytywne: typ `identity`, role na krawędzi i opcjonalne `import_metadata`. Istniejące projekty wczytują się nadal. Puste nowe pola nie zmieniają fingerprintu dotychczasowego eksportu wykonawczego. Eksport live nie odwzorowuje GCP; odrzuca wywołania bez jawnych narzędzi zamiast udawać ich wykonanie.

## Następny krok — niezaimplementowany

Cloud Asset Inventory oraz porównanie kodu z faktycznym stanem (dryf). W tym etapie nie ma połączeń z chmurą, pobierania stanu, plan/apply ani prawdziwego modelu.

Źródła i status treści: `content/terraform.yaml` (`ai_draft`, szkic do weryfikacji).
