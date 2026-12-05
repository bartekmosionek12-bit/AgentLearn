import os
import socket
import subprocess
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT, catalog
from adr.checkov import CheckovReport, normalize, project_report
from adr.io import load
from adr.models import Project
from adr.packs import packs, evaluate
from adr.terraform import import_terraform

FIXTURE = ROOT / "tests/fixtures/terraform/TEST_gcp_plan.json"


def imported():
    return Project.model_validate(import_terraform(FIXTURE.read_bytes().decode("utf-8"))["project"])


def unsafe():
    from test_engine import extend
    p = load(ROOT / "templates/customer-service.yaml").model_dump(mode="json")
    extend(p, "R09")
    extend(p, "R08")
    extend(p, "R12")
    return Project.model_validate(p)


def safe():
    p = unsafe().model_dump(mode="json")
    provider = next(n for n in p["nodes"] if n["type"] == "identity_provider")
    for n in p["nodes"]:
        a = n["attributes"]
        if n["type"] == "agent":
            identity = "DEMO_" + n["id"]
            a.update(identity=identity, memory="none")
            provider["attributes"]["identities"].append(identity)
            p["edges"].append({"id": "auth-"+n["id"], "source": n["id"], "target": provider["id"], "type": "authenticates_via"})
        if n["type"] == "compute_unit":
            a["isolation"] = "vm"
        if n["type"] == "secret":
            a.update(storage="vault", lifetime="dynamic")
        if n["type"] == "identity":
            a["roles"] = []
        if n["type"] == "mcp_server":
            a.update(version="TEST_1", signed_manifest=True)
    # Keep calls and business nodes; trusted sources remove the untrusted-input patterns.
    p["edges"] = [e for e in p["edges"] if e["type"] not in {"delegates_to", "network_reachable"}]
    for e in p["edges"]:
        if e["type"] == "receives_input_from":
            e["trust"] = "trusted"
    p["controls"] += [{"id": "audit-"+n["id"], "control": "audit", "target": n["id"]} for n in p["nodes"] if n["type"] == "agent"]
    p["controls"] += [{"id": "broker-"+n["id"], "control": "secret_broker", "target": n["id"]} for n in p["nodes"] if n["type"] == "secret"]
    return Project.model_validate(p)


ROWS = [(p["id"], row["id"]) for p in packs().values() for row in p["controls"]]


@pytest.mark.parametrize("pack_id,control_id", ROWS)
def test_every_pack_control_before_after(pack_id, control_id):
    def row(project):
        return next(c for c in evaluate(project, [pack_id])["packs"][0]["controls"] if c["id"] == control_id)
    before, after = row(unsafe()), row(safe())
    if before["rules"]:
        assert before["status"] == "unsatisfied"
        assert before["nodes"] and before["residual"]
        assert after["status"] == "satisfied"
    else:
        assert before["status"] == after["status"] == "manual"


def test_reduced_risk_empty_graph_and_manual_reviews_are_not_green():
    p = unsafe()
    from adr.models import Attachment
    p.controls.append(Attachment(id="TEST_IAM", control="iam_least_privilege", target="iam"))
    row = evaluate(p, ["baseline"])["packs"][0]["controls"][0]
    assert row["status"] == "unsatisfied" and row["findings"][0]["status"] == "reduced"
    empty = evaluate(load(ROOT / "templates/blank.yaml"), ["baseline", "owasp-agentic-2026"])
    assert all(c["status"] == "manual" for p in empty["packs"] for c in p["controls"])
    for ident in ("nist-ai-rmf", "iso-42001", "eu-ai-act"):
        pack = packs()[ident]
        assert pack["status"] == "manual_review" and len(pack["controls"]) == 4
        assert all(r["required_evidence"] and r["id"].startswith("AL-") for r in pack["controls"])
        assert not evaluate(safe(), [ident])["packs"][0]["placeholder"]
        for p in (safe(), unsafe(), load(ROOT / "templates/blank.yaml")):
            assert all(r["status"] == "manual" for r in evaluate(p, [ident])["packs"][0]["controls"])


def test_multiple_packs_matrix_uses_registered_owasp_ids():
    report = evaluate(unsafe(), ["baseline", "owasp-agentic-2026"])
    assert len(report["packs"]) == 2 and len(report["matrix"]) == 10
    assert {r["id"] for r in report["matrix"]} == set(catalog()["frameworks"]["agentic"]["ids"])
    assert all(len(row["packs"]) == 2 for row in report["matrix"])
    with pytest.raises(ValueError):
        evaluate(unsafe(), ["not-a-pack"])


