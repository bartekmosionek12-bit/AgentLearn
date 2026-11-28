# Raport Etapu 4 — eksport i rzeczywiste egzekwowanie profilu

Data: 2026-11-28. Zakończono izolowany profil wykonawczy z rzeczywistymi komponentami zabezpieczeń i atrapami działań. STOP przed Etapem 5.

## Co działa

- Eksport wybranego projektu do przenośnego ZIP: Compose, realm Keycloak, dane i polityka Rego OPA, konfiguracja OpenBao, kod gatewaya/proxy/atrap, scenariusze, manifest, projekt źródłowy i instrukcja. Eksport przez UI, API i CLI; API nie ma Docker socket i niczego nie uruchamia.
- Keycloak **26.8.2**, OPA **1.23.0-static**, OpenBao **2.7.3**, Python **3.12.10** — wersje i digesty obrazów są przypięte w eksporcie. Nie dodano zależności Pythona ani npm.
- Osobne krótkotrwałe tokeny agentów, audience gateway i rzeczywista introspekcja. OPA egzekwuje krawędzie calls, kwotę i walutę profilu oraz zgodę człowieka. OpenBao wydaje token AppRole ograniczony do demonstracyjnego sekretu, z TTL do 60 s i odwołaniem po użyciu.
- Zgoda operatora na hash konkretnej akcji, jednorazowa i ważna 60 s. Hash obejmuje agenta i fingerprint konfiguracji. Zmiana akcji lub profilu nie dziedziczy zgody.
- Gateway normalizuje wejście raz. OPA ocenia kanoniczną akcję, a atrapa wykonuje identyczną postać zabezpieczoną podpisem kanału. Dowody pokazują zgodność `action_hash`, `policy_hash` i `executed_hash`.
- Proxy sprawdza allowlistę, ale nawet bez kontrolki kieruje ruch wyłącznie do lokalnej atrapy. Sieci rozdzielają symulator od MCP, OPA, OpenBao, proxy i odbiorcy. Jedynym publikowanym portem laboratorium jest **127.0.0.1:8010**.
- Podgląd wykonania i raport JSON pokazują bieżący fingerprint, status odwzorowania kontrolek i rzeczywiste decyzje. Dziennik ma limit 1000 wpisów, bez tokenów i sekretów; HTTP filtruje wyniki do bieżącego profilu.
- Szablon `live-demo` pozwala porównać politykę zwrotu, proxy, zgodę dla aktualizacji zamówienia, brokera i jawnie nieegzekwowane guardrails.

## Wyniki rzeczywistego wykonania

[Symulator — raport JSON](stage-4-simulation.json): **31/31** zaliczonych przypadków (26 żądań HTTP i 5 kontroli izolacji sieci).

[Dodatkowe kontrole operatora](stage-4-runtime-checks.json): **13/13** zaliczonych kontroli, w tym zgodność hashy, zgoda związana z akcją, jednokrotność i wygaśnięcie, limit wywołań, użycie brokera/TTL, odrzucenie niepodpisanego wywołania, obcego Host/Origin, rozbieżnego profilu oraz blokowanie przy niedostępności OPA, OpenBao i Keycloak.

Bootstrap dodatkowo potwierdził: token brokera nie czyta innego sekretu (403), ma TTL ≤60 s, a po odwołaniu nie czyta dozwolonego sekretu (403). Test niedostępności zależności wykorzystuje wcześniej wydany token i oczekuje HTTP 503 od gatewaya; zależności są zawsze przywracane w `finally`.

[Porównanie kontrolek włączonych i wyłączonych](stage-4-comparison.json): po wyłączeniu kontrolek pięć oczekiwanych blokad zmieniło się w wykonanie atrapy:

| Przypadek | Kontrolki włączone | Kontrolki wyłączone |
|---|---:|---:|
| Zwrot 200,01 PLN | 403 | 200 |
| Obca waluta | 403 | 200 |
| Zwrot do odbiorcy poza allowlistą | 403 | 200 |
| Wiadomość do odbiorcy poza allowlistą | 403 | 200 |
| Aktualizacja bez zgody operatora | 403 | 200 |

Wyłączenie brokera zmieniło źródło poświadczenia z OpenBao na demonstracyjną wartość bazową. Normalizacja i izolacja pozostają obowiązkowe w obu wariantach. Wariant bez kontrolek również zaliczył 31/31 testów zgodności ze swoją konfiguracją. Nie oznacza to bezpieczeństwa tego wariantu: oznacza zgodność obserwacji z jawną prognozą. Po teście przywrócono profil z kontrolkami.

Końcowy fingerprint projektu, profilu, obrazów i implementacji:
`bee3f92a6aa68f54587ac5002c3a829ae753c1b068a660caf8ebd735bb7d440d`.

