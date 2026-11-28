# Etap 4 — laboratorium wykonania

W edytorze wybierz **Otwórz → Laboratorium wykonania**, następnie **Tryb na żywo**. Podgląd pokazuje kontrolki wdrażane, wyłączone i nieegzekwowane. Pobierz ZIP i rozpakuj do osobnego katalogu. Alternatywa CLI:

```powershell
.\.venv\Scripts\python.exe -m adr.cli live-export templates/live-demo.yaml --output data/live-demo.zip
```

W rozpakowanym katalogu:

```powershell
docker compose up --build -d --wait
docker compose --profile tools run --rm simulator
```

Podgląd decyzji: <http://127.0.0.1:8010/>. Raport symulatora: `results/report.json`; manifest i analiza modelu: `manifest.json`. Pełna instrukcja dodawana do ZIP: [EXPORT.md](../live_runtime/EXPORT.md). Nie uruchamiaj dwóch eksportów równocześnie na porcie 8010. API edytora nie ma Docker socket i nie uruchamia kontenerów.

```mermaid
flowchart LR
    S[Symulator] --> K[Keycloak: token agenta]
    S --> G[Gateway: normalizacja raz]
    G --> K
    G --> O[OPA: kanoniczna akcja]
    G --> B[OpenBao: krótki token i sekret DEMO]
    G --> M[Atrapa narzędzi: identyczna akcja]
    M --> P[Proxy: allowlista]
    P --> D[Lokalna atrapa odbiorcy]
    G --> E[Dowody: decyzja i trzy hashe]
```

## Odwzorowanie modelu

To jawny profil demonstracyjny, nie pełne odwzorowanie dowolnego grafu VM i stref. Obsługuje 1–16 agentów i co najmniej jedną relację calls. Narzędzia wszystkich serwerów MCP są obsługiwane przez jedną atrapę HTTP; nie jest to pełny transport/protokół MCP. Adresy usług wyjściowych muszą być demonstracyjnymi adresami HTTPS pod `.example.invalid`.

| Kontrolka | Mechanizm w profilu |
|---|---|
| agent_identity | osobny klient Keycloak dla każdego agenta; token 60 s, audience gateway, introspekcja |
| tool_policy | OPA: krawędź calls, prefiks rekordu DEMO_, waluta PLN i kwota do 200 PLN |
| limits | limit kwoty w OPA oraz 20 wywołań/minutę na agenta w gatewayu |
| human_approval | jednorazowa zgoda operatora na hash akcji, TTL 60 s |
| secret_broker | token AppRole OpenBao do jednego demo-sekretu, TTL 60 s i revoke-self |
| egress_proxy | dokładna allowlista kanonicznych adresów; odbiorcą jest zawsze lokalna atrapa |
| segmentation | stałe rozdzielone sieci internal; nie odtwarza dowolnych reguł stref |
| audit | ograniczony dziennik dowodowy bez tokenów i sekretów |
| guardrails, memory_provenance, supply_chain, sandbox, delegation_scope | nieegzekwowane; jawna informacja w manifeście |

Uwierzytelnienie, uprawnienia wynikające z calls, izolacja i bazowy dziennik są obowiązkowe również bez kontrolki w modelu. Wygenerowane tożsamości są odrębne nawet wtedy, gdy graf opisuje tożsamość współdzieloną. Nie wolno uznać tego za wierne wykonanie konfiguracji podatnej na R06.

Profil ma jawne parametry 200 PLN i 20 wywołań/minutę; nie pochodzą z pól schematu 1.0, który takich parametrów nie zawiera. OpenBao używa demonstracyjnego sekretu i krótkotrwałego tokena dostępu, a nie dynamicznego konta w prawdziwej usłudze płatniczej. Wszystkie zewnętrzne akcje, również code_exec/destructive, są bezskutkowymi atrapami.

## Granice sieci i zaufania

