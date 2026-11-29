# Raport etapu — import infrastruktury z Terraforma

Data: 2026-11-29. Etap zakończony; dalsze prace wymagają akceptacji użytkownika.

## Co zrobiono

- Import offline wyłącznie JSON `terraform show -json` dla planu i stanu, także z modułami zagnieżdżonymi. Bez parsowania `.tf`, uruchamiania Terraforma ani połączeń z GCP.
- Mapowanie Cloud Run v2, kont usług, obsługiwanych ról IAM, Storage, Firestore, metadanych Secret Manager, sieci, podsieci, konektorów VPC i prostych reguł firewall. Nieobsługiwane zasoby trafiają do raportu `unmapped`.
- Typ `identity`, relacje uwierzytelniania oraz role IAM na krawędziach. Semantyka agentów, narzędzi, MCP/A2A i deklarowanych kontrolek z etykiet oraz opcjonalnego YAML.
- Podgląd importu, ostrzeżenia, graf w edytorze i automatyczna analiza. Oznaczenie plan/stan oraz raport pozostają dostępne po zapisaniu i ponownym otwarciu projektu.
- Rozszerzona reguła lethal trifecta; reguły szerokich ról IAM (R12), dostępu do sekretu wraz z egress (R13) i publicznego ingress (R14).
- Fikcyjne przykłady `TEST_` / `am-`, dokumentacja formatu, CLI i API. Wartości sekretów, zmiennych środowiska i outputs nie są kopiowane do grafu ani raportu.

## Jak uruchomić

Aplikacja: http://127.0.0.1:8000/ → **Terraform** → wybierz `tests/fixtures/terraform/TEST_gcp_plan.json` oraz opcjonalnie `TEST_annotations.yaml` → **Sprawdź import** → **Wczytaj graf do edytora**. Panel ryzyk otwiera się automatycznie. Przycisk **Zapisz projekt** utrwala wynik.

```powershell
.\.venv\Scripts\python.exe -m adr.cli terraform-import tests/fixtures/terraform/TEST_gcp_plan.json --annotations tests/fixtures/terraform/TEST_annotations.yaml --output data/terraform-demo.json --import-report data/terraform-import.json
.\.venv\Scripts\python.exe -m adr.cli analyze data/terraform-demo.json --format markdown --output data/terraform-risks.md
```

Pełny format i ograniczenia: [docs/TERRAFORM.md](../docs/TERRAFORM.md).

## Wyniki weryfikacji

- **141 testów pytest przeszło**, w tym mapowania, plan/stan, unmapped, adnotacje, reguły, maskowanie danych, limity i błędy wejścia, zapis/odczyt oraz test zakazujący połączeń sieciowych i uruchamiania procesów podczas importu.
- **19 testów Playwright przeszło**, w tym dwa scenariusze importu Terraform oraz regresja istniejących funkcji.
- Ruff, build interfejsu i przebudowa aplikacji Docker zakończone poprawnie; aplikacja ma status healthy na lokalnym porcie 8000.
- Pozostało jedno wcześniejsze ostrzeżenie deprecacji Starlette/AnyIO, bez błędów testów.
- Przykładowy plan z adnotacjami: **15 odwzorowanych zasobów, 2 unmapped, 10 ostrzeżeń; 17 węzłów i 50 krawędzi**. Analiza: **9 znalezisk — 8 open, 1 mitigated**. Obejmuje R01 (dwa dopasowania), R03, R04, R10 (mitigated), R11, R12, R13 i R14.
- Nowa reguła R14 zwiększa liczbę znalezisk istniejącego przykładu customer-service z 16 do 17; oczekiwania regresji zostały zaktualizowane.
- Zrzuty podglądu i grafu sprawdzono wizualnie. Gęsty graf można powiększać i przeglądać po wybraniu elementów.

Dowody: [raport importu](terraform-import.json), [analiza JSON](terraform-analysis.json), [analiza Markdown](terraform-analysis.md), [podgląd importu](screenshots/terraform-preview.jpg), [graf](screenshots/terraform-graph.jpg).

## Ograniczenia i prace odłożone

Importer nie wylicza pełnych efektywnych uprawnień GCP: dziedziczenia IAM, deny policies, członkostwa grup, ról niestandardowych ani routingu NAT/LB i złożonych firewalli. Nieznane wartości planu i nieobsługiwane przypadki są raportowane. Mapowanie ról jest jawne i ograniczone do obsługiwanych produktów. Kontrolki z YAML są deklaracjami; analiza nie potwierdza egzekwowania zabezpieczeń.

Import Cloud Asset Inventory i porównanie kodu z faktycznym stanem (dryf) opisano jako następny krok w README; zgodnie z zakresem nie zostały zaimplementowane. Nie wykonywano wdrożenia do GCP ani integracji prawdziwego modelu.

SafeLoadAI 0.11.1 z PyPI pozostaje zintegrowane w potoku z etapu 5. Ten etap nie ponawiał skanowania wszystkich obrazów; wyniki i ograniczenia poprzedniego skanowania opisuje [raport etapu 5](STAGE-5.md).

**STOP — oczekiwanie na akceptację etapu.**
