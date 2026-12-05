# Etap 14 — checklisty organizacyjne

Data: 2026-12-05. Status treści: szkic do weryfikacji.

## Zrobione

Trzy dotychczasowe szkielety są dostępne w panelu Packi: NIST AI RMF 1.0,
ISO/IEC 42001:2023 (publiczny opis) oraz EU AI Act (przegląd Komisji).
Każdy zawiera cztery autorskie pozycje, pytania, wymagane dowody i źródła.
Identyfikatory AL-* są wewnętrzne, nie udają numerów klauzul.

Powiązane wyniki istniejących reguł można podświetlić na grafie jako materiał
pomocniczy. Ocena pozycji zawsze pozostaje ręczna, również przy braku znalezisk,
pustym grafie i zadeklarowanych zabezpieczeniach. Nie zwiększa automatycznego
pokrycia macierzy OWASP. UI pokazuje zakres, datę sprawdzenia źródeł i ograniczenia.

## Uruchomienie

Lokalnie: http://127.0.0.1:8000/ → Ryzyka → Packi → zaznacz NIST/ISO/EU →
Zastosuj packi → rozwiń pozycję. Dowody zbiera i ocenia odpowiedzialna osoba
poza aplikacją; nie dodano magazynu dokumentów ani zapisywania decyzji audytowych.
Szczegóły formatu i źródła: [PACKS](../docs/PACKS.md).

## Testy

- Pełny pytest z włączonym Terraform validate i Checkov: **258 passed**.
- Ruff: wszystkie sprawdzenia przeszły. Build Vite: przeszedł.
- Playwright dla packów i rozszerzeń: **6 passed**. Nie powtarzano pozostałych
  przepływów UI, ponieważ zmiana dotyczy katalogu i panelu packów.
- Test każdej nowej pozycji przed/po zabezpieczeniach, pusty graf, brak mutacji,
  pomocnicze znaleziska bez automatycznego zaliczenia i bez pokrycia OWASP.
- Zrzut panelu sprawdzono wizualnie: `screenshots/stage-14-manual-packs.jpg`.

## Granice

To autorskie materiały przygotowawcze, nie pełne packi zgodności ani certyfikacja.
Nie uzyskano pełnego tekstu ISO i nie odtworzono jego klauzul. Bezpośredni odczyt
EUR-Lex był zablokowany weryfikacją przeglądarki; użyto publicznego przeglądu Komisji,
bez interpretacji konkretnych artykułów i terminów. Kwalifikacja zastosowania oraz
aktualny stan prawny wymagają odrębnego sprawdzenia. NIST jest przypięty do 1.0;
checklista AgentLearn nie zastępuje ciągłego procesu zarządzania ryzykiem.

Nie zmieniano wdrożeń GCP, potoku skanerów ani istniejących reguł ryzyka.
