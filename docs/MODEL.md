# Model infrastruktury 1.0

## Dokument projektu

`schema_version: '1.0'`, `id`, `name`, `education`, `nodes`, `edges`, `controls`. `education` zawiera opis, co najmniej jedno źródło i status (`ai_draft` domyślnie lub `reviewed`). ID to 1–64 znaków ASCII: litery, cyfry, podkreślenie i myślnik. Węzły, krawędzie i instancje kontrolek dzielą przestrzeń ID; duplikaty są błędem.

Etap 1 dodaje opcjonalne `layout`, np. `layout: {support: {x: 250, y: 150}}`. Klucze muszą wskazywać istniejące węzły; x/y muszą być skończonymi liczbami z zakresu ±100 000. Brak pola jest interpretowany jako `{}`, więc projekty Etapu 0 nadal działają bez migracji. Matcher ignoruje layout: przesunięcie węzła nie zmienia ryzyka ani ID znaleziska. Viewport i zaznaczenie nie są częścią dokumentu; po otwarciu widok dopasowuje się do grafu.

Model waliduje Pydantic z zakazem nieznanych pól. Typ węzła wybiera odrębny schemat atrybutów. `/schema` jest maszynowym kontraktem; `adr/models.py` jest źródłem definicji strukturalnej. Edukacyjne opisy typów są w `content/node_types/`.

## Węzły i atrybuty

Każdy węzeł ma `id`, `label`, `type`, `attributes`.

| Typ | Atrybuty |
|---|---|
| compute_unit | kind: server/vm/container; zone: ID strefy; isolation: none/container/gvisor/vm; admin_access: ID ludzi |
| network_zone | classification: internet/dmz/internal/restricted; default_traffic: deny/allow |
| agent | role; autonomy: suggest/approval/autonomous; identity: identyfikator podmiotu lub null; memory: none/session/long_term; model: local/remote |
| mcp_server | authentication: none/token/mtls/oauth; origin: own/registry; version: konkretna wersja lub null; signed_manifest: bool |
| tool | server: ID MCP; risk_class: read/write/destructive/egress/code_exec/payment/communication; data_scope: lista deklarowanych scope |
| data_store | kind: customer_db/rag/files/crm; sensitivity: public/internal/pii/secrets/financial |
| secret | storage: environment/file/vault; lifetime: static/dynamic; demo_value: wyłącznie DEMO_… |
| identity_provider | provider: opis dostawcy; identities: lista wydawanych identyfikatorów |
| external_service | kind: api/email/internet; address: opis adresu, nigdy nieodpytywany przez silnik |
| human | role: customer/operator/approver |

Agent i MCP muszą mieć dokładnie jedną krawędź `runs_on`. Własność narzędzi to `tool.attributes.server`; lista narzędzi MCP jest wyprowadzana z tych referencji, aby nie tworzyć dwóch sprzecznych źródeł prawdy. Tożsamość agenta, jeśli podana, musi być wydawana przez dostawcę połączonego `authenticates_via`. Puste identity jest dozwolone, bo ma generować ryzyko, nie błąd składniowy.

`secret` modeluje pojedynczy sekret; broker jest kontrolką tego zasobu. To celowe uproszczenie Etapu 0: osobny serwer sejfu i jego operacyjna konfiguracja należą do późniejszego trybu na żywo. Brak sieciowego uruchamiania Keycloak, OPA lub sejfu.

## Krawędzie i kierunek

Każda: `id`, `type`, `source`, `target`. Wszystkie odwołania muszą istnieć; self-edge i duplikat (typ, źródło, cel) są odrzucane.

| Typ | Dozwolona relacja |
|---|---|
| runs_on | agent lub MCP → compute |
| calls | agent → tool |
| reads | agent lub tool → data_store lub secret |
| writes | agent lub tool → data_store, external_service lub agent |
| receives_input_from | agent → human, external_service, data_store, tool lub inny agent |
| authenticates_via | agent lub MCP → identity_provider |
| network_reachable | zone/compute/external → zone/compute/external |
| trusts | dowolny węzeł → dowolny inny węzeł |
| delegates_to | agent → inny agent |

**receives_input_from ma kierunek zależności, przeciwny do przepływu danych.** Musi zawierać `trust: trusted/untrusted` oraz `input_kind: authenticated_user/anonymous_client/internet_content/document/tool_result/other_agent`. Trust nie jest automatycznie wyprowadzany z uwierzytelnienia: zalogowany użytkownik również może przesłać niezaufaną treść. Inne typy krawędzi nie przyjmują tych pól.

Dozwolone pary typów są zapisane w `content/edge_types/*.yaml` i używane wspólnie przez walidator i frontend. `*` w source_types/target_types oznacza dowolny typ (dla trusts). Węzły mają w katalogu `defaults` — edytowalne wartości startowe; formularze atrybutów wynikają z `/schema`. UI nie blokuje tworzenia niekompletnego szkicu, ale zapis i eksport przechodzą tę samą walidację backendu co CLI.

