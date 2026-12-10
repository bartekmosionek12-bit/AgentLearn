# Propozycje Model Armor i PAM

Status: szkic do weryfikacji. Eksport działa offline, bez połączenia z GCP.

Wczytaj graf → wybierz ryzyko infrastruktury → **Eksportuj poprawki** →
**Model Armor / PAM**. Wybierz rodzaj i węzeł do przeglądu, przygotuj podgląd
i pobierz osobny plik `.tf`. Zmiana formularza ukrywa poprzedni wynik.
API: `POST /terraform/security-fixes`, obiekt `{project, options}`; limit 1 MiB.

## Model Armor

Cel: agent, MCP lub jednostka obliczeniowa. Eksportuje `google_model_armor_template`
z filtrami prompt injection/jailbreak (próg MEDIUM_AND_ABOVE), złośliwych URI
i podstawowym filtrem Sensitive Data Protection. Logowanie sanitizacji w szablonie
jest wyłączone. Projekt i lokalizacja są wymaganymi zmiennymi bez wartości domyślnych.

Węzeł jest kontekstem przeglądu: plik nie podłącza aplikacji do szablonu. Osobno
zaprojektuj wywołania sanitizacji lub wspieraną integrację, minimalne IAM,
obsługę wykrycia i błędu, testy odmowy, opóźnienia oraz retencję danych.
Sama obecność szablonu nie dowodzi blokowania niebezpiecznych działań.

## PAM

Cel: tożsamość w grafie jako kontekst przeglądu jej stałych uprawnień.
Eksportuje `google_privileged_access_manager_entitlement` dla **operatora**, na
poziomie projektu, nie automatyczną konwersję konta usługi na JIT.
Dostępne role: `roles/logging.viewer` i `roles/storage.objectViewer`; czas 300–3600 s.
Odczyt na poziomie projektu może obejmować wiele zasobów — zweryfikuj zakres.

Wymagane zmienne: projekt oraz adresy e-mail requester/approver (bez prefiksu `user:`).
Są to dwie różne osoby; warunek w Terraform odrzuca ten sam adres po normalizacji
wielkości liter i białych znaków. Wymagane jest uzasadnienie żądania i jedno ręczne
zatwierdzenie z uzasadnieniem. Nie generujemy grantu, stałych nadań IAM ani uprawnień
agenta PAM. Istniejące role trzeba przejrzeć osobno. Zgoda PAM nie jest zgodą na
pojedyncze wywołanie narzędzia przez agenta.

## Weryfikacja przed użyciem

Zasoby sprawdzono w dokumentacji przypiętej do Google provider 7.12.0:
[Model Armor](https://github.com/hashicorp/terraform-provider-google/blob/v7.12.0/website/docs/r/model_armor_template.html.markdown),
[PAM](https://github.com/hashicorp/terraform-provider-google/blob/v7.12.0/website/docs/r/privileged_access_manager_entitlement.html.markdown).
Nazwy zasobów/zmiennych wynikają z hasha projektu i węzła; etykiety i adresy importowane
z grafu nie są wstawiane jako HCL. Ponowny eksport tego samego celu jest alternatywną
wersją pliku — nie dodawaj obu kopii do modułu.

Przejrzyj kod i uzupełnij zmienne w swoim module, następnie wykonaj `terraform fmt`,
`terraform validate`, `terraform plan` oraz test integracji. Nie wykonano wdrożenia.
W tej sesji `fmt -check` przeszedł dla obu plików, natomiast odczyt schematu providera
przez `validate` zablokował lokalny błąd TLS. **Pełna walidacja nadal wymaga wykonania
w działającym środowisku Terraform.** [Wyniki i odtworzenie testów](../reports/STAGE-16.md).

Kontrolki grafu pozostają niezmienione; API zwraca `enforced: false`.


### Diagnostyka walidatora Windows

Przyczyną lokalnego błędu TLS okazała się podmiana certyfikatu providera przez AVG
Web/Mail Shield. Nie obchodzimy weryfikacji mTLS. Przygotowano osobny workflow
`Offline Terraform export validation` w `.github/workflows/terraform-validation.yml`
dla runnera Linux; wymaga opublikowania gałęzi i uruchomienia w GitHub Actions.
Jego wynik nie został jeszcze uzyskany. [Diagnostyka i zakres](../reports/STAGE-17.md).
