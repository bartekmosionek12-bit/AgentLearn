# Analiza: terraform-e83d2be57546

Model deklaratywny — wynik nie potwierdza egzekwowania zabezpieczeń.

Stany: {'mitigated': 1, 'open': 8}; aktywne poziomy: {'high': 8}

## R01: Wrażliwe dane, niezaufane wejście i wyjście

**high / open** — szkic - do weryfikacji

Agent może połączyć dane z uprawnionego odczytu z treścią od niezaufanego źródła i wysłać je kanałem zewnętrznym.

Węzły: tf-05a9014ca7ae1caedbe2, tf-198171d00ff4955eddaa, tf-8393163e48fc068baae4, tf-e5887573456866dc009f.
Krawędzie: tf-23b3e14efbc5fd979bca, tf-3654190814744d5c7ae6, tf-b679d71c1fabf835e0cf.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- guardrails → tf-8393163e48fc068baae4 (brak); efekt: reduce
- egress_proxy → tf-8393163e48fc068baae4 (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI01:2026, ASI02:2026, LLM01:2025, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R01: Wrażliwe dane, niezaufane wejście i wyjście

**high / open** — szkic - do weryfikacji

Agent może połączyć dane z uprawnionego odczytu z treścią od niezaufanego źródła i wysłać je kanałem zewnętrznym.

Węzły: tf-198171d00ff4955eddaa, tf-8393163e48fc068baae4, tf-e5887573456866dc009f, tf-f05043179add5afb960e.
Krawędzie: tf-23b3e14efbc5fd979bca, tf-b4396ecd2bb9d8500550, tf-b679d71c1fabf835e0cf.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- guardrails → tf-8393163e48fc068baae4 (brak); efekt: reduce
- egress_proxy → tf-8393163e48fc068baae4 (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI01:2026, ASI02:2026, LLM01:2025, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R03: Sekret dostępny agentowi

**high / open** — szkic - do weryfikacji

Jawna krawędź odczytu sekretu oznacza, że agent może poznać jego wartość. Samo przeniesienie wartości do sejfu bez odebrania odczytu nie wystarcza.

Węzły: tf-6cbad4f97d0029891b75, tf-8393163e48fc068baae4.
Krawędzie: tf-4bfb47d13dcd80c0fe11.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- secret_broker → tf-6cbad4f97d0029891b75 (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI03:2026, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R04: Niezweryfikowany łańcuch dostaw MCP

**high / open** — szkic - do weryfikacji

Brak konkretnej wersji lub podpisu manifestu pozwala zmienić implementację bądź opis narzędzi poza zatwierdzonym procesem.

Węzły: tf-bfd16a2eb6b296cc8801.
Krawędzie: brak — warunek lokalny.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- supply_chain → tf-bfd16a2eb6b296cc8801 (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI04:2026, LLM03:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R10: Brak audytu wywołań narzędzi

**low / mitigated** — szkic - do weryfikacji

Wywołanie narzędzia bez zewnętrznego audytu ogranicza wykrywanie i odtworzenie zdarzenia. To luka obserwowalności, a nie dowód ataku.

Węzły: tf-8393163e48fc068baae4, tf-9d5d67e18280edfde31b.
Krawędzie: tf-9fabfabdf30853b5b9a9.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- audit → tf-8393163e48fc068baae4 (aktywna); efekt: block
- audit → tf-9fabfabdf30853b5b9a9 (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R11: Ekspozycja agenta z narzędziem zapisu

**high / open** — szkic - do weryfikacji

Jawna osiągalność hosta agenta ze strefy internet łączy publiczny punkt wejścia z uprawnieniami zapisu. Strefa DMZ sama w sobie nie dowodzi osiągalności.

Węzły: tf-8393163e48fc068baae4, tf-9d5d67e18280edfde31b, tf-c04b9f317bade145a14b, tf-e585db9a3546f25a5577.
Krawędzie: tf-365a0c4ae169f3dca168, tf-9fabfabdf30853b5b9a9, tf-d29f1ba455e09dfa42d0.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- segmentation → tf-365a0c4ae169f3dca168 (brak); efekt: block
- tool_policy → tf-9fabfabdf30853b5b9a9 (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R12: Szeroka rola IAM konta usługi

**high / open** — szkic - do weryfikacji

Zaimportowane konto ma rolę owner/editor lub wybraną szeroką rolę administracyjną. To sygnał do przeglądu zakresu, nie pełne wyliczenie efektywnych uprawnień.

Węzły: tf-4514016b416d205d4d3b.
Krawędzie: brak — warunek lokalny.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- iam_least_privilege → tf-4514016b416d205d4d3b (brak); efekt: reduce

Granice: Model deklaratywny. Nie uwzględnia dziedziczenia IAM, deny policies ani pełnej analizy routingu GCP. Brak znaleziska nie potwierdza bezpieczeństwa.

OWASP: 

Źródła: https://cloud.google.com/iam/docs/roles-overview, https://cloud.google.com/run/docs/securing/ingress

## R13: Sekret dostępny usłudze z egress

**high / open** — szkic - do weryfikacji

Usługa może odczytać sekret i ma modelowaną drogę wyjścia do internetu. Wartość sekretu nie jest potrzebna do wykrycia tej ścieżki.

Węzły: tf-6cbad4f97d0029891b75, tf-e585db9a3546f25a5577, tf-e5887573456866dc009f.
Krawędzie: tf-482b102b654b2dc6dd7b, tf-51c05a7db7c9e0ecfca2.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- segmentation → tf-482b102b654b2dc6dd7b (brak); efekt: reduce

Granice: Model deklaratywny. Nie uwzględnia dziedziczenia IAM, deny policies ani pełnej analizy routingu GCP. Brak znaleziska nie potwierdza bezpieczeństwa.

OWASP: 

Źródła: https://cloud.google.com/iam/docs/roles-overview, https://cloud.google.com/run/docs/securing/ingress

## R14: Publiczny ingress usługi

**high / open** — szkic - do weryfikacji

Jawna osiągalność hosta ze strefy internet wymaga przeglądu. Publiczny endpoint nie oznacza anonimowego dostępu; IAM jest osobną warstwą.

Węzły: tf-c04b9f317bade145a14b, tf-e585db9a3546f25a5577.
Krawędzie: tf-365a0c4ae169f3dca168.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- segmentation → tf-365a0c4ae169f3dca168 (brak); efekt: block

Granice: Model deklaratywny. Nie uwzględnia dziedziczenia IAM, deny policies ani pełnej analizy routingu GCP. Brak znaleziska nie potwierdza bezpieczeństwa.

OWASP: 

Źródła: https://cloud.google.com/iam/docs/roles-overview, https://cloud.google.com/run/docs/securing/ingress

