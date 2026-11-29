# Raport Etapu 5 — potok bezpieczeństwa

Data: 2026-11-29. Implementacja Trivy, Syft, cosign, Gitleaks i SafeLoadAI z dashboardem. Import Terraforma jest zapisany jako następny etap w `docs/TERRAFORM-NEXT.md`; nie rozpoczęto go. Prawdziwy model pozostaje poza zakresem.

## Co zrobiono

- Rzeczywisty potok CLI dla obrazów aplikacji i eksportowanego laboratorium, kodu roboczego, historii Git i wskazanych plików modeli.
- Narzędzia przypięte wersją i digestem obrazu; zależności SafeLoadAI przypięte hashami. SafeLoadAI **0.11.1** z oficjalnego wydania PyPI, wskazanego przez użytkownika podczas pracy. Instalacja wyłącznie wheel, bez budowania pakietów ze źródeł.
- CycloneDX SBOM i JSON Trivy dla każdego obrazu. Wyniki Gitleaks z redakcją, bez fragmentów sekretów w dashboardzie. SafeLoadAI z pełnymi statusami; brak modelu nie udaje pozytywnego skanu.
- Manifest wiąże hashe dowodów, spis źródeł, commit i fingerprint profilu. cosign podpisuje go efemerycznym kluczem DEMO, weryfikuje podpis i odrzuca zmieniony manifest. Osobny weryfikator sprawdza również hashe artefaktów oraz zgodność raportu z podpisanymi wynikami.
- Dashboard „Potok CI”: podsumowanie pięciu narzędzi, wyniki dla poszczególnych obrazów, data, wersje, status bramki, brak danych/błędy oraz informacja o zgodności profilu z grafem. API jest tylko czytnikiem, bez Dockera i wykonywania poleceń.
- Workflow GitHub Actions z przypiętymi SHA, minimalnymi uprawnieniami i zachowaniem dowodów także przy czerwonej bramce. Nie ma publikowania obrazów ani rzeczywistych sekretów.
- Treść edukacyjna w `content/pipeline.yaml`, źródła i widoczna etykieta „szkic - do weryfikacji”.

## Uruchomienie

Aplikacja: http://127.0.0.1:8000/ → **Potok CI** → **Odśwież wyniki**.

```powershell
docker build -t adr-safeloadai:0.11.1 pipeline
.\.venv\Scripts\python.exe -m scripts.security_pipeline --image nauka-api --compose data/live-demo/compose.yaml --models tests/fixtures/models
```

Przy firmowym CA dodaj do build `--secret id=build_ca,src=data/build-ca.pem`, a do potoku `--ca data/build-ca.pem`. Pełna instrukcja, przygotowanie eksportu, model zaufania i weryfikacja: `docs/PIPELINE.md` oraz `docs/LIVE.md`.

## Walidacja

- **118 testów pytest** przeszło; jedno istniejące ostrzeżenie deprecacji Starlette/AnyIO.
- **17 testów Playwright** przeszło, w tym edytor, lekcje, eksport, rzeczywisty runtime i trzy testy dashboardu. Po dodaniu kontroli małego ekranu ponownie przeszły trzy testy dashboardu.
- Ruff, build Vite i walidacja Compose przeszły. Aplikacja i usługi laboratorium są healthy.
- Testy odróżniają błąd, brak danych i nieobsługiwany format od wyniku pozytywnego; obejmują stary/nieprawidłowy raport, zmianę artefaktów, zmianę wyników oraz próbę odczytu poza katalogiem dowodów.
- Naprawiono Windowsowy odczyt raportów jako UTF-8. Pobieranie dużej Java DB przeniesiono z ograniczonego tmpfs do osobnego katalogu dyskowego. Nie zwiększono limitu pamięci skanera i nie wyłączano TLS.

## Wynik skanowania

Końcowy przebieg: `b515c3e1b083456cbc5a6afbc59e13a9`. **26 kontroli, 11 obrazów, zero błędów narzędzi, bramka `blocked`**. Gitleaks: zero znalezisk w obu zakresach. Syft: 11 SBOM. SafeLoadAI 0.11.1 z PyPI: próbka DEMO CLEAN. cosign: podpis poprawny, zmieniony manifest odrzucony; niezależny weryfikator potwierdził również wszystkie hashe artefaktów.

Podsumowanie: [stage-5-security.json](stage-5-security.json). Pełne dowody pozostają w `data/security-reports/b515c3e1b083456cbc5a6afbc59e13a9/`. Skan źródeł dotyczy commitu `49ca7d7d0b2a17b5ac50d27468a695ebe5cbeeb7` z jawnym `dirty: true` (przygotowywana dokumentacja/zrzuty); spis SHA-256 plików jest podpisany. Późniejszy commit raportu nie jest przedstawiany jako skanowany.

Bramka blokuje HIGH/CRITICAL; liczby oznaczają wystąpienia podatności w pakietach konkretnego obrazu, nie unikalne CVE w całym stosie. Powtarzająca się baza obrazu daje powtarzające się znaleziska.

| Obraz | CRITICAL | HIGH |
|---|---:|---:|
| Aplikacja `nauka-api` | 9 | 146 |
| Pythonowe komponenty laboratorium — każdy z 7 obrazów | 9 | 143 |
| Keycloak 26.8.2 | 0 | 5 |
| OpenBao 2.7.3 | 0 | 2 |
| OPA 1.23.0-static | 0 | 0 |

Nie wyciszono podatności bez dostępnej poprawki. Podpis poprawny i kompletne SBOM nie zmieniają tego wyniku na zielony.

## Ograniczenia

- Potok jest bramką kontrolną, nie automatyczną naprawą zależności. Wykryte podatności pozostają widoczne; nie dodano wyjątków dla wygodnego zielonego wyniku. Aktualizacja obrazów bazowych i bibliotek wymaga osobnej regresji stosu wykonawczego.
- Podpis DEMO potwierdza integralność względem konkretnego klucza, nie tożsamość dostawcy. Dashboard odczytuje wynik weryfikacji; nie jest kryptograficznym admission controllerem.
- Jedyny skanowany „model” to jawna próbka DEMO zawierająca trzy liczby. Nie oceniono prawdziwego modelu ani jego zachowania.
- Workflow zapisano i zweryfikowano lokalnie, ale nie uruchomiono na GitHub: projekt nie ma skonfigurowanego remote. Niczego nie wypchnięto.
- Fingerprint łączy raport z wybranym profilem eksportu, nie dowodzi pochodzenia obrazu ani aktualnego stanu kontenerów. Raport pokazuje czas skanu i image ID. Lokalny autor mogący podmienić cały katalog dowodów może też podmienić klucz DEMO.
- Skanery mają limit 1536 MiB i działają kolejno; skaner nie dostaje Docker socket. Java DB wymaga miejsca na dysku. Nie pobierano prawdziwych modeli ani danych GCP.

## Zrzuty dashboardu

![Dashboard potoku](screenshots/stage-5-pipeline.jpg)

![Dashboard na małym ekranie](screenshots/stage-5-mobile.jpg)

## Następny etap

STOP po Etapie 5. Po akceptacji: importer offline JSON `terraform show -json` (plan/stan), mapowanie GCP, semantyka agentów z etykiet/YAML, graf i reguły ryzyka. Cloud Asset Inventory i wykrywanie dryfu są tylko opisanym dalszym krokiem.
