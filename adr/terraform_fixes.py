"""Pure offline IAM suggestions and before/after comparison; never reads/writes HCL."""
import hashlib
import json
import re

import yaml

from adr.catalog import ROOT, catalog
from adr.engine import analyze


def education():
    return yaml.safe_load((ROOT / "content/terraform-fixes.yaml").read_text(encoding="utf-8"))


def literal(value):
    return json.dumps(value, ensure_ascii=False).replace("${", "$${").replace("%{", "%%{")


def reference(address, expected):
    """Allow resource traversals only, never arbitrary imported HCL expressions."""
    match = re.fullmatch(r'(google_[a-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_-]*)(\[(?:[0-9]+|"(?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*")\])?', address or "")
    if not match or match[1] != expected:
        raise ValueError("Resource requires module-local export or a reviewed Terraform reference")
    index = match[3]
    if index:
        key = json.loads(index[1:-1])
        index = "[" + (literal(key) if isinstance(key, str) else str(key)) + "]"
    return match[1] + "." + match[2] + (index or "")


def block(type_, name, fields):
    width = max(map(len, fields))
    return f'resource "{type_}" "{name}" {{\n' + "".join(
        f"  {key.ljust(width)} = {value}\n" for key, value in fields.items()) + "}\n"


def resource_type(node):
    if node.tf_address:
        # This is classification only; reference() separately checks the complete address.
        match = re.search(r'(google_[a-z0-9_]+)\.[A-Za-z_]', node.tf_address)
        return match[1] if match else None
    return {"identity": "google_service_account", "secret": "google_secret_manager_secret"}.get(node.type) or (
        "google_storage_bucket" if node.type == "data_store" and node.attributes.kind == "files" else None)


