# Policy packs — Etap 8

Status treści: `ai_draft`, szkic do weryfikacji. Wynik pokazuje pokrycie kontrolek technicznych; nie jest certyfikacją ani oceną zgodności prawnej.

W edytorze wybierz **Ryzyka → Packi**, zaznacz baseline i/lub OWASP Agentic 2026, następnie **Zastosuj packi**. Rozwiń kontrolkę, aby zobaczyć reguły, instrukcje, źródła i podświetlić ścieżki grafu. Przycisk eksportu IAM otwiera podgląd z etapu 7. Niczego nie wdraża. Zmiana projektu lub wyboru packów ukrywa poprzedni wynik do ponownej oceny.

`satisfied` oznacza brak aktywnego dopasowania reguł w zadeklarowanym zakresie modelu. Nie dowodzi egzekwowania zabezpieczeń. `unsatisfied` obejmuje również ryzyko tylko obniżone. `manual` oznacza brak automatycznej reguły lub zasobów w zakresie. ASI08–ASI10 pozostają ręczne. Macierz OWASP × packi korzysta ze wspólnych reguł: dwie komórki nie stanowią dwóch niezależnych dowodów.

Baseline obejmuje najmniejsze uprawnienia IAM, lethal trifecta, separację tożsamości, sekrety w vault i audyt. Pack Agentic zawiera wyłącznie ASI01–ASI10 z `content/frameworks.yaml`. Nie dodano packa LLM, identyfikatorów ATLAS ani treści norm prawnych. NIST AI RMF, ISO 42001 i EU AI Act są pustymi, wyłączonymi w UI szkieletami.

## Format YAML

Packi są plikami repozytorium w `content/packs/`, nie wykonywalnymi uploadami. Minimalny przykład autorskiego baseline:

```yaml
id: example-baseline
name: Przykład techniczny IAM
version: '1.0'
framework: baseline
source: https://cloud.google.com/iam/docs/roles-overview
sources: [https://cloud.google.com/iam/docs/roles-overview]
review_status: ai_draft
controls:
  - id: EXAMPLE-IAM
    description: Najmniejsze uprawnienia IAM
    rules: [R12]
    controls: [iam_least_privilege]
    applies_to: [identity]
    enforcement_level: infrastructure
    fix: Sprawdź dowody i użyj podglądu poprawek IAM z etapu 7.
    sources: [https://cloud.google.com/iam/docs/roles-overview]
    review_status: ai_draft
```

`rules` wskazuje istniejące reguły katalogu, `controls` — dostępne zabezpieczenia, `applies_to` — typy węzłów. Pusta lista reguł wymusza ocenę ręczną. Poziomy egzekwowania: `infrastructure`, `application`, `organizational`; konkretne poprawki zachowują własne poziomy. Identyfikatory frameworków należy brać z rejestru, nie z tego przykładu. Po zmianie plików zrestartuj API (katalog jest cache'owany).

`GET /packs` zwraca katalog. `POST /packs/evaluate` przyjmuje `{project, packs: ["baseline"], checkov?: report}`; limit 1 MiB, graf 100 węzłów/300 krawędzi. Ocena nie zapisuje projektu ani nie uruchamia procesów. Wykorzystuje istniejący matcher grafu. Rego laboratorium ocenia pojedyncze akcje runtime; nie ma kontraktu oceny całego grafu, więc nie jest tutaj sztucznie wywoływane.

## Checkov: ten sam plan, offline

Przygotuj JSON przez `terraform show -json`, poza aplikacją. Sam importer nie czyta `.tf`. Pobierz wcześniej obraz przypięty w `pipeline/tools.json`, a następnie:

```powershell
.\.venv\Scripts\python.exe -m scripts.checkov_scan tests/fixtures/terraform/TEST_gcp_plan.json --output data/TEST_checkov.json
```

CLI uruchamia kontener bez sieci, z jednym plikiem planu zamontowanym tylko do odczytu, bez poświadczeń GCP i bez Docker socket wewnątrz kontenera. Kod wyjścia: 0 — wszystkie kontrole przeszły; 1 — znaleziska, pominięcia lub brak pełnego wyniku; 2 — błąd skanu. API nigdy nie uruchamia skanera.

Zaimportuj ten sam plan do edytora, a w **Packi → Checkov / polityki GCP** wybierz raport JSON i zastosuj packi. Raport zawiera tylko identyfikatory kontroli, statusy, adresy Terraform, hash planu oraz metadane skanera. Surowe wyniki Checkov mogą zawierać wartości planu, dlatego nie są zapisywane. Nie podawaj prawdziwych sekretów w planach szkoleniowych.

Powiązanie wymaga identycznego SHA-256 tekstu JSON po dekodowaniu UTF-8/BOM; formatowanie i końce linii mają znaczenie. Stan Terraform oraz raport innego planu nie są akceptowane jako dopasowany dowód. Mapowanie korzysta z `tf_address` i `tf_addresses`, również na krawędziach IAM. Brak mapowania jest widoczny, nie usuwa wyniku.

Upload raportu jest niezaufaną deklaracją, bez weryfikacji podpisu. Hash wiąże dane z planem, nie potwierdza autentyczności skanu. Kontrole `CKV_GCP_*` nie oznaczają pełnego pokrycia CIS Google Cloud. Nie przepisujemy ani nie tworzymy własnych kontroli CIS. Checkov 3.2.495 przypięty digestem zgłasza wewnętrznie wersję 3.2.494; obie informacje zachowujemy.

Źródła: [skanowanie planów](https://www.checkov.io/7.Scan%20Examples/Terraform%20Plan%20Scanning.html), [CLI](https://www.checkov.io/2.Basics/CLI%20Command%20Reference.html), rejestr `content/frameworks.yaml` i źródła poszczególnych packów.