`reads`, `writes`, `calls` są modelowanymi zdolnościami, a nie wykonanymi operacjami. `autonomy: approval` jest opisem zachowania; egzekwowanie zgody wymaga jawnej kontrolki `human_approval`. Sama nazwa roli lub deklarowana intencja nie stanowi granicy bezpieczeństwa.

## Kontrolki

Instancja: `{id, control, target, enabled}`. `control` wskazuje katalog, `target` konkretny węzeł albo krawędź, `enabled` domyślnie true. Nieznane kontrolki, nieistniejące lub niedozwolone cele i powtórzenia tej samej kontrolki na tym samym celu są błędem.

To **deklaracja kompletnego wdrożenia kontraktu z katalogu**, nie flaga uruchamiająca usługę. Broker oznacza brak ekspozycji sekretu agentowi; sama etykieta sejfu nie wystarcza. Zgoda człowieka oznacza bramkę dla konkretnej operacji i argumentów. Polityka oznacza sprawdzanie tej samej znormalizowanej reprezentacji, którą wykona narzędzie. Etap 0 nie sprawdza tych obietnic na realnej infrastrukturze.

Przypięcie `audit` lub `human_approval` do agenta obejmuje jego wywołania; przypięcie do `calls` obejmuje tylko tę krawędź. Inne zakresy wynikają z opcji `mitigations` konkretnej reguły; dopuszczenie celu w katalogu nie oznacza automatycznego wpływu na wszystkie ryzyka.

## Reguły i semantyka wyniku

Wzorzec to zbiór aliasów węzłów z filtrami, relacji z filtrami i porównań referencji. Wszystkie elementy jednego wzorca muszą pasować (AND); różne wzorce jednej reguły są alternatywami (OR). Aliasy węzłów wiążą różne węzły. `equal` umożliwia złączenie `tool.attributes.server` z `mcp_server.id`. Operatory filtrów: eq, ne, in, not_in. Nie ma eval ani wykonywania kodu z YAML.

Matcher sprawdza relacje w trakcie wiązania aliasów i ma globalny budżet 100 000 kroków. Przekroczenie zwraca jawny błąd, **nigdy częściowy raport wyglądający na kompletny**. Wynik jest sortowany, pozbawiony losowości i zegara. ID znaleziska jest skrótem reguły i rzeczywistych ID elementów dowodowych. Duplikaty wzorców dające ten sam dowód są scalane.

Znalezisko zawiera `rule_id`, `title`, `status`, `severity`, `baseline_severity`, `path.nodes`, `path.edges`, `why`, `limitations`, `mitigation_options`, `missing_controls`, `applied_controls`, `owasp`, `sources`, `review_status`.

`path` jest **podgrafem dowodowym**, a nie zawsze liniowym spacerem. R01 rozgałęzia się na wejście, odczyt i wysyłkę. UI ma podświetlić zwrócone elementy i zachować kierunki oryginalnych krawędzi. R04/R05 są warunkami lokalnymi, więc mogą nie mieć żadnych krawędzi. Relacja własności tool→MCP w R08 jest referencją atrybutu; nie powstaje fikcyjna krawędź.

| Status | Znaczenie |
|---|---|
| open | brak spełnionej opcji zabezpieczenia; poziom bazowy high lub medium |
| reduced | spełniono opcję reduce; ryzyko high spada do medium |
| mitigated | spełniono opcję block; konkretny brak został usunięty w modelu; poziom low, wyłączony z active_severity |

Zachowujemy znaleziska mitigated, żeby wyjaśnić, **co przerwało którą ścieżkę**. Opis API nie nazywa ich aktywnymi ryzykami. Opcje zabezpieczeń są alternatywami; wszystkie wymagania wewnątrz `requires_all` muszą być spełnione. Wyłączona kontrolka jest traktowana jak nieobecna. Wspólna tożsamość wymaga zabezpieczenia obu agentów; zabezpieczenie jednego nie wystarcza.

Zgoda człowieka blokuje ryzyko „operacja bez zgody”, lecz tylko zmniejsza ryzyko wycieku. Proxy dopuszcza możliwość wycieku do zatwierdzonego odbiorcy. Audyt blokuje wyłącznie lukę obserwowalności. Nie sumujemy kontrolek do sztucznego wyniku procentowego bezpieczeństwa.

## Znane granice Etapu 0

