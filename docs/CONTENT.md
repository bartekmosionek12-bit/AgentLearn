# Rozszerzanie treści i reguł

Treści są zwykłym YAML UTF-8. `content/risks/*.yaml`, `content/controls/*.yaml`, `content/node_types/*.yaml`, `templates/*.yaml`. Katalog ładuje się przy pierwszym użyciu, jest cache'owany; po edycji uruchom ponownie API/CLI. Nie trzeba zmieniać Pythona, aby dodać opis, kontrolkę lub regułę używającą istniejących typów i operatorów. Nowy rodzaj atrybutu/relacji wymaga rozszerzenia walidowanego modelu.

Od Etapu 1 `content/edge_types/*.yaml` opisuje relacje, ich kierunek i dozwolone typy końców. Pole `defaults` w node_types zawiera wartości startowe formularza. Opisy i listy kontrolek w UI pochodzą z katalogu; struktura formularzy pochodzi z JSON Schema. Zmiana treści w obrazie Docker wymaga ponownego build, ponieważ katalog jest kopiowany do obrazu, a nie montowany z hosta.

Każdy opis edukacyjny zawiera `id`, `title`, `description`, `sources`, `review_status`; katalogi mają także `tradeoffs`. Kontrolka ma `interrupts` i `targets`. Reguła dodatkowo: `severity`, `patterns`, `mitigations`, `limitations`, `owasp`. Szablon ma opis w `education`. Nie zmieniaj `ai_draft` na `reviewed` bez rzeczywistego przeglądu merytorycznego.

Przykład minimalnego wzorca — jawny odczyt sekretu:

```yaml
patterns:
  - nodes:
      a:
        type: [agent]
      s:
        type: [secret]
    edges:
      - alias: read
        source: a
        type: reads
        target: s
mitigations:
  - all:
      - control: secret_broker
        target: s
    effect: block
```

W `type` węzła można podać kilka typów albo pominąć pole (dowolny typ). `where` jest mapą ścieżek pól do operatorów:

```yaml
where:
  attributes.sensitivity:
    in: [pii, secrets, financial]
```

Krawędź `receives_input_from` może filtrować `trust: {eq: untrusted}`. `equal: [[t.attributes.server, m.id]]` łączy narzędzie z konkretnym MCP. Alias krawędzi jest równie dobrym `target` kontrolki jak alias węzła. Nie używaj tych samych aliasów dla węzłów i krawędzi.

`effect: reduce` obniża wysokie ryzyko do średniego. `effect: block` wymaga mocnego uzasadnienia: ma neutralizować dokładnie badany brak. Heurystyki, podpis i allowlista nie dowodzą, że komponent lub dozwolony odbiorca są bezpieczni. Nie przypisuj im block bez zmiany definicji badanej ścieżki.

Przy nowej regule dodaj test w `tests/test_engine.py`: konfiguracja wywołująca ryzyko → kontrolka → brak aktywnego ryzyka lub obniżony poziom → wyłączenie kontrolki przywraca wynik. Test `test_every_catalog_rule_has_regression_case` pilnuje pokrycia każdej reguły. Dodaj również przypadek, który nie powinien pasować (brak wymaganej krawędzi lub kontrolka na innym celu).

Mapowania mają wersję w ID, np. `ASI03:2026`, `LLM02:2025`. Źródłem identyfikatorów są oficjalne strony OWASP wskazane w `frameworks.yaml`. Sama poprawność ID nie potwierdza poprawności mapowania konkretnej reguły. Nie kopiuj identyfikatorów MITRE ATLAS z pamięci. Brak weryfikacji oznacz jako TODO, nie zgaduj.

Treści opisów są autorskimi szkicami edukacyjnymi, nie przepisanymi rozdziałami OWASP. Audyt w R10 mapujemy do ryzyka nadużycia narzędzi jako aspekt wykrywalności, nie jako osobną pozycję Top 10. To wymaga oceny człowieka.

## Lekcje

