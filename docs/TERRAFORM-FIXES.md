# Etap 7 — propozycje IAM i porównanie planów

Eksporter działa offline na modelu grafu. Tworzy podgląd i osobny `security_fixes.tf`. Nie odczytuje ani nie modyfikuje plików `.tf` użytkownika, nie uruchamia Terraforma i nigdy nie wykonuje zmian w chmurze.

## Użycie

1. Zaimportuj JSON `terraform show -json` i opcjonalny YAML adnotacji.
2. W panelu ryzyk wybierz znalezisko z kontrolką `infrastructure`, np. R12, a następnie **Eksportuj poprawki**.
3. Przejrzyj podgląd IAM, zakres ról, ostrzeżenia i adresy źródłowe. Pobierz osobny plik. Przycisk dotyczy możliwości przeglądu infrastruktury; etap 7 generuje wyłącznie obsługiwane propozycje IAM, nie każdą kontrolkę infrastruktury.
4. Ręcznie zdecyduj, które nadania są potrzebne. Sprawdź, czy istniejący kod już zarządza tym nadaniem. Własne pliki edytujesz samodzielnie.
5. W swoim środowisku wykonaj `terraform plan`, potem `terraform show -json plan.tfplan > after.json`. Platforma nie wykonuje tych poleceń.
6. W tym samym podglądzie wybierz **Plan po zmianie JSON**, te same adnotacje i **Porównaj przed / po**. Wynik pokazuje znaleziska, które zniknęły, pozostały (także zmianę statusu) i nowe. Bieżący graf nie jest zastępowany.

CLI:

```powershell
.\.venv\Scripts\python.exe -m adr.cli terraform-import tests/fixtures/terraform/TEST_gcp_plan.json --output data/TEST_before.json
.\.venv\Scripts\python.exe -m adr.cli terraform-fixes data/TEST_before.json --output data/TEST_security_fixes.tf --import-report data/TEST_fixes_report.json
```

Eksport CLI otwiera wynik w trybie tworzenia nowego pliku (`x`); istniejący plik nie zostanie nadpisany. Kolejne uruchomienie wymaga nowej nazwy. UI pobiera plik przez mechanizm przeglądarki — miejsce zapisania wybiera użytkownik/przeglądarka.

Nowe API: `POST /terraform/fixes` z projektem i `POST /terraform/compare` z `{before, after}`. Limit każdego żądania 1 MiB, limit każdego grafu 100 węzłów / 300 krawędzi, dotychczasowe kontrole Origin/Host. Endpointy nie zapisują wyników ani surowych planów. Istniejący `/terraform/import` zachowuje swoje wcześniejsze limity; porównanie odrzuca zbyt duże dwa grafy z jasnym komunikatem.

## Dlaczego tylko member

`google_*_iam_member` zarządza pojedynczym członkiem dla roli i zachowuje innych. `google_*_iam_binding` zarządza listą członków dla konkretnej roli, a `google_*_iam_policy` całą polityką zasobu. Te dwa ostatnie typy mogą odebrać dostęp; generator ich nie emituje. Także member może kolidować z istniejącym binding dla tej samej roli lub policy — przed użyciem sprawdź sposób zarządzania IAM.

Obsługiwane propozycje wynikające z bezpośrednich relacji tożsamość → zasób:

| Cel i relacja | Kandydat do ręcznego przeglądu |
|---|---|
| Storage, reads | storage.objectViewer |
| Storage, writes | storage.objectCreator — tylko tworzenie nowych obiektów |
| Secret Manager, reads | secretmanager.secretAccessor |
| Cloud Run v2, calls | run.invoker |

Role i typy zasobów generatora są danymi w `content/terraform-fixes.yaml`. Relacja writes nie rozróżnia tworzenia, aktualizacji i usuwania. ObjectCreator nie wystarczy do dwóch ostatnich operacji; propozycja nie obiecuje zachowania funkcji aplikacji. Relacje z szerokich ról Terraform są projekcją uprawnień, nie dowodem potrzeby biznesowej. Eksporter nie nadaje automatycznie żadnych ról.

Jeśli w relacji już jest proponowana rola, generator nie tworzy drugiego zasobu dla tego nadania. Zasoby root odwoływane są przez `tf_address` (także indeks count / for_each). Nie wolno odwoływać się z root do wewnętrznego zasobu modułu potomnego: taki przypadek dostaje instrukcję zmiany wewnątrz modułu lub wystawienia output. Adresy są walidowane jako ograniczone odwołania, nigdy dowolny HCL. Znaki interpolacji w indeksach tekstowych są escapowane. Etykiety i nazwy z importu nie są wklejane do kodu.

