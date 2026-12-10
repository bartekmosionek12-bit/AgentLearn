"""Declarative technical packs reuse the existing bounded graph matcher."""
from collections import Counter
from functools import lru_cache

import yaml

from adr.catalog import ROOT, catalog
from adr.engine import analyze
from adr.checkov import project_report

NOTICE = "Wynik pokazuje pokrycie kontrolek technicznych; to nie jest certyfikacja ani ocena zgodności prawnej."


@lru_cache
def packs():
    result, cat = {}, catalog()
    for path in sorted((ROOT / "content/packs").glob("*.yaml")):
        pack = yaml.safe_load(path.read_text(encoding="utf-8"))
        if pack["id"] in result or not pack.get("sources") or pack["review_status"] not in {"ai_draft", "reviewed"}:
            raise ValueError("Invalid pack metadata")
        ids = set()
        for row in pack["controls"]:
            if row["id"] in ids or not row["sources"] or row["review_status"] not in {"ai_draft", "reviewed"}:
                raise ValueError("Invalid pack control")
            ids.add(row["id"])
            if pack.get("status") == "manual_review" and (
                row["rules"] or not row["id"].startswith("AL-") or not row.get("required_evidence")
                or not row.get("framework_reference") or not pack.get("verified_on") or not pack.get("note")
            ):
                raise ValueError("Manual review requires evidence, internal identifiers and no automatic verdict")
            if pack["framework"] in {"agentic", "llm"} and (row["id"] not in cat["frameworks"][pack["framework"]]["ids"] or pack["version"] != cat["frameworks"][pack["framework"]]["edition"]):
                raise ValueError("Framework identifier is not in the verified catalog")
            if not set(row.get("related_rules", [])) <= cat["risks"].keys() or not set(row["rules"]) <= cat["risks"].keys() or not set(row["controls"]) <= cat["controls"].keys():
                raise ValueError("Unknown rule/control in pack")
            if row["enforcement_level"] not in {"infrastructure", "application", "organizational"}:
                raise ValueError("Invalid enforcement level")
        result[pack["id"]] = pack
    return result


def evaluate(project, selected, checkov=None):
    available = packs()
    if not selected or len(selected) > 8 or len(set(selected)) != len(selected) or not set(selected) <= available.keys():
        raise ValueError("Select 1–8 distinct known packs")
    analysis, results = analyze(project), []
    for pack_id in selected:
        pack = available[pack_id]
        rows = []
        for row in pack["controls"]:
            findings = [f for f in analysis["findings"] if f["rule_id"] in row["rules"] + row.get("related_rules", [])]
            applicable = any(n.type in row["applies_to"] for n in project.nodes)
            status = "manual" if not row["rules"] or not applicable else "unsatisfied" if any(
                f["status"] != "mitigated" for f in findings) else "satisfied"
            targets = {n for f in findings for n in f["path"]["nodes"]}
            rows.append({**row, "status": status, "findings": findings,
                         "residual": sum(f["status"] != "mitigated" for f in findings),
                         "nodes": sorted(targets), "edges": sorted({e for f in findings for e in f["path"]["edges"]}),
                         "reason": "Brak automatycznej reguły lub zasobów w zakresie — przegląd ręczny." if status == "manual" else
                         "Brak aktywnego dopasowania w ograniczonym zakresie modelu; nie jest to dowód egzekwowania." if status == "satisfied" else
                         "Istnieją aktywne ryzyka; obniżenie nie oznacza ich neutralizacji.",
                         "fixes": [{"control": c, "enforcement_level": catalog()["controls"][c]["enforcement_level"],
                                    "instruction": catalog()["controls"][c]["description"]} for c in row["controls"]]})
        results.append({"id": pack_id, "name": pack["name"], "version": pack["version"], "controls": rows, "note": pack.get("note", ""),
                        "verified_on": pack.get("verified_on"), "status": pack.get("status", "technical"),
                        "summary": dict(Counter(r["status"] for r in rows)), "placeholder": pack.get("status") == "placeholder"})
    matrices = {}
    for framework in ("agentic", "llm"):
        matrix = []
        edition = catalog()["frameworks"][framework]["edition"]
        for ident in catalog()["frameworks"][framework]["ids"]:
            cells = []
            for pack in results:
                rows = [row for row in pack["controls"] if row["id"] == ident or any(
                    ident + ":" + edition in catalog()["risks"][r]["owasp"][framework] for r in row["rules"])]
                status = "manual" if not rows or any(r["status"] == "manual" for r in rows) else "unsatisfied" if any(r["status"] == "unsatisfied" for r in rows) else "satisfied"
                cells.append({"pack": pack["id"], "status": status})
            matrix.append({"id": ident, "packs": cells})
        matrices[framework] = matrix
    return {"packs": results, "matrix": matrices["agentic"], "matrices": matrices, "notice": NOTICE, "review_status": "ai_draft",
            "checkov": project_report(checkov, project) if checkov else {"status": "missing", "checks": [], "message": "Brak raportu Checkov dla tego planu."}}
