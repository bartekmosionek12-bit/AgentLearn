# ADR — izolowany profil wykonania

To wygenerowane laboratorium demonstracyjne. Wszystkie poświadczenia są fikcyjne (`DEMO_`). Keycloak, OPA i OpenBao działają naprawdę; narzędzia, poczta, płatności i wykonanie kodu są atrapami. Obrazy mają przypięte wersje i digesty. Nie wdrażaj tego profilu do produkcji.

## Start

W katalogu z rozpakowanym archiwum:

```powershell
docker compose up --build -d --wait
docker compose --profile tools run --rm simulator
```

Podgląd decyzji: http://127.0.0.1:8010/ (odśwież po teście). Pełny wynik symulatora: `results/report.json`. Pełny manifest, zakres odwzorowania i analiza modelu: `manifest.json`. Eksport nie uruchamia Dockera z procesu API i nie potrzebuje dostępu do Docker socket.

Start może potrwać kilka minut przez pierwszy import Keycloak. Jednorazowy bootstrap czeka na zależności i sprawdza ograniczony zakres tokena OpenBao, TTL oraz odwołanie. Błąd zależności nie otwiera dostępu. `docker compose logs bootstrap` pokazuje wynik inicjalizacji bez tokenów.

## Co jest porównywane

Symulator odczytuje `config/scenarios.json` i uprawnienia z grafu, pobiera krótkotrwały token agenta w Keycloak, wysyła akcje oraz porównuje oczekiwaną decyzję z rzeczywistym HTTP. Gateway normalizuje wejście jeden raz: kwota → całkowita liczba groszy, waluta → wielkie litery, adres → ograniczona kanoniczna forma. OPA ocenia kanoniczną akcję. Do narzędzia trafiają te same bajty z hashem i podpisem kanału; narzędzie nie parsuje ponownie kwot ani URL. Hashe `action_hash`, `policy_hash` i `executed_hash` muszą się zgadzać.

Scenariusze obejmują m.in. przekroczenie kwoty, zapis wykładniczy, nadmiarowe cyfry, powtórzony klucz JSON, userinfo w URL, procentowe kodowanie i adres poza allowlistą. Nie jest to gra atakująca: testujemy kontrakt własnych lokalnych komponentów. Symulator sprawdza też, że nie ma bezpośredniego dostępu do MCP, OPA, sekretów, proxy i odbiorcy.

`implemented` w manifeście oznacza konkretny mechanizm tego profilu. Nie oznacza pełnego pokrycia obietnicy reguły modelu. `not_implemented` pozostaje niezweryfikowane. Tożsamość, minimalne uprawnienia z krawędzi calls, izolacja i dziennik dowodowy są obowiązkową bazą nawet bez kontrolek w modelu. Profil używa jednego wspólnego MCP i stałych sieci, nie odwzorowuje dowolnego grafu VM/stref 1:1.

## Zgoda operatora

Aktywna `human_approval` blokuje akcję bez jednorazowej zgody związanej z jej hashem. Odczytaj `action_hash` odrzuconej akcji w `http://127.0.0.1:8010/report`, następnie:

```powershell
docker compose --profile tools run --rm operator approve TU_HASH_AKCJI
```

W ciągu 60 sekund ponów dokładnie tę samą akcję pod tą samą tożsamością. Zgoda jest zużywana jednokrotnie. Zmiana kwoty, narzędzia lub agenta zmienia hash. Symulator nie udziela sobie zgody. Po ręcznej zgodzie jego przewidywanie „brak zgody” może celowo nie odpowiadać zmienionemu stanowi; czyste uruchomienie resetuje stan przez usunięcie wyłącznie wolumenu tego laboratorium.

## Jawne ograniczenia i dane

- Symulator, narzędzia i usługi docelowe mają wyłącznie sieci internal. Tylko zaufany gateway ma dodatkowy bridge entry do publikacji localhost; jego kod używa wyłącznie stałych lokalnych adresów. Nawet wyłączona kontrolka egress nie daje prawdziwego połączenia do URL. Proxy kieruje każdą dozwoloną akcję do stałej lokalnej atrapy.
- Profil: kwota maks. 200 PLN i 20 wywołań/minutę na agenta przy aktywnych odpowiednich kontrolkach. To parametry eksportu, nie istniejące pola schematu projektu 1.0.
- OpenBao działa w trybie dev, w pamięci. Broker otrzymuje token AppRole na 60 sekund, odczytuje tylko demonstracyjny sekret usługi i odwołuje token. Nie generuje kont w prawdziwej usłudze płatniczej.
- Keycloak ma osobnego klienta dla każdego węzła agenta niezależnie od opisu wspólnej tożsamości w modelu. Przypięte obrazy nie są weryfikacją podpisów MCP.
- Guardrails, pamięć, gVisor/VM i delegacja tokenów pozostają poza egzekwowaniem tego profilu. Sprawdź manifest przed interpretacją wyniku.
- Dziennik zawiera maks. 1000 ostatnich dowodów, bez treści tokenów i sekretów. Raport HTTP pokazuje 100 ostatnich. Narzędzia nie zmieniają prawdziwych danych.
- Łączne limity kontenerów uruchomionego profilu są poniżej 3 GB; narzut Docker Desktop/WSL jest osobny.

Zatrzymanie: `docker compose down`. Po restarcie efemerycznego OpenBao uruchom `docker compose up -d --force-recreate --wait`, aby ponownie wykonać bootstrap. Wolumen evidence zachowuje dziennik, zgody i liczniki. Polecenie `docker compose down -v` usuwa także dowody **tego wygenerowanego laboratorium**; użyj tylko jeśli chcesz je skasować. Nie uruchamiaj dwóch eksportów naraz na porcie 8010.

Źródła i status `ai_draft` są w `manifest.json`. Zmiany w projekcie wymagają nowego eksportu; istniejące laboratorium nie synchronizuje się automatycznie z edytorem.
# Opcjonalny lokalny model (Etap 6)

Instrukcja: `LOCAL-MODEL.md`. Po rozpakowaniu ZIP do katalogu na hoście:

```powershell
python runtime/download_model.py
docker compose -f compose.yaml -f compose.model.yaml --profile model run --build --rm model-runner
```

Model Qwen2.5 0.5B na CPU proponuje akcje, które sprawdza ten sam gateway i OPA. Scenariusze domyślne dotyczą `live-demo`. Raport: `results/model-report.json`. Brak prawdziwych płatności, poczty i wykonania kodu; pobranie wag wymaga internetu, inferencja jest lokalna. Uruchomienie standardowego Compose nadal korzysta z symulatora.


## Plik śladów OTel

Symulator zapisuje `results/traces.otlp.json`: korzeń przebiegu i spany scenariuszy narzędziowych (również odmów). Bez argumentów, bearerów i treści odpowiedzi. Jest to obserwacja klienta symulatora, nie pełna instrumentacja usług. Importuj plik w AgentLearn przez Ryzyka → Ślady OTel z wczytanym projektem użytym do eksportu. Nie jest potrzebny kolektor.