Elementy ręczne bez `tf_address`, uczestniczące w obsługiwanym nadaniu, tworzą nowe zasoby: konto usługi, bucket lub metadane sekretu. Nazwy są stabilne, z prefiksem `am_` i komentarzem; projekt oraz globalnie unikalna nazwa bucketa wymagają podania przez operatora. Przykładowa lokalizacja bucketa EU wymaga przeglądu. Nie generujemy wersji ani wartości sekretu. Inne typy, np. Firestore i nowe Cloud Run wymagające obrazu, dostają instrukcję ręczną — graf nie zawiera wystarczającej konfiguracji, by bezpiecznie wygenerować cały zasób.

## Zawężenie i kontrolki poza IAM

Dodanie roli węższej nie usuwa roli editor/owner. R12 generuje osobną instrukcję przejrzenia źródłowych nadań i ręcznej zmiany kodu. Krawędź może łączyć role z kilku zasobów IAM: lista adresów obejmuje wszystkie źródła i wymaga wskazania, które nadaje szeroką rolę. Nie generujemy destroy, removed, poleceń usuwania ani modyfikacji istniejącego binding/policy.

Kontrolki `application` i `organizational` są raportowane w osobnej sekcji, także gdy wynik analizy dopiero wskazuje ich brak. Kontrolki zadeklarowane w grafie nie są uznawane za egzekwowane. Pozostałe kontrolki infrastruktury, takie jak sieć, sandbox czy broker, nie są realizowane przez eksport IAM.

Porównanie dopasowuje znaleziska po regule oraz tożsamościach zasobów/typach w ścieżce, niezależnie od identyfikatora projektu. To porównanie modeli, nie pomiar wdrożenia. Usunięcie zasobu, brak mapowania lub zmiana adnotacji może usunąć znalezisko bez poprawy bezpieczeństwa. Widok pokazuje ostrzeżenia i unmapped planu po zmianie. „Zniknęło” oznacza brak dopasowania reguły, a nie jedynie stan mitigated.

## Walidacja offline

Tester używa Terraform **1.14.0** (tag i digest w `tests/terraform-validator/Dockerfile`) oraz Google **7.12.0** dla linux/amd64. ZIP providera ma przypięty SHA-256 i jest umieszczany w lokalnym mirrorze podczas przygotowania obrazu. Żaden provider nie jest pobierany w trakcie importu ani testów walidacji.

Jednorazowe przygotowanie obrazu testowego (pobranie z internetu, poza aplikacją):

```powershell
New-Item -ItemType Directory -Force data/terraform-validator
curl.exe --fail --location --output data/terraform-validator/provider.zip https://releases.hashicorp.com/terraform-provider-google/7.12.0/terraform-provider-google_7.12.0_linux_amd64.zip
Copy-Item tests/terraform-validator/* data/terraform-validator/
docker build -t adr-terraform-validator:1.14.0-google7.12.0 data/terraform-validator
$env:ADR_TF_VALIDATE='1'
.\.venv\Scripts\python.exe -m pytest tests/test_terraform_fixes.py -q
```

Dockerfile sprawdza SHA ZIP. Test rozwiązuje obraz do niezmiennego lokalnego image ID i uruchamia kontener z `--network none`, bez capabilities, read-only i tylko `/tmp` do zapisu. Kod jest kopiowany z montowania read-only do katalogu tymczasowego; `init -backend=false`, `fmt -check` i `validate` nie używają GCP. Dane referencyjne są fikcyjnym stubem deklaracji istniejących zasobów, nie odtworzeniem całego pliku `.tf` użytkownika. Walidacja potwierdza składnię i schemat providera, nie poprawność biznesową planu.

Bez `ADR_TF_VALIDATE=1` trzy testy kontenerowe są jawnie pomijane; pełna weryfikacja etapu używa tej flagi. Brak obrazu przy włączonej fladze powoduje błąd, nie pominięcie.

## Na później

Sieć/ingress/egress, Model Armor i PAM (JIT): niezaimplementowane. Przed rozpoczęciem trzeba sprawdzić w aktualnej dokumentacji Google provider dostępność i semantykę zasobów. Policy packs, OTel oraz CAI/dryf to odrębne etapy 8–10 wymagające kolejnych akceptacji.

Źródła: https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/storage_bucket_iam, https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/cloud_run_v2_service_iam, https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/secret_manager_secret_iam, https://developer.hashicorp.com/terraform/cli/commands/validate, https://developer.hashicorp.com/terraform/cli/config/config-file#provider-installation.

`review_status: ai_draft` — szkic do weryfikacji.
