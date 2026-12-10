"""Offline resource proposals. No runtime enforcement or cloud calls."""
import hashlib
from typing import Literal

from pydantic import Field

from adr.models import Id, Strict
from adr.terraform_fixes import literal


class SecurityOptions(Strict):
    kind: Literal['model_armor', 'pam']
    target: Id
    duration_seconds: int = Field(default=900, ge=300, le=3600, strict=True)
    role: Literal['roles/logging.viewer', 'roles/storage.objectViewer'] = 'roles/logging.viewer'


def generate_security(project, options):
    node = next((n for n in project.nodes if n.id == options.target), None)
    types = {'model_armor': {'agent', 'mcp_server', 'compute_unit'}, 'pam': {'identity'}}
    if node is None or node.type not in types[options.kind]:
        raise ValueError('Select a target of the required type')
    suffix = hashlib.sha256((project.id + ':' + node.id).encode()).hexdigest()[:10]
    name = 'am_' + options.kind + '_' + suffix
    variables = [name + '_project']
    if options.kind == 'model_armor':
        variables.append(name + '_location')
        code = f'''resource "google_model_armor_template" "{name}" {{
  project     = var.{name}_project
  location    = var.{name}_location
  template_id = "am-armor-{suffix}"
  filter_config {{
    pi_and_jailbreak_filter_settings {{
      filter_enforcement = "ENABLED"
      confidence_level   = "MEDIUM_AND_ABOVE"
    }}
    malicious_uri_filter_settings {{
      filter_enforcement = "ENABLED"
    }}
    sdp_settings {{
      basic_config {{
        filter_enforcement = "ENABLED"
      }}
    }}
  }}
  template_metadata {{
    log_sanitize_operations = false
  }}
}}
'''
        instructions = [
            'Wybierz projekt i obsługiwaną lokalizację; sprawdź dostępność API, koszty, rezydencję danych i minimalne uprawnienia wywołującej usługi.',
            'Szablon nie jest podłączony do wskazanego węzła. Dodaj wywołania sanitizacji promptów i odpowiedzi lub wspieraną integrację, przed użyciem wyniku przez model/narzędzie.',
            'Obsłuż wykrycie, timeout i błąd usługi według jawnej polityki. Przetestuj blokadę/odmowę i false positives na danych TEST; nie wysyłaj prawdziwych sekretów.',
            'Wyłączono logowanie sanitizacji w szablonie. Osobno sprawdź logi aplikacji i platformy oraz retencję. Detekcja nie zastępuje IAM, izolacji ani walidacji argumentów.',
        ]
        resource = 'model_armor_template'
    else:
        variables += [name + '_requester', name + '_approver']
        code = f'''resource "google_privileged_access_manager_entitlement" "{name}" {{
  entitlement_id       = "am-pam-{suffix}"
  location             = "global"
  parent               = "projects/${{var.{name}_project}}"
  max_request_duration = {literal(str(options.duration_seconds) + 's')}
  requester_justification_config {{
    unstructured {{}}
  }}
  eligible_users {{
    principals = ["user:${{var.{name}_requester}}"]
  }}
  privileged_access {{
    gcp_iam_access {{
      resource      = "//cloudresourcemanager.googleapis.com/projects/${{var.{name}_project}}"
      resource_type = "cloudresourcemanager.googleapis.com/Project"
      role_bindings {{
        role = {literal(options.role)}
      }}
    }}
  }}
  approval_workflow {{
    manual_approvals {{
      require_approver_justification = true
      steps {{
        approvals_needed = 1
        approvers {{
          principals = ["user:${{var.{name}_approver}}"]
        }}
      }}
    }}
  }}
  lifecycle {{
    precondition {{
      condition     = lower(trimspace(var.{name}_requester)) != lower(trimspace(var.{name}_approver))
      error_message = "Requester and approver must be distinct users."
    }}
  }}
}}
'''
        instructions = [
            'To propozycja dostępu operatora do całego projektu, nie automatyczna konwersja konta usługi na JIT. Wskaż jawnie projekt oraz dwóch różnych użytkowników (adresy e-mail).',
            'Sprawdź zakres roli: odczyt na poziomie projektu może obejmować wiele zasobów. Ten eksport oferuje tylko logging.viewer lub storage.objectViewer, czas 5–60 minut.',
            'Włącz i skonfiguruj PAM zgodnie z wymaganiami projektu oraz uprawnieniami agenta usługi. Eksport nie nadaje uprawnień agentowi PAM ani nie tworzy bieżącego grantu.',
            'Zaplanuj osobne żądanie, uzasadnienie, zatwierdzenie, wygaśnięcie i awaryjne odebranie grantu. Nie traktuj zatwierdzenia PAM jako zgody na pojedynczą akcję narzędzia.',
            'Entitlement nie usuwa stałych ról wskazanej tożsamości. Przejrzyj istniejące nadania i testy ciągłości działania przed ich ręcznym ograniczeniem.',
        ]
        resource = 'privileged_access_manager_entitlement'
    declarations = ''.join(f'variable "{v}" {{\n  type = string\n}}\n\n' for v in variables)
    return {'filename': options.kind + '_' + suffix + '.tf', 'code': declarations + code,
            'target': node.id, 'variables': variables, 'instructions': instructions,
            'sources': [f'https://registry.terraform.io/providers/hashicorp/google/7.12.0/docs/resources/{resource}'],
            'review_status': 'ai_draft', 'enforced': False,
            'notice': 'Propozycja do przeglądu. Graf i status kontrolek nie zmieniają się. Wykonaj fmt, validate, plan i test integracji; aplikacja niczego nie wdraża.'}