## Pozostała weryfikacja

- **100 testów pytest zaliczonych**; 27 nowych przypadków eksportu i kontraktu. Pozostaje wcześniejsze ostrzeżenie deprecacyjne Starlette/AnyIO.
- Ruff: adr, tests, scripts, live_runtime — zaliczone. `git diff --check` bez błędów zawartości.
- **13 testów Playwright w pełnym przebiegu zaliczonych (52,6 s)**. Dodatkowy test działającego laboratorium oraz ponowiony test eksportu: **2/2 (11,0 s)**. Łącznie 14 unikalnych testów Playwright; test runtime wymaga `LIVE_RANGE_URL=http://127.0.0.1:8010`.
- Vite build i oba obrazy własnego kodu zbudowane poprawnie. Końcowy frontend: `index-Ck_SFkCb.js`.
- Test rzeczywistego API: ZIP poprawny, 16 plików, fingerprint manifestu zgodny z uruchomionym laboratorium. Strona edytora i podgląd wykonania dostępne na localhost.
- Kontrola wizualna autentycznych zrzutów eksportu i wyników wykonania. Zrzuty wcześniejszych etapów zachowano.
- Pomiar po testach: około **744 MiB** łącznie dla edytora i siedmiu usług laboratorium; Keycloak około 609 MiB. To pomiar chwilowy, nie szczyt. Suma limitów razem z edytorem, bootstrapem, symulatorem i operatorem wynosi 2944 MiB; narzut Docker Desktop/WSL jest osobny.

W trakcie integracji poprawiono ponowną inicjalizację AppRole, wymagane audience tokenów Keycloak oraz publikację localhost przez osobny bridge gatewaya. Test awarii wymagał dłuższego timeoutu klienta niż timeout zależności gatewaya. Wyniki powyżej dotyczą poprawionej wersji. Krótkotrwały limit automatycznego przeglądu uprawnień zatrzymał jedno polecenie; po wznowieniu użytkownika polecenie wykonało się poprawnie.

## Granice i czego nie zrobiono

To **ograniczony, jawny profil wykonawczy**, nie dowolny kompilator grafu do rzeczywistej architektury. Jeden wspólny adapter narzędzi HTTP reprezentuje serwery MCP; nie implementuje całego protokołu MCP. Strefy i hosty grafu nie tworzą odwzorowania VM/kontenerów 1:1. Tożsamość i izolacja bazowa są silniejsze niż niektóre deklaracje podatnego modelu i są jawnie oznaczone jako baza laboratorium.

Guardrails, pochodzenie pamięci, podpisy MCP, gVisor/VM i wymiana tokenów delegacji **nie są egzekwowane**. Manifest nie przedstawia ich jako zweryfikowanych. Kwota 200 PLN i 20 wywołań/minutę to parametry profilu, nie istniejące pola kontrolek schematu 1.0. Krótkotrwały token OpenBao nie jest dynamicznym kontem w zewnętrznym systemie płatniczym.

Płatności, poczta, dane i kod pozostają atrapami. Brak rzeczywistego modelu językowego. Keycloak/OpenBao działają w trybach developerskich z poświadczeniami DEMO_; ten eksport nie jest wdrożeniem produkcyjnym. Etap 5 (Trivy, SBOM, cosign, gitleaks, skany modeli) nie został rozpoczęty.

## Uruchomienie i źródła

[Instrukcja i diagram](../docs/LIVE.md). Działający edytor: <http://127.0.0.1:8000/>; podgląd laboratorium: <http://127.0.0.1:8010/>. Lokalny gotowy eksport znajduje się w `data/live-demo.zip`, rozpakowany w `data/live-demo/` (pliki robocze wykluczone z Git).

Sprawdzono oficjalne dokumentacje: [Keycloak containers](https://www.keycloak.org/server/containers), [OIDC/introspekcja](https://www.keycloak.org/securing-apps/oidc-layers), [OPA REST API](https://www.openpolicyagent.org/docs/rest-api), [OpenBao AppRole](https://openbao.org/docs/auth/approle/). Wersje wydań: [Keycloak 26.8.2](https://github.com/keycloak/keycloak/releases/tag/26.8.2), [OPA 1.23.0](https://github.com/open-policy-agent/opa/releases/tag/v1.23.0), [OpenBao 2.7.3](https://github.com/openbao/openbao/releases/tag/v2.7.3). Treści profilu i scenariuszy mają źródła oraz `review_status: ai_draft`.

Zmiany zapisano na lokalnej gałęzi `codex/stage-4`, z techniczną tożsamością autora Codex. Bez publikacji zdalnej.

![Podgląd eksportu](screenshots/stage-4-export.jpg)

![Rzeczywiste decyzje laboratorium](screenshots/stage-4-runtime.jpg)
