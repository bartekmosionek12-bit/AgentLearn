# Etap 7 — schemat 1.1 i eksport poprawek IAM

Data: 2026-11-30. Zrealizowano etap 7; etapy 8–10 nie zostały rozpoczęte.

## Co zrobiono

- Schemat **1.1** z automatycznym odczytem projektów 1.0. Nowe pola provenance i tf_address na węzłach/krawędziach, opcjonalne observed na krawędzi oraz źródła cai/otel w metadanych.
- Wszystkie 14 kontrolek otrzymało enforcement_level. Audit sklasyfikowano jako application: magazyn/retencja mają część infrastrukturalną, ale samo wdrożenie magazynu nie tworzy zdarzeń wywołań narzędzi. Supply chain opisuje proces dopuszczania zależności, więc ma główną klasyfikację organizational.
- Importer Terraform zachowuje tf_plan/tf_state i adres źródłowy. Dla scalonych relacji dodatkowa lista tf_addresses przechowuje wszystkie źródła, których nie da się zachować w jednym polu bez utraty informacji. Główny adres preferuje źródło IAM.
- Czysty, offline generator propozycji IAM i instrukcji ręcznej zmiany ról. Tylko IAM member; brak generowania policy/binding, usuwania zasobów i wykonywania zmian. Odwołania root przez tf_address, indeksy count/for_each; niebezpieczne wyrażenia odrzucane. Moduły potomne wymagają zmiany wewnątrz modułu lub output.
- Nowe zasoby dla ręcznie dodanych kont usług, bucketów i metadanych sekretów uczestniczących w obsługiwanych nadaniach. Nie są kopiowane wartości sekretów.
- Osobny plik security_fixes.tf, podgląd przed pobraniem, „dlaczego” i sekcja kontrolek do wdrożenia w aplikacji/procesie. CLI odmawia nadpisania istniejącego pliku.
- Porównanie nowego planu przed/po: zniknięte, pozostałe i nowe znaleziska, ze zmianami statusu oraz ostrzeżeniami importu. Nie zastępuje bieżącego grafu.

## Jak uruchomić

http://127.0.0.1:8000/ → **Terraform** → wczytaj `tests/fixtures/terraform/TEST_gcp_plan.json` → wybierz **R12** w panelu ryzyk → **Eksportuj poprawki**. Podgląd daje 2 propozycje addytywnych nadań oraz osobne instrukcje ręczne.

Do porównania wybierz `TEST_gcp_plan_after.json`. W tym przykładzie bez YAML adnotacji **znikają 2 znaleziska (R12 i jedno dopasowanie R01), pozostaje 7, brak nowych**. R12 znika dzięki ręcznej zmianie nadania w fikcyjnym planie „po”, a nie przez samo dodanie member ani deklarację kontrolki. Usunięcie szerokiej roli odbiera też część dotychczasowego dostępu do Firestore — zachowanie potrzebnych funkcji aplikacji wymaga osobnego sprawdzenia.

Instrukcja CLI, API, przygotowania walidatora i ograniczenia: [TERRAFORM-FIXES.md](../docs/TERRAFORM-FIXES.md). Model i klasyfikacja kontrolek: [MODEL.md](../docs/MODEL.md), [CONTENT.md](../docs/CONTENT.md).

## Walidacja

- **179 testów pytest przeszło**, w tym migracja, zgodność fingerprintu starego laboratorium, pola obserwacji, pochodzenie/scalone źródła IAM, snapshot kodu, R12 przed/po, bezpieczeństwo adresów, brak nadpisywania, limity i Origin.
- Test zakazu połączeń sieciowych i subprocess podczas importu zachowany; dodatkowy test obejmuje importer wraz z generatorem i porównaniem.
- **3 testy kontenerowe** wykonały `terraform fmt -check` i `terraform validate`: istniejące odwołania, nowe konto/bucket oraz nowe konto/sekret. Terraform **1.14.0**, Google provider **7.12.0**, obraz bazowy z digestem i ZIP providera z SHA-256. Właściwe testy miały `--network none`, brak uprawnień root/capabilities, input read-only i katalog tymczasowy; provider był przygotowany w obrazie wcześniej.
- **22 testy Playwright przeszły**: regresja etapów 0–6/importu oraz podgląd, pobranie pliku, porównanie planów i próba HTML w niezaufanym adresie zasobu. Kod HTML pozostał tekstem, nie został wykonany ani wyeksportowany do HCL.
- Ruff, build Vite, przebudowa aplikacji Docker i kontrola healthy przeszły. Pozostało wcześniejsze ostrzeżenie deprecacji Starlette/AnyIO.
- Zrzuty interfejsu przejrzano wizualnie.

Dowody: [podgląd i instrukcje JSON](stage-7-fixes.json), [porównanie JSON](stage-7-comparison.json), [snapshot HCL](../tests/fixtures/terraform/TEST_security_fixes.tf), [podgląd UI](screenshots/stage-7-preview.jpg), [porównanie UI](screenshots/stage-7-comparison.jpg).

Pełne testy z walidatorem:

```powershell
$env:ADR_TF_VALIDATE='1'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check adr tests scripts live_runtime
cd frontend
npm run test:e2e -- --trace off
```

Bez flagi ADR_TF_VALIDATE trzy testy kontenerowe są jawnie pomijane. Przy fladze brak obrazu jest błędem. Do regresji uruchomionego laboratorium ustaw LIVE_RANGE_URL na http://127.0.0.1:8010; użyte Chromium może wymagać PLAYWRIGHT_CHROMIUM_EXECUTABLE, jak w poprzednich etapach.

## Minimalne zmiany istniejącego kodu

`adr/models.py`: pola i migracja bez zmiany atrybutów bezpieczeństwa. `adr/terraform.py`: metadane źródeł bez zmiany mapowania zasobów. `adr/live.py`: pominięcie wyłącznie nowych pól domyślnych przy obliczaniu starego fingerprintu, aby migracja nie unieważniała działającego laboratorium. `adr/catalog.py`: wymóg klasyfikacji kontrolek. API i CLI: dwie nowe operacje odczytu/generowania. Frontend: przycisk przy znaleziskach i osobny modal. Silnik `adr/engine.py` nie wymagał przebudowy; porównanie korzysta z jego istniejących wyników.

## Ograniczenia i prace odłożone

Propozycje wynikają z relacji grafu, nie faktycznych operacji. ObjectCreator dotyczy tworzenia nowych obiektów, nie aktualizacji/usuwania. Odwołania do wnętrza modułu, Firestore oraz nowe Cloud Run bez obrazu/konfiguracji wymagają instrukcji ręcznych. Addytywne nadanie nigdy nie odbiera istniejącej szerokiej roli. Istniejące policy/binding wymagają przeglądu konfliktów zarządzania; nie nadpisujemy ich.

Validate sprawdza składnię i schemat w fikcyjnym kontekście deklaracji zasobów. Nie sprawdza GCP, efektywnego IAM ani poprawności biznesowej. Porównanie planów nie jest dowodem wdrożenia; usunięcie zasobu lub utrata mapowania także może usunąć znalezisko.

Sieć, ingress/egress, Model Armor, PAM (JIT), policy packs, Checkov, import OTel oraz CAI/dryf pozostają poza etapem. Przed rozszerzeniem eksportu trzeba zweryfikować dostępność odpowiednich zasobów w aktualnej dokumentacji providera. Nie wykonywano terraform apply, zmian w chmurze ani pobierania providerów podczas importu.

**STOP — oczekiwanie na akceptację etapu 7.**