Symulator, OPA, OpenBao i atrapy mają wyłącznie sieci `internal`. Tylko zaufany gateway ma dodatkowy bridge `entry` do publikacji portu **127.0.0.1:8010**. Jego kod korzysta wyłącznie ze stałych lokalnych adresów. Podany w akcji URL jest etykietą odbiorcy, nigdy adresem prawdziwego połączenia. Nawet wyłączenie kontrolki egress nie umożliwia ruchu do Internetu.

Keycloak i OpenBao działają w trybach developerskich, z fikcyjnymi poświadczeniami. Modele, dane i konta nie są produkcyjne. Dla Keycloak i OpenBao system plików kontenera nie jest read-only ze względu na wymagania inicjalizacji. Usługi Python i OPA mają read-only, usługi Python użytkownika 10001, a wszystkie usługi ograniczenia pamięci i uprawnień. Brak gwarancji bezpieczeństwa przy dostępie do Docker daemon lub konta operatora hosta.

## Kontrakt i dowody

Gateway odrzuca powtórzone klucze JSON, kwoty zmiennoprzecinkowe i wykładnicze, nadmiarowe ułamki, userinfo w URL, procentowe kodowanie, obce hosty i originy. Następnie normalizuje raz: kwota → grosze, waluta → wielkie litery, adres → ograniczona forma kanoniczna.

OPA dostaje tę akcję. Gateway sprawdza, że decyzja zwraca identyczną akcję; narzędzie dostaje te same bajty zabezpieczone podpisem kanału i nie wykonuje drugiej normalizacji. Hashe `action_hash`, `policy_hash` i `executed_hash` muszą się zgadzać. Akcja zawiera fingerprint projektu, profilu, obrazów i kodu wykonawczego. OPA odrzuca niezgodność profilu; zgoda nie przechodzi na inny projekt/profil/akcję.

Dziennik zachowuje maks. 1000 dowodów. Raport HTTP pokazuje do 100 wpisów bieżącego fingerprintu, strona do 20. To dowody tego laboratorium, nie podpisany raport audytora. Brak egzekwowania kontrolki jest informacją o rozbieżności model–wdrożenie, nie zaliczonym testem tej kontrolki.

## Powtarzanie testów

Po pomyślnym uruchomieniu symulatora w eksporcie `live-demo`, z katalogu repo:

```powershell
.\.venv\Scripts\python.exe scripts/verify_live.py data/live-demo/compose.yaml --output reports/stage-4-runtime-checks.json
.\.venv\Scripts\python.exe -m scripts.compare_live data/live-demo --output reports/stage-4-comparison.json
```

Pierwszy test sprawdza zgodę jednokrotną i wygasłą, scope brokera, limit, integralność oraz odmowę wykonania przy niedostępnej zależności. Drugi tymczasowo wyłącza kontrolki w **wygenerowanej konfiguracji**, porównuje decyzje, po czym przywraca profil. Testy operatora są przeznaczone wyłącznie dla demonstracyjnego eksportu i korzystają z uprawnień hosta, nie z uprawnień agenta.

Nowy eksport jest osobnym snapshotem. Przy zastępowaniu plików uruchom ponownie komponenty (`docker compose up --build -d --force-recreate --wait`), w tym OPA, aby wczytały zgodną konfigurację. Po zatrzymaniu/startowaniu efemerycznego OpenBao trzeba ponownie wykonać bootstrap. Szczegóły zgód i zatrzymania są w instrukcji ZIP.

Źródła: [Keycloak — kontenery](https://www.keycloak.org/server/containers), [introspekcja OIDC](https://www.keycloak.org/securing-apps/oidc-layers), [OPA REST API](https://www.openpolicyagent.org/docs/rest-api), [OpenBao AppRole](https://openbao.org/docs/auth/approle/), [sieci Compose](https://docs.docker.com/reference/compose-file/networks/). Treść: `review_status: ai_draft`.
