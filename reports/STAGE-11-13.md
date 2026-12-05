# Etapy 11–13 — raport, 2026-12-05

Status treści: szkic do weryfikacji.

## Zrobione

- Osobny eksport sieci Cloud Run: dedykowana VPC/podsieć, blokady egress IPv4/IPv6,
  opcjonalne wyjątki HTTPS, fragment internal ingress i Direct VPC do ręcznego scalenia.
  Ścisłe adresy zasobów i CIDR, bez edycji istniejącego HCL i bez wdrażania.
- Odbiornik `/v1/traces`: jawne uruchomienie z panelu, losowy token, sesja 15 minut,
  1 MiB/500 spanów, jeden ostatni raport w pamięci, bez treści atrybutów/zdarzeń.
  Podgląd na istniejącej osi czasu, zatrzymanie i usunięcie bufora.
- Pack OWASP LLM 2025 z 10 kategoriami, mapowaniami istniejących reguł i propozycjami
  zabezpieczeń. Dwie wybieralne macierze (LLM 2025/Agentic 2026), zgodność dotychczasowego API.
  Kategorie bez pokrycia automatycznego pozostają ręczne.

## Uruchomienie

Instrukcja: [EXTENSIONS](../docs/EXTENSIONS.md). Lokalna aplikacja:
`http://127.0.0.1:8000/`. Eksport sieci w oknie Eksportuj poprawki;
odbiornik w Ryzyka → Ślady OTel; nowy pack w Ryzyka → Packi.

## Weryfikacja

- `ADR_TF_VALIDATE=1 ADR_CHECKOV_TEST=1 python -m pytest -q`: **245 passed**.
  Terraform 1.14.0 / Google 7.12.0 sprawdził fmt i validate wygenerowanej sieci
  wraz z fragmentem scalonym z przykładową usługą; kontener działał bez sieci.
- Ruff: wszystkie sprawdzenia przeszły. Build Vite: przeszedł.
- Pełny Playwright: **29 passed, 1 skipped**. Pominięty test runtime wymaga
  uruchomionego izolowanego laboratorium, które w tej sesji było wyłączone.
- Dodatkowy test macierzy LLM i powtórzenie nowych przepływów: **3 passed**. Łącznie 30 różnych testów UI przeszło, 1 pominięto.
- Przebudowany lokalny kontener aplikacji osiągnął stan healthy.
- Testy nowych API obejmują token, restart, wygaśnięcie, origin, rozmiar, format,
  brak treści w buforze, CIDR i zachowanie kategorii bez automatycznych reguł.

## Ograniczenia i odłożone prace

Nie wdrażano niczego do GCP. Walidacja Terraform nie potwierdza routingu i działania
firewall w chmurze. NAT/proxy/DNS, Model Armor i PAM wymagają osobnego projektu.
Odbiornik obsługuje nieskompresowany OTLP JSON, jeden proces i ostatnią paczkę;
nie scala kontekstu pomiędzy paczkami i nie zastępuje produkcyjnego collectora.
Wygaśnięcie usuwa pamięć przy kolejnym dostępie do odbiornika.

NIST/ISO/EU pozostają jawnymi szkieletami; nie opracowano pełnej oceny zgodności
ani nie udawano jej na podstawie grafu. Nowy pack to przypięta edycja LLM 2025,
nie deklaracja najnowszej wersji. Nie uruchamiano ponownie całego potoku skanerów;
wyniki testów nie oznaczają usunięcia wcześniej wykrytych podatności zależności.