- Analiza nie jest kompletnym modelem OWASP ani dowodem zgodności. Brak znaleziska nie oznacza bezpieczeństwa.
- Nie wyprowadzamy tranzytywnej osiągalności, dziedziczenia uprawnień, przepływów poprzez dowolną liczbę agentów ani uprawnień z tekstowych scope. R11 wymaga jawnego internet→host; `default_traffic` to opis, nie silnik firewall.
- R01 obejmuje wrażliwy data_store, odczyt bezpośredni lub przez jedno narzędzie i wysyłkę przez narzędzie communication/egress. Nie obejmuje automatycznie kanału zdalnego dostawcy modelu, odpowiedzi w czacie, płatności jako kanału danych ani każdego możliwego narzędzia sieciowego.
- R03 sprawdza jawny odczyt sekretu przez agenta; nie wyprowadza dostępu z uprawnień administratora lub współdzielonego hosta. Lokalizacja vault sama nie usuwa jawnego reads.
- R04 uznaje null/pustą/latest/main/* za brak przypięcia. Nie parsuje semver range ani nie weryfikuje podpisu; konkretny wpis wersji musi przejść przegląd treści.
- R07 konserwatywnie zakłada, że wejście może trafić do pamięci długoterminowej. Brak modelu osobnego procesu zapisu jest świadomym uproszczeniem i może powodować fałszywe alarmy.
- Tryb suggest nie usuwa automatycznie krawędzi calls. Aby odebrać możliwość działania, usuń krawędź; opis autonomii nie jest egzekwowaniem polityki.
- Kontrolki są deklaratywne, bez parametrów hostów, kwot i konkretnych zatwierdzających. Etap 3 sprawdza zachowanie funkcji biznesowych w grafie; ocena progów kwotowych nadal wymaga rozszerzenia schematu.
- Schema 1.0 jest jedyną wspieraną wersją; brak migracji historycznych projektów.

## Przechowywanie

SQLite: tabela `projects(id TEXT PRIMARY KEY, body TEXT NOT NULL)`. `body` to JSON po walidacji. Każdy odczyt również przechodzi walidację. PUT zastępuje cały dokument; brak historii i kontroli konfliktów edycji. Plik domyślnie `data/projects.sqlite3`, wykluczony z Git. JSON/YAML eksportuje także stan enabled każdej kontrolki.

Etap 3 dodaje tabelę `lesson_progress`: identyfikator i wersja lekcji, licznik prób, flaga wcześniejszego zaliczenia, daty UTC ostatniej próby i pierwszego zaliczenia, projekt ostatniej ocenionej próby oraz jej wynik JSON. Zapis wyniku i postępu jest jedną transakcją. Odczyt postępu nie zastępuje bieżącej oceny modelu. Późniejsze niepowodzenie nie kasuje wcześniejszego zaliczenia tej wersji; zmiana wersji lekcji rozpoczyna nowy postęp. Nie przechowujemy pełnej historii wszystkich prób ani osobnych profili uczniów.

## Ocena lekcji

Definicje lekcji i projekty bazowe pochodzą z katalogu serwera. Klient przesyła tylko projekt, nie warunki zaliczenia. Ocena korzysta z tego samego silnika co analiza na żywo i wymaga `active_severity.high == 0` oraz zaliczenia wszystkich kontroli biznesowych.

Kontrole wymagają zachowania ID i typów węzłów bazowych oraz relacji (typ, oba końce, zaufanie i rodzaj wejścia; ID relacji może się zmienić). Zachowywane pola: autonomia i pamięć agenta, klasa narzędzia i wymagane scope oraz jego MCP, rodzaj i wrażliwość danych, klasyfikacja strefy i strefa hosta. Dozwolone są dodatkowe elementy i uprawnienia, ale analiza nadal je ocenia w granicach obsługiwanych reguł. Dla obecnych lekcji włączona bramka `human_approval` narusza automatyczny przepływ.

To świadomie ograniczone ćwiczenia zabezpieczania zadanego grafu, nie dowolnego przeprojektowania architektury. Zmiana tożsamości, uwierzytelnienia, izolacji i pochodzenia MCP jest dozwolona. Zmiana wrażliwości danych na publiczne, wyłączenie pamięci, usunięcie wyjścia lub wymaganej delegacji nie spełnia zadania. Zachowanie funkcji jest oceniane strukturalnie: nie symulujemy czasu odpowiedzi, kwot ani rzeczywistego wykonywania narzędzi.


## Eksport wykonawczy

Etap 4 nie zmienia schematu Project 1.0. Tworzy osobny, jawnie ograniczony profil opisany w [LIVE.md](LIVE.md). Params kwoty/waluty i limitów należą do profilu, nie do deklaratywnych kontrolek. Manifest zachowuje analizę modelu i stan każdego przypięcia (implemented/disabled/not_implemented). Fingerprint obejmuje projekt, profil, przypięte obrazy i kod kontraktu, polityki oraz wykonania. Zmiana układu lub nazwy również tworzy nowy snapshot. Endpoint eksportu nie uruchamia kontenerów.
## Rozszerzenie: import Terraforma

Importer dodaje `identity` (konto usługi z `principal` i listą `roles`), opcjonalne `iam_roles` na krawędzi i `import_metadata` projektu (plan/stan, hash wejścia, mapped/unmapped, ostrzeżenia). Starsze projekty pozostają poprawne bez tych pól. Relacja `authenticates_via` dopuszcza host/proces → konto usługi; konto nie jest hostem i nie jest celem `runs_on`. `reads`/`writes` mogą pochodzić również od tożsamości, hosta lub MCP; `calls` może wskazywać usługę/host przy odwzorowaniu IAM. Wykonawczy profil demonstracyjny nadal wymaga jawnych narzędzi.

Pochodzenie opisuje źródło importu, nie aktualność grafu po edycji. `iam_roles` zachowuje źródłowe nazwy ról na połączonych relacjach. R12 analizuje listę ról tożsamości, więc usunięcie szerokiej roli w edytorze zmienia analizę. Nie importujemy wartości sekretów; `demo_value` ma wyłącznie stały znacznik DEMO. Pełny format i ograniczenia: [TERRAFORM.md](TERRAFORM.md).

## Schemat 1.1 — migracja i pochodzenie (Etap 7)

`Project.schema_version` ma obecnie wartość `1.1`. Odczyt dokumentu `1.0` migruje go w pamięci, bez zmiany semantyki grafu; nowe pola otrzymują wartości domyślne. Zapis i eksport zwracają `1.1`. Nie ma masowej modyfikacji zapisów SQLite; starszy projekt migruje się przy odczycie. Nieznane wersje są odrzucane.

Każdy NodeBase i Edge ma `provenance`: manual (domyślnie), tf_plan, tf_state, cai lub otel, oraz opcjonalny `tf_address` (1–300 znaków). `origin` w MCP nadal oznacza own/registry. Import Terraform przypisuje rodzaj źródła wszystkim odwzorowanym i wywnioskowanym elementom; syntetyczny Internet/klient nie ma adresu zasobu. Relacje dodane tylko przez YAML są manual.

Jedna krawędź może wynikać z kilku zasobów IAM oraz referencji usługi. `tf_address` wskazuje główne źródło, preferując IAM, a dodatkowe `tf_addresses` (do 200 adresów) zachowuje wszystkie źródła scalonej relacji. Pole jest potrzebne, ponieważ graf zabrania duplikatów tego samego typu/source/target. Role i adresy są zbiorami źródeł relacji, nie pełną tabelą role→nadanie. Ręczna zmiana wymaga przejrzenia źródeł; eksporter nie usuwa nic automatycznie.

`Edge.observed` jest opcjonalnym obiektem: `count` (dodatnia liczba całkowita do 10^12), `first_seen`, `last_seen` (daty z jawną strefą, w kolejności chronologicznej). To przygotowanie schematu dla etapu 9, bez importera OTel. ImportMetadata.source dopuszcza terraform/cai/otel; dotychczasowa semantyka kind plan/state pozostaje dla istniejącego importera. Właściwy kontrakt metadanych nowych importerów zostanie dopracowany w ich etapach.

Domyślne pola nowego schematu są pomijane wyłącznie przy obliczaniu starego fingerprintu wykonawczego, aby migracja nie unieważniała istniejącego laboratorium. Niedomyślne provenance/adresy/observed uczestniczą w fingerprintcie. Kontrolki i reguły ryzyka zachowują dotychczasową semantykę.

Źródła: https://developer.hashicorp.com/terraform/internals/json-format. `review_status: ai_draft`.


## Obserwacje OTel (Etap 9)

Importer nie tworzy uprawnień ani nowych węzłów: podgląd mapuje ślady na istniejący graf. Zastosowanie ustawia `Edge.observed` jako migawkę `count`, `first_seen`, `last_seen` (także próby zakończone odmową). Ponowny import zastępuje liczniki. Pochodzenie deklaracji i `ImportMetadata` Terraforma pozostają zachowane; raport w pamięci ma `source: otel` i hash pliku. Zapis projektu utrwala jedynie agregaty. Wersja modelu nadal 1.1. [Pełna semantyka i ograniczenia](OTEL.md).


## Stan CAI i widok warstw (Etap 10)

Graf stanu wykorzystuje istniejące `provenance: cai` oraz `ImportMetadata.source: cai`, `kind: state`. `tf_address` pozostaje tylko przy jawnym powiązaniu z istniejącym kodem. Widok porównawczy ma dodatkowe, nietrwałe listy `layers`; znaczniki niezmapowanych spanów OTel nie są nowym typem węzła modelu. Graf porównawczy jest tylko do odczytu, a wczytanie stanu zapisuje poprawny model 1.1. [Format i zakres porównania](CAI.md).
