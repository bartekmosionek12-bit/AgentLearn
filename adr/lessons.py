"""Deterministic lessons: server-owned tasks, business invariants and risk grading."""
from copy import deepcopy
from functools import lru_cache

import yaml

from adr.catalog import ROOT
from adr.engine import analyze
from adr.models import Project

# Fields describe the workload, not a proposed security implementation.
BUSINESS_FIELDS = {
    "agent": ("autonomy", "memory"),
    "tool": ("risk_class", "data_scope", "server"),
    "data_store": ("sensitivity", "kind"),
    "network_zone": ("classification",),
    "compute_unit": ("zone",),
}


@lru_cache
def lessons():
    result = {}
    for path in sorted((ROOT / "content" / "lessons").glob("*.yaml")):
        item = yaml.safe_load(path.read_text(encoding="utf-8"))
        Project.model_validate(item["project"])
        if item["id"] in result or item["review_status"] not in {"ai_draft", "reviewed"}:
            raise ValueError("Invalid lesson catalog")
        if not item["sources"] or not item["requirements"]:
            raise ValueError("Lesson needs sources and business requirements")
        result[item["id"]] = item
    return result


def evaluate(lesson_id, project):
    lesson = lessons()[lesson_id]
    baseline = Project.model_validate(lesson["project"]).model_dump(mode="json")
    actual = project.model_dump(mode="json")
    nodes = {n["id"]: n for n in actual["nodes"]}
    checks = []

    def check(key, description, passed):
        checks.append({"id": key, "description": description, "passed": bool(passed)})

    for n in baseline["nodes"]:
        candidate = nodes.get(n["id"])
        check("node-" + n["id"], f"Zachowaj element: {n['label']} ({n['type']})",
              candidate and candidate["type"] == n["type"])
        for field in BUSINESS_FIELDS.get(n["type"], ()):
            expected = n["attributes"][field]
            value = candidate["attributes"].get(field) if candidate else None
            # Required permissions must remain; additional permissions are analyzed normally.
            matches = (isinstance(value, list) and set(expected) <= set(value)) if field == "data_scope" else value == expected
            check(f"field-{n['id']}-{field}",
                  f"{n['label']}: zachowaj {field} = {expected}", matches)
    for edge in baseline["edges"]:
        keys = ("source", "target", "type", "trust", "input_kind")
        check("edge-" + edge["id"],
              f"Zachowaj relację {edge['source']} → {edge['target']} ({edge['type']}) i zaufanie wejścia",
              any(all(e.get(k) == edge.get(k) for k in keys) for e in actual["edges"]))
    if lesson["autonomous_workflow"]:
        check("no-human-gate", "Przepływ pozostaje automatyczny: bez aktywnej bramki zgody człowieka",
              not any(c.enabled and c.control == "human_approval" for c in project.controls))
    report = analyze(project)
    high = report["active_severity"].get("high", 0)
    business_passed = all(c["passed"] for c in checks)
    passed = business_passed and high == 0
    return {"lesson_id": lesson_id, "lesson_version": lesson["version"], "passed": passed,
            "business_passed": business_passed, "checks": checks, "high_risks": high,
            "analysis": report, "feedback": {
                "summary": "Zaliczone: zachowano funkcje i usunięto wysokie ryzyka w modelu." if passed
                else "Popraw niespełnione wymagania i wysokie ryzyka, a następnie oceń ponownie.",
                "explanation": lesson["debrief"] if passed else lesson["hint"],
                "alternatives": lesson["alternatives"] if passed else [],
                "residual": "Ryzyka średnie i niskie mogą pozostać. Zaliczenie dotyczy modelu i nie dowodzi egzekwowania zabezpieczeń.",
                "review_status": lesson["review_status"], "sources": deepcopy(lesson["sources"]),
            }}
