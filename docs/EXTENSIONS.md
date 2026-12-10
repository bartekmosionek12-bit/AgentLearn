# Rozszerzenia 11–13

Status: szkic do weryfikacji. Wszystkie przykłady korzystają z fikcyjnych danych TEST/am-.

## Sieć Cloud Run

Wczytaj plan Terraform, wybierz ryzyko infrastruktury → Eksportuj poprawki → Sieć Cloud Run.
Wybierz usługę, prywatną podsieć RFC1918 /16–/26 i opcjonalne docelowe CIDR IPv4 dla HTTPS.
Pobierz `security_network.tf`. Projekt i region podaj przez zmienne
`am_network_project` i `am_network_region` zgodne z usługą. Osobny fragment trzeba
scalić z istniejącym zasobem Cloud Run, zachowując kontenery, tożsamość i inne ustawienia.

Eksport tworzy dedykowaną VPC i podsieć oraz blokady egress IPv4/IPv6 dla tagu usługi.
Opcjonalne wyjątki dopuszczają TCP/443 do podanych CIDR. Fragment usługi ustawia
`INGRESS_TRAFFIC_INTERNAL_ONLY` i Direct VPC `ALL_TRAFFIC`. Nie tworzy NAT, proxy ani DNS.
Publiczny HTTPS wymaga osobnego routingu; firewall nie jest filtrem domen ani DLP.
Sprawdź zakres ruchu omijającego firewall, kolizje adresów, limity, dostępność klientów
i rollback. Modułowe adresy zasobów nie są obsługiwane przez eksport.
Wykonaj `terraform fmt`, `validate`, `plan` i ponowny import JSON przed wdrożeniem.
Platforma nie zapisuje istniejących plików `.tf` i niczego nie wdraża.

Źródła: [Cloud Run provider 7.12.0](https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/cloud_run_v2_service),
[firewall](https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/compute_firewall).

## Lokalny odbiornik

Uruchom aplikację lokalnie, np.:

```powershell
.\.venv\Scripts\python.exe -m uvicorn adr.api:app --host 127.0.0.1 --port 8000 --workers 1
```

W panelu Ryzyka → Ślady OTel rozwiń Lokalny odbiornik OTLP JSON i uruchom sesję.
Wyślij OTLP JSON do `http://127.0.0.1:8000/v1/traces`, z `Content-Type: application/json`
i nagłówkiem `X-AgentLearn-Token` skopiowanym z panelu. Token nie jest elementem URL. Nagłówek `X-AgentLearn-Token` jest wymagany także
przez `GET /otel/live` i `POST /otel/live/stop`. Brak, stary lub wygasły token zwraca
403. Panel obsługuje te nagłówki automatycznie. Uruchomienie nowej sesji zastępuje
poprzednią; opóźnione zatrzymanie ze starego panelu nie zatrzyma nowej sesji.
To adapter JSON dla lokalnego laboratorium, nie pełna implementacja collectora:
brak protobuf, gRPC, kompresji, wysyłania dalej i trwałej kolejki.

Sesja wygasa po 15 minutach; stop/restart usuwa token i raport. Wygaśnięcie sprawdzane
jest przy dostępie do odbiornika. Zachowywana jest wyłącznie ostatnia przetworzona paczka,
bez atrybutów i zdarzeń; nazwy przechodzą redakcję istniejącego importera.
Limit żądania 1 MiB i 500 spanów. Rodzice nie są łączeni pomiędzy paczkami.
Oś czasu i obserwacje odnoszą się do ostatniej paczki, nie całej sesji.
Zmiana grafu wymaga nowej sesji; zamknięcie panelu próbuje zatrzymać odbiornik.
Przy awarii przeglądarki działa limit czasu. Serwer ma jeden współdzielony odbiornik
na proces i wymaga jednego workera. Nie wystawiaj laboratoryjnej aplikacji poza localhost.

## Policy packs

Ryzyka → Packi → OWASP LLM — przypięta edycja 2025 → Zastosuj packi.
Przełącznik macierzy wybiera Agentic 2026 albo LLM 2025. Dotychczasowe pole API `matrix`
pozostaje macierzą Agentic; nowe `matrices` zawiera obie. Maksymalnie 8 wybranych packów.
Kontrolki korzystają z tych samych reguł i propozycji zabezpieczeń co analiza grafu.
Kategorie bez reguł wymagają przeglądu ręcznego. Brak dopasowania nie dowodzi
działania zabezpieczeń. To autorskie mapowanie techniczne, nie certyfikacja.

Wersja 2025 jest celowo przypięta do istniejącego katalogu, nie oznacza najnowszej edycji.
[Archiwum źródłowe OWASP 2025](https://github.com/GenAI-Security-Project/GenAI-LLM-Top10/tree/main/2025).
Etap 14 rozszerza NIST AI RMF, ISO 42001 i EU AI Act o autorskie checklisty
ręcznego przeglądu, opisane w [PACKS](PACKS.md). Nie są pełną oceną zgodności.
