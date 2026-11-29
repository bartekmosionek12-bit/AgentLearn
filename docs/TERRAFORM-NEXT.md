# Następny etap: import Terraforma

Zakres przyjęty 2026-11-29 i zrealizowany po akceptacji Etapu 5. Aktualna instrukcja: [TERRAFORM.md](TERRAFORM.md); raport: [STAGE-TERRAFORM.md](../reports/STAGE-TERRAFORM.md). Poniżej zachowano uzgodniony zakres.

- Wyłącznie offline JSON `terraform show -json`: plan i stan, bez parsowania `.tf` i bez połączeń z GCP.
- Cloud Run v2 → compute_unit, agent/MCP według etykiet lub adnotacji.
- Service accounts → tożsamości; model relacji dopracować bez błędnego przypisywania `runs_on` do konta.
- IAM member/binding → uprawnienia z nazwami ról; Storage/Firestore → data_store; Secret Manager → wyłącznie metadane secret.
- Sieć, firewall, ingress/egress → strefy i osiągalność; nieznane zasoby raportować jako unmapped.
- Etykiety `agent_role`, `tool_class` i opcjonalny YAML powiązany z adresami zasobów; dokumentacja oraz przykłady A2A/MCP.
- Graf w edytorze z oznaczeniem plan/stan oraz istniejącą analizą; reguły dla lethal trifecta, szerokiego IAM, publicznego ingress i sekretu dostępnego usłudze z egress.
- Fikcyjne fixtures z prefiksami TEST_/am-, test każdego mapowania, unmapped oraz ryzyk na importowanym grafie.
- JSON Terraform może zawierać wartości wrażliwe: importer nie przenosi wartości sekretów, nie zapisuje surowego wejścia.
- STOP: raport, instrukcja, testy, ograniczenia i akceptacja użytkownika.

Poza tym etapem: Cloud Asset Inventory i porównanie kodu z faktycznym stanem (dryf).
