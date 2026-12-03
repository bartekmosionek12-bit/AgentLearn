# Import śladów OpenTelemetry — Etap 9

Status: `ai_draft`, szkic do weryfikacji. Źródła i ograniczenia znajdują się również w `content/otel.yaml` i w panelu importu. Ślad jest niezaufaną deklaracją instrumentacji, nie atestacją działania usługi.

## Uruchomienie i demonstracja

1. Uruchom aplikację: `docker compose up --build -d --wait`.
2. Wczytaj projekt `tests/fixtures/otel/TEST_project.json` przez **Importuj projekt**.
3. Otwórz **Ryzyka → Ślady OTel**. Wybierz `TEST_multiagent.json`, `TEST_poisoned_readme.json` albo `TEST_broken.json` z tego samego katalogu.
4. Przejrzyj znaleziska, podświetl ścieżkę, odtwórz spany przyciskami lub suwakiem. Odtwarzanie przechodzi co 900 ms do następnego spanu według czasu rozpoczęcia; nie symuluje rzeczywistej długości operacji.
5. **Zastosuj obserwacje do grafu** ustawia liczniki na istniejących krawędziach. Etykieta `OTel ×N` odróżnia obserwowaną relację od samej deklaracji. **Zapisz projekt** utrwala wyłącznie agregaty, nie treść śladu.

Nowy import zastępuje poprzedni podgląd; zastosowanie zastępuje poprzednie liczniki. Nie sumuje ponownie tego samego pliku. Zmiana grafu wymaga ponownego importu. Zamknięcie zakładki usuwa podgląd z pamięci komponentu. Nie ma kolektora ani odbioru na żywo.

## Format i mapowanie

Obsługiwany jest OTLP JSON `ExportTraceServiceRequest`: `resourceSpans[].scopeSpans[].spans[]`, identyfikatory `traceId` (32 cyfry hex), `spanId` i `parentSpanId` (16 cyfr hex), czasy `startTimeUnixNano`/`endTimeUnixNano`, `attributes` w postaci `KeyValue`/`AnyValue`. Obsługiwane są wartości skalarne, tablice i listy klucz–wartość. Bajty są pomijane. Eksport Jaeger nie został dodany: opcjonalny drugi format nie jest potrzebny do zweryfikowania jednego kontraktu OTLP.

Standardowe atrybuty użyte przez adapter, sprawdzone w źródłach OTel i ADK:

| Atrybut | Zastosowanie |
| --- | --- |
| `service.name` | nazwa usługi; rezerwowe mapowanie węzła |
| `gen_ai.operation.name` | `invoke_agent`, `create_agent`, `execute_tool` |
| `gen_ai.agent.id`, `gen_ai.agent.name` | identyfikacja agenta |
| `gen_ai.tool.name` | identyfikacja narzędzia |
| `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result` | redagowane dane oraz porównanie fikcyjnych kanarków |

Konwencje GenAI mają status Development. ADK używa części tych atrybutów; nie obiecujemy obsługi wszystkich wersji i nazw jego spanów. Nieznane atrybuty zachowujemy po redakcji, bez wykonywania ich treści. Nie zgadujemy operacji z dowolnej nazwy spanu.

Własne adnotacje AgentLearn, **nie standard OTel**, dodawane jako atrybuty spanów:

| Atrybut | Znaczenie |
| --- | --- |
| `adr.node.id` | jawny cel operacji; błędna wartość nie przechodzi na mapowanie rezerwowe |
| `adr.source.id` | źródło relacji; w przeciwnym razie agent narzędzia lub najbliższy zmapowany przodek |
| `adr.resource.id`, `adr.identity.id` | dodatkowe zasoby/tożsamości podświetlane na grafie |
| `adr.relation` | `calls`, `reads`, `writes`, `delegates_to`, `authenticates_via`, `receives_input_from` |
| `adr.input.trust` | `untrusted` oznacza niezaufane wejście |
| `adr.input.kind` | opis pochodzenia wejścia, np. document; zachowywany jako atrybut |
| `adr.tool.class` | rezerwowa klasa narzędzia, jeśli nie udało się znaleźć narzędzia w modelu |
| `adr.outcome` | opis wyniku emitowany przez symulator |
| `traceparent` | opcjonalny zapis przychodzącego nagłówka W3C w atrybucie; adapter obsługuje wersję `00` |

Przykład atrybutów wywołania:

```json
[
  {"key":"gen_ai.operation.name","value":{"stringValue":"execute_tool"}},
  {"key":"gen_ai.agent.name","value":{"stringValue":"am-code"}},
  {"key":"gen_ai.tool.name","value":{"stringValue":"read_file"}},
  {"key":"adr.input.trust","value":{"stringValue":"untrusted"}}
]
```

Mapowanie wymaga jednoznacznego dopasowania ID, nazwy lub `tf_address` istniejącego węzła. Nie tworzy zasobów ani uprawnień. Gdy adnotacja relacji nie istnieje, typy węzłów pozwalają rozpoznać delegację, wywołanie, uwierzytelnienie lub jawny odczyt. Pozostałe przypadki wymagają adnotacji. Aby obserwować dostęp do zasobu/tożsamości, wyemituj osobny span z tym celem i relacją; dodatkowe identyfikatory jedynie podświetlają węzły.