def generate(project):
    info, cat = education(), catalog()
    nodes = {n.id: n for n in project.nodes}
    manual, pending, grants, resources, variables = [], [], [], {}, {}
    lines = ["# AgentLearn: propozycje IAM do przegladu; niczego nie wdrazamy.\n"
             "# Dodanie uprawnienia nie usuwa szerokiej roli. Najpierw sprawdz plan.\n"]

    def note(target, text, addresses=None):
        item = {"target": target, "tf_addresses": sorted(set(addresses or [])), "instruction": text}
        if item not in manual:
            manual.append(item)

    def ref(node, kind):
        if node.tf_address:
            return reference(node.tf_address, kind)
        if node.provenance != "manual":
            raise ValueError("Imported element without Terraform address requires manual mapping")
        name = "am_" + node.id.replace("-", "_") + "_" + hashlib.sha256(node.id.encode()).hexdigest()[:6]
        if name not in resources:
            variables["am_project_id"] = 'variable "am_project_id" {\n  type = string\n}\n'
            if kind == "google_service_account":
                account = "am-" + hashlib.sha256(node.id.encode()).hexdigest()[:20]
                fields = {"project": "var.am_project_id", "account_id": literal(account)}
            elif kind == "google_storage_bucket":
                variable = name + "_bucket_name"
                variables[variable] = f'variable "{variable}" {{\n  type = string\n}}\n'
                fields = {"project": "var.am_project_id", "name": "var." + variable, "location": '"EU"',
                          "uniform_bucket_level_access": "true"}
            elif kind == "google_secret_manager_secret":
                # Secret metadata only; no secret version/value is generated.
                fields = {"project": "var.am_project_id", "secret_id": literal("am-" + hashlib.sha256(node.id.encode()).hexdigest()[:20])}
            else:
                raise ValueError("New resource requires application-specific configuration")
            rendered = block(kind, name, fields)
            if kind == "google_secret_manager_secret":
                rendered = rendered[:-2] + "  replication {\n    auto {}\n  }\n}\n"
            resources[name] = "# Nowy zasob dla recznie dodanego elementu; sprawdz nazwe i lokalizacje.\n" + rendered
        return kind + "." + name

    for identity in (n for n in project.nodes if n.type == "identity"):
        broad = set(identity.attributes.roles) & set(cat["risks"]["R12"]["patterns"][0]["nodes"]["i"]["where"]["attributes.roles"]["contains_any"])
        if broad:
            addresses = {a for e in project.edges if e.source == identity.id and broad.intersection(e.iam_roles)
                         for a in [e.tf_address, *e.tf_addresses] if a}
            note(identity.id, "Ręcznie usuń/zawęź nadania " + ", ".join(sorted(broad)) +
                 " w swoim kodzie. Adresy obejmują źródła scalonych relacji: sprawdź, które nadaje tę rolę. "
                 "Sprawdź wszystkich członków i zakres roli; nie usuwaj całego binding. "
                 "Dodanie poniższych member nie usuwa tych ról. Wykonaj nowy plan i testy aplikacji.",
                 addresses or ([identity.tf_address] if identity.tf_address else []))

    seen = set()
    for edge in project.edges:
        source, target = nodes[edge.source], nodes[edge.target]
        if source.type != "identity":
            continue
        kind = resource_type(target)
        spec = info["grants"].get(kind, {}).get(edge.type)
        if not spec:
            if edge.type in {"reads", "writes", "calls"}:
                note(target.id, "Ten typ celu/operacji wymaga ręcznego doboru uprawnień; brak kodu IAM.", [target.tf_address] if target.tf_address else [])
            continue
        role = spec["role"]
        pair = (source.id, target.id, role)
        if pair in seen:
            continue
        seen.add(pair)
        if role in edge.iam_roles:
            note(edge.id, "Rola " + role + " jest już zadeklarowana; nie generujemy drugiego zasobu zarządzającego tym samym nadaniem.", edge.tf_addresses)
            continue
        # Validate both references before recording new resources.
        try:
            for n, k in ((source, "google_service_account"), (target, kind)):
                if n.tf_address:
                    reference(n.tf_address, k)
                elif n.provenance != "manual":
                    raise ValueError("Missing reference")
            account, dest = ref(source, "google_service_account"), ref(target, kind)
        except ValueError:
            note(edge.id, "Nie można bezpiecznie odwołać się do zasobu. Dla modułu potomnego dodaj zmianę wewnątrz modułu lub udostępnij output; nie odwołuj się do jego wnętrza z root.",
                 [a for a in (source.tf_address, target.tf_address) if a])
            continue
        fields = {"bucket": dest + ".name"} if kind == "google_storage_bucket" else (
            {"secret_id": dest + ".id", "project": dest + ".project"} if kind == "google_secret_manager_secret" else
            {"project": dest + ".project", "location": dest + ".location", "name": dest + ".name"})
        fields.update(role=literal(role), member='"serviceAccount:${' + account + '.email}"')
        name = "am_grant_" + hashlib.sha256("/".join(pair).encode()).hexdigest()[:16]
        grants.append({"source": source.id, "target": target.id, "role": role, "resource": spec["resource"], "name": name})
        lines.append(block(spec["resource"], name, fields))

    for control in project.controls:
        if control.enabled:
            item = cat["controls"][control.control]
            pending.append({"control": control.control, "target": control.target,
                            "enforcement_level": item["enforcement_level"], "title": item["title"],
                            "instruction": item["description"], "status": "manual"})
    # Missing application/process controls are actionable too, not just attached declarations.
    for finding in analyze(project)["findings"]:
        for option in finding["mitigation_options"]:
            for req in option["requires_all"]:
                item = cat["controls"][req["control"]]
                if item["enforcement_level"] != "infrastructure" and not any(
                    x["control"] == req["control"] and x["target"] == req["target"] for x in pending
                ):
                    pending.append({"control": req["control"], "target": req["target"], "title": item["title"],
                                    "enforcement_level": item["enforcement_level"], "instruction": item["description"], "status": "manual"})
    code = "\n".join([lines[0], *variables.values(), *resources.values(), *lines[1:]])
    return {"filename": "security_fixes.tf", "code": code, "grants": grants, "manual_changes": manual,
            "other_controls": pending, "education": info,
            "project_sha256": hashlib.sha256(json.dumps(project.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()}


def compare(before, after):
    def index(project):
        nodes = {n.id: n for n in project.nodes}
        result = {}
        for f in analyze(project)["findings"]:
            # Stable across project IDs and importer-generated IDs; preserve semantic subnode type.
            path = sorted((nodes[n].tf_address or n, nodes[n].type) for n in f["path"]["nodes"])
            edge_map = {e.id: e for e in project.edges}
            relations = sorted((edge_map[e].type, nodes[edge_map[e].source].tf_address or edge_map[e].source,
                                nodes[edge_map[e].target].tf_address or edge_map[e].target)
                               for e in f["path"]["edges"])
            key = (f["rule_id"], json.dumps([path, relations]))
            result[key] = {"rule_id": f["rule_id"], "title": f["title"], "status": f["status"], "severity": f["severity"], "path": f["path"]}
        return result
    old, new = index(before), index(after)
    return {"resolved": [v for k, v in old.items() if k not in new],
            "remaining": [{"before": old[k], "after": new[k]} for k in old if k in new],
            "added": [v for k, v in new.items() if k not in old],
            "warning": "Porównanie dopasowań grafu, nie dowód wdrożenia. Usunięcie zasobu lub zmiana adnotacji też może usunąć znalezisko."}
