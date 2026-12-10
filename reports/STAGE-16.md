# Etap 16 — eksport Model Armor / PAM

Data: 2026-12-10. Status treści: szkic do weryfikacji.

## Zrobione

Dodano generator offline, limitowane API i podgląd/pobieranie w istniejącym oknie
poprawek. Model Armor: trzy rodzaje filtrów, jawna lokalizacja/projekt, instrukcje
integracji. PAM: ograniczony zestaw ról odczytu, czas 5–60 minut, wymagane uzasadnienie,
ręczne zatwierdzenie i różni requester/approver. Eksport nie zmienia grafu ani statusów.
Szczegóły uruchomienia: [SECURITY-EXPORT](../docs/SECURITY-EXPORT.md).

## Testy i ograniczenie walidacji

- Pytest: **263 passed, 7 skipped**. Pominięto integracje wymagające Dockera oraz
  pełną walidację nowych zasobów. Ruff: wszystkie sprawdzenia przeszły.
- Build Vite i 3 testy Playwright (nowy eksport oraz regresja eksportu IAM): przeszły.
- Nowe testy: błędne role/czasy/cele, origin i rozmiar, brak mutacji grafu,
  brak sieci/procesów w generatorze, niewstawianie niezaufanych etykiet do HCL.
- Zrzut interfejsu sprawdzono wizualnie: `screenshots/stage-16-security-export.jpg`.
- `terraform init` z lokalnego mirrora i `terraform fmt -check -diff` przeszły dla obu
  eksportów. **`terraform validate` nie zostało zakończone poprawnie**: provider nie
  odpowiedział na odczyt schematu, ponieważ lokalny handshake mTLS zgłosił nieznane CA.
  Nie wyłączono TLS. To blokada środowiska przed oceną konfiguracji, a nie dowód jej poprawności.

Docker używany w poprzednich etapach nie był dostępny. Pobrano lokalnie binaria Windows
z oficjalnego releases.hashicorp.com i porównano SHA256 z opublikowanymi sumami:

- Terraform 1.14.0: `6fb3806d0bb4682d8226997b24a1cfdfdc864113013342fcb22f681cdaaea4b2`.
- Google provider 7.12.0: `38722ec7777543c23e22e02695e53dd5c94644022647c3c79e11e587063d4d2b`.

Ponowienie w środowisku z obrazem walidatora:

```powershell
$env:ADR_TF_VALIDATE='1'
.\.venv\Scripts\python.exe -m pytest tests/test_security_fixes.py -q
```

Alternatywnie ustaw `ADR_TF_NATIVE` na absolutną ścieżkę Terraform 1.14.0 oraz
`TF_CLI_CONFIG_FILE` na konfigurację lokalnego mirrora Google 7.12.0. Test wykonuje
init bez backendu, fmt i validate. Binaria i diagnostyka pozostają w ignorowanym `data/`.

## Niewykonane

Nie wdrażano zasobów GCP ani aplikacyjnej integracji Model Armor. Nie wnioskowano
o grant PAM i nie zmieniano istniejących IAM. Plan, działanie filtrów, cykl grantu,
uprawnienia agentów usług oraz koszty wymagają osobnego sprawdzenia w środowisku docelowym.