Rodzic jest wyszukiwany po parze `(traceId, parentSpanId)` między wszystkimi usługami w pliku. `traceparent` może uzupełnić brak rodzica; sprzeczność powoduje znalezisko. Nie łączymy różnych trace ID po podobnej nazwie lub czasie. Cykle i duplikaty są odrzucane. Brak rodzica lub wiele korzeni oznacza lukę/niejednoznaczność obserwowalności; przyczyną może być również sampling lub częściowy eksport. Nie da się wykryć wszystkich zgubionych kontekstów bez zewnętrznych dowodów. `links` nie tworzą relacji rodzic–dziecko.

## Znaleziska i interpretacja

- **Unmapped**: cel albo wywołujący narzędzia nie został jednoznacznie odnaleziony w grafie.
- **Użycie niezadeklarowane**: rozpoznana relacja nie istnieje w grafie. Ostrzeżenie dotyczy również próby zablokowanej przez politykę. Nie powstaje automatyczna krawędź przyznająca dostęp.
- **Uprawnienie bez obserwacji**: w tym pliku brak spanu odpowiadającego deklaracji. To kandydat do przeglądu, nie rekomendacja natychmiastowego odebrania roli. Przycisk otwiera eksport IAM etapu 7; zawężenie/usunięcie pozostaje zmianą ręczną. Brak spanu nie pozwala ustalić, która rola IAM była użyta.
- **Kandydat przejęcia sterowania**: niezaufane wejście zakończyło się przed późniejszą operacją write/destructive/egress/communication w tym samym śladzie i powiązanym kontekście (wspólny przodek lub agent). Raport podświetla oba końce i wskazuje istniejące R01/R02 oraz guardrails/tool_policy/human_approval/egress_proxy. Jest to heurystyka kolejności, nie dowód intencji ani skuteczności zabezpieczenia.
- **Kanarek**: ten sam znacznik `TEST_CANARY_*` występuje w wyniku odczytu i argumentach późniejszego narzędzia w powiązanym kontekście. To deterministyczny dowód zawartości śladu, nie dostarczenia danych na zewnątrz. Próbka z README używa tylko neutralnej instrukcji i domeny `.invalid`.

`observed.count` liczy spany prób operacji, w tym błędy/odmowy. `first_seen`/`last_seen` obejmują ich okno czasowe. Statusy spanu `ok`, `error` i `unset` są prezentowane osobno. Podwójna instrumentacja klienta i serwera może zawyżyć licznik; nie utożsamiaj go z liczbą unikalnych operacji biznesowych. Import nie zmienia `provenance` deklarowanych krawędzi ani pochodzenia Terraform projektu.

## Prywatność i limity

Redakcji nie można wyłączyć. Domyślnie obejmuje wartości pod nazwami wskazującymi sekrety/poświadczenia, e-maile, Bearer, JWT, rozpoznawalne prefiksy tokenów, klucze prywatne i zapisy token/password/secret/api-key. Obejmuje nazwy, atrybuty zasobów i spanów oraz zdarzenia. To redakcja wzorcowa, nie gwarancja wykrycia dowolnego sekretu. Tryb **bez treści** zwraca pusty zestaw atrybutów/zdarzeń; zachowuje redagowane nazwy i strukturę. Analiza kanarków jest wykonywana w pamięci, również w tym trybie, bez ujawniania ich wartości.

`POST /otel/import` przyjmuje `{project, trace: "tekst OTLP JSON", content_mode: "redacted" | "none"}`. Całe żądanie do 1 MiB, graf do 100 węzłów/300 krawędzi, maksymalnie 500 spanów, 128 atrybutów lub zdarzeń na obiekt, 12 poziomów zagnieżdżenia wartości i 1000 znalezisk. Większy eksport należy podzielić, zachowując kontekst rodziców. Błędy API nie odbijają wejścia. Importer nie łączy się z siecią, nie uruchamia procesów i nie zapisuje surowych danych do bazy ani plików.

## Symulator

Nowy eksport ZIP laboratorium zawiera `telemetry.py`. W rozpakowanym laboratorium:

```powershell
docker compose --profile tools build simulator
docker compose --profile tools run --rm simulator
```

Plik `results/traces.otlp.json` zawiera korzeń przebiegu i spany scenariuszy narzędziowych. Nie zawiera bearerów, argumentów, odpowiedzi ani promptów. Obejmuje obserwację klienta symulatora, nie pełne wewnętrzne spany gateway/OPA/MCP. Testy braku tożsamości, zduplikowanych JSON i izolacji sieci nadal są w `report.json`; nie są przedstawiane jako kompletne ślady narzędzi. `TEST_simulator.otlp.json` pochodzi z rzeczywistego lokalnego przebiegu: 31/31 sprawdzeń, 16 spanów, cztery odwzorowane relacje narzędziowe. Eksporter używa biblioteki standardowej Pythona i istniejącego przypiętego obrazu, bez nowej zależności SDK.

## Źródła sprawdzone przy implementacji

- [OTLP i kodowanie JSON](https://opentelemetry.io/docs/specs/otlp/)
- [GenAI agent spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)
- [GenAI execute tool](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/execute-tool.md)
- [Instrumentacja ADK](https://github.com/google/adk-python/blob/main/src/google/adk/telemetry/tracing.py)
- [W3C Trace Context](https://www.w3.org/TR/trace-context/)

Na później: odbiór OTLP na żywo wymaga osobnej zgody. Etap 10 (CAI i dryf) nie jest częścią tego importera.
