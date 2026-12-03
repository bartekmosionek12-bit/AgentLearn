# Etap 10 — Cloud Asset Inventory i kandydaci dryfu

Data: 2026-12-03. Treści: `ai_draft`, szkic do weryfikacji. STOP po etapie 10.

## Zrobione

- Import plików CAI Asset JSON/JSONL, bez GCP, procesu `gcloud`, Terraform Cloud ani zmian w infrastrukturze. Dziewięć typów zasobów przechodzi przez istniejący mapper Terraforma: Cloud Run, service account, Storage, Firestore, Secret Manager, sieć, podsieć, connector i ograniczony firewall. Cloud Run obsługuje jawne wersje v1/v2.
- Wybrane resource-level `iamPolicy.bindings` korzystają z dotychczasowego katalogu ról. Brak automatycznego wnioskowania dla warunków, nieznanych ról i dziedziczenia.
- Jawny plik mapujący pełną nazwę CAI na istniejący adres Terraform. Typy i jednoznaczność są walidowane; podobne nazwy bez mapowania nie są łączone.
- Jeden graf porównawczy z przełącznikami KOD/STAN/ZACHOWANIE, kolorami pochodzenia i podświetlaniem różnic. Wczytanie stanu do edytora zachowuje `provenance: cai` oraz uruchamia dotychczasową analizę ryzyk.
- Znaleziska: w stanie, nie w kodzie; w kodzie, nie w stanie; różne pola konfiguracji/role/relacje; zachowanie spoza obu modeli. Importer OTel z etapu 9 działa na sumie grafów, zawsze w trybie bez treści. Nieznane elementy są znacznikami widoku, nie nowymi uprawnieniami.
- Kontrola Origin/Host, 1 MiB całego żądania, do 200 rekordów/zasobów po rozwinięciu IAM, 100 węzłów i 300 krawędzi łącznie. Niepełne strony i sprzeczne duplikaty są odrzucane. Payloady, zawartość sekretów i wartości środowiska nie są importowane.

## Uruchomienie

```powershell
docker compose up --build -d --wait
```

Na `http://127.0.0.1:8000` zaimportuj `tests/fixtures/cai/TEST_plan.json` przyciskiem Terraform, następnie **CAI / dryf**: `TEST_assets.json`, `TEST_bindings.json`, opcjonalnie `TEST_trace.json`. Kliknij **Porównaj warstwy**. [Pełna instrukcja, mapowanie, API i ograniczenia](../docs/CAI.md).

## Testy i dowody

- **230 testów Python zaliczonych**, w tym 16 nowych testów CAI; pełny przebieg z `ADR_TF_VALIDATE=1` i `ADR_CHECKOV_TEST=1`. Jedno istniejące ostrzeżenie deprecacji Starlette/AnyIO.
- **28/28 testów Playwright zaliczonych**. Po oględzinach zrzutu poprawiono niezależny kontekst React Flow w oknie porównania i jego szerokość; dwa testy CAI powtórzono, w tym sprawdzenie, czy wszystkie węzły mieszczą się w kadrze.
- Ruff (`adr scripts tests live_runtime`) i produkcyjny build Vite zaliczone. Aplikację przebudowano w Docker Compose.
- Testy obejmują wszystkie obsługiwane typy, Cloud Run v1/v2, pozytywne mapowanie firewall, IAM i zmianę ról, format JSONL, unmapped, brak zgadywania po nazwie, błędne powiązania, sprzeczne duplikaty, limity sumy grafów, brak sieci/procesów, brak odbijania wejścia oraz wszystkie trzy wymagane klasy różnic.
- Fikcyjna próbka: **10 węzłów i 5 krawędzi widoku**; 3 elementy tylko w stanie, 1 tylko w kodzie, 2 różnice konfiguracji, 1 relacja tylko w stanie, 1 znacznik zachowania poza modelem. Elementy pomocnicze sieci również są węzłami — liczby nie oznaczają liczby niezależnych zmian GCP.
- [Raport porównania](stage-10-drift.json), [zrzut trzech warstw](screenshots/stage-10-layers.jpg). Historyczne zrzuty wcześniejszych etapów przywrócono po testach.

## Zmiany istniejących elementów

Nie zmieniono modelu 1.1, silnika ryzyk ani implementacji mapowania Terraforma. Nowy adapter przygotowuje ograniczoną projekcję wejścia dla tego mappera i oznacza wynik jako CAI. API otrzymało `/cai/compare`; frontend — okno porównania, przycisk oraz poprawny opis pochodzenia CAI. Wspólne znaczniki źródła i podgląd importu odróżniają teraz CAI od Terraforma. Nie dodano zależności SDK ani nowych obrazów.

## Ograniczenia i niewykonane elementy

Różnice są **kandydatami dryfu**, nie dowodem ręcznej zmiany. Sprawdź czas, zakres, kompletność eksportu i uprawnienia eksportera. Brak zasobu może wynikać z braku mapowania; mapa sama jest deklaracją operatora. Porównujemy pola modelu, nie wszystkie właściwości usług GCP. Wspólny węzeł w widoku zachowuje wersję kodu; stan można wczytać osobno.

Pełne mapowanie wymaga rekordów Asset z `resource.data`. Wyniki `search-all-resources` bez konfiguracji są jawnie unmapped; nie rekonstruujemy danych z `additionalAttributes`. Nie dodano adaptera `analyze-iam-policy`, dziedziczenia IAM, deny policies ani pełnych efektywnych uprawnień. Cloud Run pomija referencje sekretów i niejawne wartości domyślne; raport ostrzega o ograniczeniu. Nieznane typy/wersje pozostają w raporcie.

Nie wykonujemy napraw dryfu, `terraform apply`, zmian IAM ani zdalnych operacji. Ślady obejmują również odmowy i mogą być niekompletne. Nie uruchomiono kolektora OTel na żywo, eksportu sieci/Model Armor/PAM ani wypełniania NIST/ISO/EU. Nie wykonywano pełnego potoku skanowania obrazów i nie deklarujemy zaliczenia jego bramki bezpieczeństwa. Dalsze prace wymagają osobnej akceptacji.

Źródła i szczegóły: [CAI.md](../docs/CAI.md), `content/cai.yaml`.
