"""Bounded declarative subgraph matching. No eval, execution or network calls."""
import hashlib
from collections import Counter

from adr.catalog import catalog
from adr.models import Project


class AnalysisLimit(ValueError):
    pass


def get(obj, path):
    for part in path.split("."):
        obj = obj.get(part) if isinstance(obj, dict) else None
    return obj


def matches(obj, spec):
    if spec.get("type") and obj["type"] not in spec["type"]:
        return False
    for path, predicate in spec.get("where", {}).items():
        value = get(obj, path)
        for op, expected in predicate.items():
            if op == "eq":
                ok = value == expected
            elif op == "ne":
                ok = value != expected
            elif op == "in":
                ok = value in expected
            elif op == "not_in":
                ok = value not in expected
            elif op == "contains_any":
                ok = isinstance(value, list) and any(item in expected for item in value)
            else:
                raise ValueError(f"Unknown predicate operator: {op}")
            if not ok:
                return False
    return True


def witnesses(project, pattern, budget):
    candidates = {alias: sorted([n for n in project["nodes"] if matches(n, spec)], key=lambda n: n["id"])
                  for alias, spec in pattern["nodes"].items()}
    # Most constrained aliases first; prune every already-bound relation.
    aliases = sorted(candidates, key=lambda a: (len(candidates[a]), a))
    edge_index = {(e["source"], e["type"], e["target"]): e for e in project["edges"]}

    def visit(bound, depth):
        budget[0] -= 1
        if budget[0] < 0:
            raise AnalysisLimit("Graph matching budget exceeded; split the project")
        evidence = {}
        for spec in pattern.get("edges", []):
            if spec["source"] in bound and spec["target"] in bound:
                edge = edge_index.get((bound[spec["source"]]["id"], spec["type"],
                                       bound[spec["target"]]["id"]))
                if not edge or not matches(edge, {"where": spec.get("where", {})}):
                    return
                evidence[spec["alias"]] = edge
        for pair in pattern.get("equal", []):
            left, right = (p.split(".", 1) for p in pair)
            if left[0] in bound and right[0] in bound:
                if get(bound[left[0]], left[1]) != get(bound[right[0]], right[1]):
                    return
        if depth == len(aliases):
            yield {**bound, **evidence}
            return
        alias = aliases[depth]
        for node in candidates[alias]:
            if node["id"] not in {n["id"] for n in bound.values()}:
                yield from visit({**bound, alias: node}, depth + 1)

    yield from visit({}, 0)


def analyze(project: Project):
    data = project.model_dump(mode="json")
    active = {(c.target, c.control) for c in project.controls if c.enabled}
    findings = {}
    budget = [100_000]
    for rule in catalog()["risks"].values():
        for pattern in rule["patterns"]:
            for binding in witnesses(data, pattern, budget):
                node_ids = sorted({v["id"] for k, v in binding.items() if k in pattern["nodes"]})
                edge_ids = sorted({v["id"] for k, v in binding.items() if k not in pattern["nodes"]})
                key = rule["id"] + ":" + ",".join(node_ids + edge_ids)
                options = []
                applied = []
                for mitigation in rule["mitigations"]:
                    requirements = [{"control": r["control"], "target": binding[r["target"]]["id"],
                                     "present": (binding[r["target"]]["id"], r["control"]) in active}
                                    for r in mitigation["all"] if r["target"] in binding]
                    if len(requirements) != len(mitigation["all"]):
                        continue
                    option = {"requires_all": requirements, "effect": mitigation["effect"]}
                    options.append(option)
                    if all(r["present"] for r in requirements):
                        applied.append(option)
                blocked = any(m["effect"] == "block" for m in applied)
                reduced = bool(applied) and not blocked
                findings[key] = {
                    "id": hashlib.sha256(key.encode()).hexdigest()[:16],
                    "rule_id": rule["id"], "title": rule["title"],
                    "status": "mitigated" if blocked else "reduced" if reduced else "open",
                    "severity": "low" if blocked else "medium" if reduced else rule["severity"],
                    "baseline_severity": rule["severity"],
                    "path": {"nodes": node_ids, "edges": edge_ids},
                    "why": rule["description"], "limitations": rule["limitations"],
                    "mitigation_options": options,
                    "missing_controls": [o for o in options if not all(r["present"] for r in o["requires_all"])],
                    "applied_controls": applied,
                    "owasp": rule["owasp"], "sources": rule["sources"],
                    "review_status": rule["review_status"],
                }
    ordered = [findings[k] for k in sorted(findings)]
    return {"project_id": project.id, "schema_version": "1.0", "engine_version": "0.1.0",
            "summary": dict(sorted(Counter(f["status"] for f in ordered).items())),
            "active_severity": dict(sorted(Counter(f["severity"] for f in ordered
                                                   if f["status"] != "mitigated").items())),
            "findings": ordered}


def markdown(report):
    lines = [f"# Analiza: {report['project_id']}", "",
             "Model deklaratywny — wynik nie potwierdza egzekwowania zabezpieczeń.", "",
             f"Stany: {report['summary']}; aktywne poziomy: {report['active_severity']}", ""]
    for f in report["findings"]:
        label = "szkic - do weryfikacji" if f["review_status"] == "ai_draft" else "zweryfikowane"
        lines += [f"## {f['rule_id']}: {f['title']}", "",
                  f"**{f['severity']} / {f['status']}** — {label}", "", f["why"], "",
                  f"Węzły: {', '.join(f['path']['nodes'])}.",
                  f"Krawędzie: {', '.join(f['path']['edges']) or 'brak — warunek lokalny'}.", "",
                  "Opcje zabezpieczeń (alternatywy; wewnątrz opcji wymagane wszystkie):", ""]
        for option in f["mitigation_options"]:
            parts = [f"{r['control']} → {r['target']} ({'aktywna' if r['present'] else 'brak'})"
                     for r in option["requires_all"]]
            lines.append(f"- {' + '.join(parts)}; efekt: {option['effect']}")
        lines += ["", "Granice: " + f["limitations"], "",
                  "OWASP: " + ", ".join(f["owasp"]["agentic"] + f["owasp"]["llm"]), "",
                  "Źródła: " + ", ".join(f["sources"]), ""]
    return "\n".join(lines)