`content/lessons/*.yaml` zawiera uporządkowane lekcje: `id`, `version`, `title`, `difficulty`, `objective`, listę `requirements`, wskazówkę `hint`, omówienie `debrief`, `alternatives`, `autonomous_workflow`, `sources`, `review_status` oraz pełny projekt `project`. Dodanie lekcji wykorzystującej obecny model nie wymaga nowego kodu UI. Po zmianie kryteriów lub szablonu zwiększ `version`, aby stare zaliczenie nie było przedstawiane jako zaliczenie nowego zadania.

Wymagania tekstowe muszą odpowiadać kontrolom z `adr/lessons.py`: zachowanie bazowych elementów, relacji i pól biznesowych oraz opcjonalnie brak aktywnej bramki człowieka. Nie wpisuj wymagań kwotowych, terminów ani parametrów, których silnik nie weryfikuje. Nowy rodzaj warunku wymaga rozszerzenia oceny i testów. Schemat projektów pozostaje w wersji 1.0.

Każda lekcja powinna startować z co najmniej jednym wysokim ryzykiem i mieć sprawdzone rozwiązanie, które zachowuje funkcje oraz redukuje wysokie ryzyka do zera. Dodaj test pustego grafu, prób usunięcia wymaganej funkcji i poprawnego wariantu alternatywnego. Referencyjne warianty pięciu lekcji znajdują się w `tests/test_lessons.py`; nie stanowią jedynej akceptowanej odpowiedzi.


## Profil wykonania

`content/live-profile.yaml` opisuje parametry i zakres kontrolek. `content/live-scenarios.yaml` definiuje przypadki testowe, klasy narzędzi, modyfikacje argumentów i oczekiwaną kategorię decyzji. Treści mają sources i review_status. Eksporter kopiuje te dane do manifestu oraz JSON symulatora. Nowe klasy kontraktu lub mechanizmy egzekwowania wymagają kodu w live_runtime i testów; nie wystarczy zmienić opis unsupported na implemented. Zmiana profilu lub implementacji zmienia fingerprint wiążący zgodę, politykę i dowody.
## Rozszerzenie katalogu dla Terraforma

`content/terraform.yaml` zawiera opisy i jawne mapowanie nazw ról IAM na relacje i typy zasobów. Wzorce ryzyka obsługują dodatkowo `contains_any` dla list, np. `attributes.roles`. Reguły R12–R14 opisują szerokie role IAM, sekret z egress i publiczny ingress. Mają źródła Google, status `ai_draft` i puste listy mapowań OWASP zamiast zgadywanych identyfikatorów. R01 obejmuje również bezpośrednie wyjście agenta. Etykiety i YAML importu są opisane w [TERRAFORM.md](TERRAFORM.md).

## Miejsce egzekwowania kontrolek (Etap 7)

Wszystkie 14 kontrolek wymagają `enforcement_level`; katalog odrzuca brak/nieznaną wartość. To klasyfikacja głównego mechanizmu, nie dowód wdrożenia.

- infrastructure: agent_identity, iam_least_privilege, segmentation, egress_proxy, sandbox, secret_broker — infrastruktura tożsamości, IAM, sieć, izolacja i broker.
- application: human_approval, tool_policy, guardrails, memory_provenance, delegation_scope, limits, audit — logika i zdarzenia aplikacji/gatewaya.
- organizational: supply_chain — proces przypinania, weryfikacji i dopuszczania dostaw; może być technicznie realizowany przez CI, lecz nie wynika z samego nadania IAM.

Audit ma komponent infrastrukturalny (transport, retencja, magazyn), ale w tym modelu dotyczy logowania semantycznych wywołań narzędzi. Dlatego główna klasyfikacja to application; Terraform sam nie doda brakujących zdarzeń aplikacji. Klasyfikacja nie zamienia dotychczasowego statusu implemented/not_implemented laboratorium.

Eksport IAM i opisy ograniczeń znajdują się w `content/terraform-fixes.yaml`. Sieć, Model Armor i PAM są jedynie kierunkami dalszych prac, bez generowania kodu.

Źródła: https://www.openpolicyagent.org/docs/rest-api, https://cloud.google.com/iam/docs/roles-overview. `review_status: ai_draft`.
