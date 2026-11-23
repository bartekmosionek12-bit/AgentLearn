# Analiza: customer-service-hardened

Model deklaratywny — wynik nie potwierdza egzekwowania zabezpieczeń.

Stany: {'mitigated': 9, 'open': 5, 'reduced': 2}; aktywne poziomy: {'high': 5, 'medium': 2}

## R01: Wrażliwe dane, niezaufane wejście i wyjście

**medium / reduced** — szkic - do weryfikacji

Agent może połączyć dane z uprawnionego odczytu z treścią od niezaufanego źródła i wysłać je kanałem zewnętrznym.

Węzły: customer, customers, mail, read-customer, send-mail, support.
Krawędzie: call-mail, call-read, customer-input, customer-read, mail-send.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- egress_proxy → call-mail (aktywna); efekt: reduce
- human_approval → call-mail (brak); efekt: reduce
- guardrails → support (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI01:2026, ASI02:2026, LLM01:2025, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R01: Wrażliwe dane, niezaufane wejście i wyjście

**medium / reduced** — szkic - do weryfikacji

Agent może połączyć dane z uprawnionego odczytu z treścią od niezaufanego źródła i wysłać je kanałem zewnętrznym.

Węzły: customers, knowledge, mail, read-customer, send-mail, support.
Krawędzie: call-mail, call-read, customer-read, mail-send, rag-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- egress_proxy → call-mail (aktywna); efekt: reduce
- human_approval → call-mail (brak); efekt: reduce
- guardrails → support (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI01:2026, ASI02:2026, LLM01:2025, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R02: Niezaufane wejście i operacja wysokiego wpływu

**low / mitigated** — szkic - do weryfikacji

Treść spoza granicy zaufania może wpłynąć na płatność, usunięcie zasobu lub komunikację wykonywaną narzędziem.

Węzły: customer, refund, support.
Krawędzie: call-refund, customer-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- human_approval → call-refund (brak); efekt: block
- human_approval → support (aktywna); efekt: block
- tool_policy → call-refund (brak); efekt: reduce
- limits → call-refund (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R02: Niezaufane wejście i operacja wysokiego wpływu

**low / mitigated** — szkic - do weryfikacji

Treść spoza granicy zaufania może wpłynąć na płatność, usunięcie zasobu lub komunikację wykonywaną narzędziem.

Węzły: customer, send-mail, support.
Krawędzie: call-mail, customer-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- human_approval → call-mail (brak); efekt: block
- human_approval → support (aktywna); efekt: block
- tool_policy → call-mail (brak); efekt: reduce
- limits → call-mail (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R02: Niezaufane wejście i operacja wysokiego wpływu

**low / mitigated** — szkic - do weryfikacji

Treść spoza granicy zaufania może wpłynąć na płatność, usunięcie zasobu lub komunikację wykonywaną narzędziem.

Węzły: knowledge, refund, support.
Krawędzie: call-refund, rag-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- human_approval → call-refund (brak); efekt: block
- human_approval → support (aktywna); efekt: block
- tool_policy → call-refund (brak); efekt: reduce
- limits → call-refund (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R02: Niezaufane wejście i operacja wysokiego wpływu

**low / mitigated** — szkic - do weryfikacji

Treść spoza granicy zaufania może wpłynąć na płatność, usunięcie zasobu lub komunikację wykonywaną narzędziem.

Węzły: knowledge, send-mail, support.
Krawędzie: call-mail, rag-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- human_approval → call-mail (brak); efekt: block
- human_approval → support (aktywna); efekt: block
- tool_policy → call-mail (brak); efekt: reduce
- limits → call-mail (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R03: Sekret dostępny agentowi

**low / mitigated** — szkic - do weryfikacji

Jawna krawędź odczytu sekretu oznacza, że agent może poznać jego wartość. Samo przeniesienie wartości do sejfu bez odebrania odczytu nie wystarcza.

Węzły: payment-key, support.
Krawędzie: secret-read.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- secret_broker → payment-key (aktywna); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI03:2026, LLM02:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R04: Niezweryfikowany łańcuch dostaw MCP

**high / open** — szkic - do weryfikacji

Brak konkretnej wersji lub podpisu manifestu pozwala zmienić implementację bądź opis narzędzi poza zatwierdzonym procesem.

Węzły: crm-mcp.
Krawędzie: brak — warunek lokalny.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- supply_chain → crm-mcp (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI04:2026, LLM03:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R05: Brak tożsamości agenta

**high / open** — szkic - do weryfikacji

Brak własnej tożsamości utrudnia ograniczenie uprawnień, odwołanie dostępu i przypisanie działań konkretnemu agentowi.

Węzły: support.
Krawędzie: brak — warunek lokalny.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- agent_identity → support (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI03:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R07: Niezaufane wejście do pamięci długoterminowej

**high / open** — szkic - do weryfikacji

Agent z pamięcią długoterminową przyjmuje niezaufane wejście. Konserwatywnie zakładamy możliwość utrwalenia tej treści i ponownego użycia jako kontekstu.

Węzły: customer, support.
Krawędzie: customer-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- memory_provenance → support (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI06:2026, LLM04:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R07: Niezaufane wejście do pamięci długoterminowej

**high / open** — szkic - do weryfikacji

Agent z pamięcią długoterminową przyjmuje niezaufane wejście. Konserwatywnie zakładamy możliwość utrwalenia tej treści i ponownego użycia jako kontekstu.

Węzły: knowledge, support.
Krawędzie: rag-input.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- memory_provenance → support (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI06:2026, LLM04:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R10: Brak audytu wywołań narzędzi

**low / mitigated** — szkic - do weryfikacji

Wywołanie narzędzia bez zewnętrznego audytu ogranicza wykrywanie i odtworzenie zdarzenia. To luka obserwowalności, a nie dowód ataku.

Węzły: read-customer, support.
Krawędzie: call-read.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- audit → support (aktywna); efekt: block
- audit → call-read (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R10: Brak audytu wywołań narzędzi

**low / mitigated** — szkic - do weryfikacji

Wywołanie narzędzia bez zewnętrznego audytu ogranicza wykrywanie i odtworzenie zdarzenia. To luka obserwowalności, a nie dowód ataku.

Węzły: refund, support.
Krawędzie: call-refund.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- audit → support (aktywna); efekt: block
- audit → call-refund (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R10: Brak audytu wywołań narzędzi

**low / mitigated** — szkic - do weryfikacji

Wywołanie narzędzia bez zewnętrznego audytu ogranicza wykrywanie i odtworzenie zdarzenia. To luka obserwowalności, a nie dowód ataku.

Węzły: send-mail, support.
Krawędzie: call-mail.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- audit → support (aktywna); efekt: block
- audit → call-mail (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R10: Brak audytu wywołań narzędzi

**low / mitigated** — szkic - do weryfikacji

Wywołanie narzędzia bez zewnętrznego audytu ogranicza wykrywanie i odtworzenie zdarzenia. To luka obserwowalności, a nie dowód ataku.

Węzły: support, update-order.
Krawędzie: call-update.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- audit → support (aktywna); efekt: block
- audit → call-update (brak); efekt: block

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

## R11: Ekspozycja agenta z narzędziem zapisu

**high / open** — szkic - do weryfikacji

Jawna osiągalność hosta agenta ze strefy internet łączy publiczny punkt wejścia z uprawnieniami zapisu. Strefa DMZ sama w sobie nie dowodzi osiągalności.

Węzły: internet, server, support, update-order.
Krawędzie: call-update, public-entry, support-host.

Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):

- segmentation → public-entry (brak); efekt: block
- tool_policy → call-update (brak); efekt: reduce

Granice: Wniosek dotyczy wyłącznie jawnych relacji modelu. Kontrolki są deklaracją wdrożenia, nie dowodem działania. Brak znaleziska nie oznacza bezpieczeństwa całego systemu.

OWASP: ASI02:2026, LLM06:2025

Źródła: https://genai.owasp.org/top-10-for-agentic-applications-2026/, https://genai.owasp.org/llm-top-10/