def report_fixture():
    return CheckovReport.model_validate_json((ROOT / "reports/stage-8-checkov.json").read_text())


def test_checkov_maps_nodes_iam_edges_and_rejects_other_plan():
    p = imported()
    mapped = project_report(report_fixture(), p)
    assert mapped["status"] == "complete" and mapped["summary"]["failed"] > 0
    assert any(row["nodes"] for row in mapped["checks"] if "google_storage_bucket.am_data" == row["tf_address"])
    assert any(row["nodes"] and row["edges"] for row in mapped["checks"] if "_iam_" in row["tf_address"])
    p.import_metadata.sha256 = "a" * 64
    assert project_report(report_fixture(), p)["status"] == "mismatch"


def test_checkov_unknown_resources_and_incomplete_scan():
    r = report_fixture()
    r.checks[0].tf_address = "google_unknown_resource.TEST_unmapped"
    assert project_report(r, imported())["unmapped"] >= 1
    for status in ("error", "empty"):
        r.scan_status = status
        assert project_report(r, imported())["status"] == status


def test_checkov_parser_drops_raw_values_and_rejects_invalid_output():
    raw = {"check_type": "terraform_plan", "summary": {"passed": 0, "failed": 1, "skipped": 0, "parsing_errors": 0, "checkov_version": "TEST"},
           "results": {"passed_checks": [], "skipped_checks": [], "failed_checks": [{"check_id": "CKV_GCP_1", "resource": "google_storage_bucket.TEST_data", "code_block": "DEMO_SECRET_NEVER_COPY", "check_name": "DEMO_SECRET_NEVER_COPY"}]}}
    report = normalize(raw, 1, "a"*64, report_fixture().image)
    assert "DEMO_SECRET_NEVER_COPY" not in report.model_dump_json()
    for change in ({"check_type": "terraform"}, {"summary": {**raw["summary"], "parsing_errors": 1}}):
        with pytest.raises(ValueError):
            normalize({**raw, **change}, 1, "a"*64, report_fixture().image)


def test_packs_and_report_import_never_execute_or_connect(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline evaluation must not run processes or network")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert evaluate(imported(), ["baseline"], report_fixture())["checkov"]["status"] == "complete"


def test_api_limits_untrusted_input_and_no_mutation():
    client = TestClient(app)
    body = {"project": imported().model_dump(mode="json"), "packs": ["baseline"], "checkov": report_fixture().model_dump()}
    original = deepcopy(body)
    assert client.get('/packs').status_code == 200
    assert client.post('/packs/evaluate', json=body).status_code == 200 and body == original
    assert client.post('/packs/evaluate', json=body, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert client.post('/packs/evaluate', content=b'x'*(1024*1024+1)).status_code == 413
    assert client.post('/packs/evaluate', json={"DEMO_SECRET": True}).status_code == 422
    body["checkov"]["code_block"] = "DEMO_SECRET_NEVER_COPY"
    r = client.post('/packs/evaluate', json=body)
    assert r.status_code == 422 and "DEMO_SECRET_NEVER_COPY" not in r.text


@pytest.mark.skipif(os.environ.get("ADR_CHECKOV_TEST") != "1", reason="Pinned offline Checkov Docker scan is opt-in")
def test_real_checkov_on_same_fixture():
    from scripts.checkov_scan import scan
    report = scan(FIXTURE)
    assert report.scan_status == "complete" and len(report.checks) == 20
    assert any(c.status == "failed" for c in report.checks)
    assert project_report(report, imported())["status"] == "complete"


def test_manual_pack_evidence_never_becomes_owasp_coverage():
    p = unsafe()
    original = p.model_dump_json()
    report = evaluate(p, ['nist-ai-rmf', 'iso-42001', 'eu-ai-act'])
    assert p.model_dump_json() == original
    assert any(row['findings'] for pack in report['packs'] for row in pack['controls'])
    assert all(row['status'] == 'manual' for pack in report['packs'] for row in pack['controls'])
    assert all(cell['status'] == 'manual' for matrix in report['matrices'].values() for row in matrix for cell in row['packs'])
    assert all(pack['note'] and pack['verified_on'] == '2026-12-05' for pack in report['packs'])
