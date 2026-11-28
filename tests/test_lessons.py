from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.lessons import evaluate, lessons
from adr.models import Project
from adr import storage


IDS = ("customer-service", "internal-code", "finance", "delegation", "memory")


def solution(lesson_id):
    data = deepcopy(lessons()[lesson_id]["project"])
    targets = {x["id"] for x in data["nodes"] + data["edges"]}
    plan = [("agent_identity", "agent"), ("agent_identity", "delegate"),
            ("supply_chain", "mcp"), ("sandbox", "host"),
            ("secret_broker", "payment-key"), ("delegation_scope", "delegate-work"),
            ("tool_policy", "call-refund"), ("tool_policy", "delegate-refund"),
            ("tool_policy", "call-send-report"), ("memory_provenance", "agent"),
            ("guardrails", "agent")]
    data["controls"] = [{"id": f"test-{i}", "control": control, "target": target, "enabled": True}
                        for i, (control, target) in enumerate(plan) if target in targets]
    return data


@pytest.mark.parametrize("lesson_id", IDS)
def test_each_lesson_starts_unsolved_and_has_a_valid_solution(lesson_id):
    baseline = evaluate(lesson_id, Project.model_validate(lessons()[lesson_id]["project"]))
    assert baseline["business_passed"] and baseline["high_risks"] > 0 and not baseline["passed"]
    final = evaluate(lesson_id, Project.model_validate(solution(lesson_id)))
    assert final["passed"] and final["high_risks"] == 0
    assert final["feedback"]["alternatives"] and final["feedback"]["sources"]


@pytest.mark.parametrize("lesson_id", IDS)
def test_empty_graph_is_not_a_solution_even_without_risks(lesson_id):
    data = solution(lesson_id)
    data.update(nodes=[], edges=[], controls=[])
    result = evaluate(lesson_id, Project.model_validate(data))
    assert result["high_risks"] == 0 and not result["passed"] and not result["business_passed"]


@pytest.mark.parametrize("mutation", ["approval", "trust", "sensitivity", "scope", "class", "autonomy", "edge"])
def test_finance_cannot_pass_by_disabling_or_reclassifying_work(mutation):
    data = solution("finance")
    nodes = {n["id"]: n for n in data["nodes"]}
    if mutation == "approval":
        data["controls"].append({"id": "human", "control": "human_approval", "target": "agent"})
    elif mutation == "trust":
        next(e for e in data["edges"] if e["id"] == "input")["trust"] = "trusted"
    elif mutation == "sensitivity":
        nodes["ledger"]["attributes"]["sensitivity"] = "public"
    elif mutation == "scope":
        nodes["refund"]["attributes"]["data_scope"] = []
    elif mutation == "class":
        nodes["refund"]["attributes"]["risk_class"] = "read"
    elif mutation == "autonomy":
        nodes["agent"]["attributes"]["autonomy"] = "approval"
    else:
        data["edges"] = [e for e in data["edges"] if e["id"] != "refund-data"]
    result = evaluate("finance", Project.model_validate(data))
    assert result["high_risks"] == 0 and not result["business_passed"] and not result["passed"]


def test_memory_and_delegation_must_remain_and_and_controls_are_required():
    data = solution("memory")
    next(n for n in data["nodes"] if n["id"] == "agent")["attributes"]["memory"] = "none"
    assert not evaluate("memory", Project.model_validate(data))["passed"]
    data = solution("delegation")
    data["edges"] = [e for e in data["edges"] if e["id"] != "delegate-work"]
    data["controls"] = [c for c in data["controls"] if c["target"] != "delegate-work"]
    assert not evaluate("delegation", Project.model_validate(data))["passed"]
    data = solution("delegation")
    next(c for c in data["controls"] if c["control"] == "agent_identity" and c["target"] == "delegate")["enabled"] = False
    result = evaluate("delegation", Project.model_validate(data))
    assert result["business_passed"] and result["high_risks"] > 0 and not result["passed"]


def test_alternative_identity_implementation_and_renamed_edges_are_accepted():
    data = deepcopy(lessons()["customer-service"]["project"])
    data["nodes"].append({"id": "idp", "type": "identity_provider", "label": "IdP",
                          "attributes": {"provider": "Demo", "identities": ["individual"]}})
    next(n for n in data["nodes"] if n["id"] == "agent")["attributes"]["identity"] = "individual"
    data["edges"].append({"id": "auth", "type": "authenticates_via", "source": "agent", "target": "idp"})
    for i, edge in enumerate(data["edges"]):
        edge["id"] = f"renamed-{i}"
    assert evaluate("customer-service", Project.model_validate(data))["passed"]


def test_api_progress_survives_reopen_and_failed_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_DB", str(tmp_path / "lessons.sqlite3"))
    with TestClient(app) as client:
        assert len(client.get("/lessons").json()) == 5
        assert client.get("/lessons/missing").status_code == 404
        baseline = client.get("/lessons/finance").json()["lesson"]["project"]
        assert client.post("/lessons/missing/evaluate", json=baseline).status_code == 404
        assert client.post("/lessons/finance/evaluate", json={}).status_code == 422
        assert storage.lesson_progress() == []
        first = client.post("/lessons/finance/evaluate", json=baseline).json()
        assert not first["passed"]
        assert client.post("/lessons/finance/evaluate", json=solution("finance")).json()["passed"]
    with TestClient(app) as reopened:
        progress = reopened.get("/lessons/finance").json()["progress"]
        assert progress["completed"] and progress["attempts"] == 2 and progress["completed_at"]
        assert Project.model_validate(progress["project"]) == Project.model_validate(solution("finance"))
        reopened.post("/lessons/finance/evaluate", json=baseline)
        last = reopened.get("/lessons/finance").json()["progress"]
        assert last["completed"] and not last["result"]["passed"] and last["attempts"] == 3
        assert last["completed_at"] == progress["completed_at"]
        assert reopened.get("/projects").json() == []
        assert reopened.post("/lessons/finance/evaluate", json=baseline,
                             headers={"origin": "https://example.invalid"}).status_code == 403
        assert reopened.get("/lessons/finance").json()["progress"]["attempts"] == 3


def test_new_lesson_version_does_not_inherit_completion(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_DB", str(tmp_path / "version.sqlite3"))
    project = Project.model_validate(solution("finance"))
    result = evaluate("finance", project)
    storage.save_attempt("finance", project, result)
    result.update(lesson_version=2, passed=False)
    storage.save_attempt("finance", project, result)
    progress = storage.lesson_progress("finance")[0]
    assert progress["version"] == 2 and progress["attempts"] == 1
    assert not progress["completed"] and progress["completed_at"] is None
