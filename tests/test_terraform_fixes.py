import json
import os
import re
import subprocess
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT, catalog
from adr.io import load
from adr.models import Project
from adr.terraform import import_terraform
from adr.terraform_fixes import compare, generate, reference

FIXTURES = ROOT / "tests/fixtures/terraform"


def imported(name="TEST_gcp_plan.json"):
    return Project.model_validate(import_terraform((FIXTURES / name).read_text())['project'])


def test_migration_10_to_11_preserves_content_and_runtime_fingerprint():
    from adr.live import plan
    raw = json.loads(load(ROOT / "templates/live-demo.yaml").model_dump_json())
    raw["schema_version"] = "1.0"
    for x in raw["nodes"] + raw["edges"]:
        for key in ("provenance", "tf_address", "tf_addresses", "observed"):
            x.pop(key, None)
    original = deepcopy(raw)
    p = Project.model_validate(raw)
    assert raw == original and p.schema_version == "1.1"
    assert all(n.provenance == "manual" and n.tf_address is None for n in p.nodes)
    assert all(e.observed is None for e in p.edges)
    assert plan(p)["project_hash"] == "bee3f92a6aa68f54587ac5002c3a829ae753c1b068a660caf8ebd735bb7d440d"


def test_provenance_preserves_merged_iam_sources():
    p = imported()
    assert all(n.provenance == "tf_plan" for n in p.nodes)
    iam = [e for e in p.edges if e.iam_roles]
    assert all(e.tf_address and "_iam_" in e.tf_address for e in iam)
    assert any(len(e.tf_addresses) > 1 for e in iam)
    assert all(e.provenance == "tf_plan" for e in p.edges)
    assert all(n.provenance == "tf_state" for n in imported("TEST_gcp_state.json").nodes)


@pytest.mark.parametrize("observed", [
    {"count": 0, "first_seen": "2026-11-30T01:00:00Z", "last_seen": "2026-11-30T02:00:00Z"},
    {"count": 1, "first_seen": "2026-11-30T03:00:00Z", "last_seen": "2026-11-30T02:00:00Z"},
    {"count": 1, "first_seen": "2026-11-30T01:00:00", "last_seen": "2026-11-30T02:00:00"}])
def test_observed_validation(observed):
    raw = imported().model_dump(mode="json")
    raw["edges"][0]["observed"] = observed
    with pytest.raises(ValueError):
        Project.model_validate(raw)


def test_new_fields_round_trip_and_catalog_levels():
    raw = imported().model_dump(mode="json")
    raw["edges"][0]["observed"] = {"count": 3, "first_seen": "2026-11-30T01:00:00Z", "last_seen": "2026-11-30T02:00:00Z"}
    raw["edges"][0]["provenance"] = "otel"
    raw["import_metadata"]["source"] = "otel"
    project = Project.model_validate(raw)
    assert Project.model_validate_json(project.model_dump_json()) == project
    assert len(catalog()["controls"]) == 14
    assert all(c["enforcement_level"] in {"infrastructure", "application", "organizational"} for c in catalog()["controls"].values())
    raw["nodes"][0]["tf_address"] = "x" * 301
    with pytest.raises(ValueError):
        Project.model_validate(raw)


def test_snapshot_additive_only_manual_removal_and_before_after():
    before, after = imported(), imported("TEST_gcp_plan_after.json")
    r = generate(before)
    assert r["code"] == (FIXTURES / "TEST_security_fixes.tf").read_text()
    types = re.findall(r'resource "([^"]+)"', r["code"])
    assert types and all(t.endswith("_iam_member") for t in types)
    assert "_iam_policy" not in r["code"] and "_iam_binding" not in r["code"]
    assert "google_service_account.am_agent.email" in r["code"]
    manual = next(m for m in r["manual_changes"] if "roles/editor" in m["instruction"])
    assert any("google_project_iam_member" in a for a in manual["tf_addresses"])
    assert any(c["enforcement_level"] == "application" for c in r["other_controls"])
    comparison = compare(before, after)
    assert any(f["rule_id"] == "R12" for f in comparison["resolved"])
    assert not any(f["after"]["rule_id"] == "R12" for f in comparison["remaining"])
    assert any(f["rule_id"] == "R12" for f in compare(after, before)["added"])
    assert not compare(before, before)["resolved"]


@pytest.mark.parametrize("address", ['google_service_account.x.email', 'google_service_account.x\nresource "evil"',
                                     'module.demo.google_service_account.x', 'google_service_account.x[foo()]',
                                     '${file("secret")}', 'google_storage_bucket.x'])
def test_untrusted_tf_addresses_never_become_hcl(address):
    with pytest.raises(ValueError):
        reference(address, "google_service_account")


def test_foreach_address_escapes_hcl_template_interpolation():
    assert reference('google_service_account.am["${bad}"]', "google_service_account") == 'google_service_account.am["$${bad}"]'
    assert reference('google_service_account.am[0]', "google_service_account") == 'google_service_account.am[0]'


def manual_project():
    p = imported()
    source = next(n for n in p.nodes if n.type == "identity")
    target = next(n for n in p.nodes if n.type == "data_store" and n.attributes.kind == "files")
    for node in (source, target):
        node.provenance, node.tf_address = "manual", None
    # Only a new account and bucket with an explicit read relation are needed.
    return Project.model_validate({"id": "TEST_manual", "name": "TEST_manual", "education": p.education,
                                  "nodes": [source, target], "edges": [{"id": "TEST_read", "type": "reads", "source": source.id, "target": target.id}]})


def test_manual_elements_create_new_named_resources():
    code = generate(manual_project())["code"]
    assert 'resource "google_service_account" "am_' in code
    assert 'resource "google_storage_bucket" "am_' in code
    assert 'variable "am_project_id"' in code
    assert "Nowy zasob" in code


def test_export_and_compare_offline(monkeypatch):
    import socket
    def forbidden(*args, **kwargs):
        raise AssertionError("Importer/exporter must remain offline")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert generate(imported())["code"]
    assert compare(imported(), imported("TEST_gcp_plan_after.json"))["resolved"]


def test_cli_never_overwrites_existing_tf(tmp_path, monkeypatch):
    from adr.cli import main
    source = tmp_path / "TEST_project.json"
    source.write_text(imported().model_dump_json(), encoding="utf-8")
    output = tmp_path / "security_fixes.tf"
    output.write_text("# TEST_existing_user_file", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["adr", "terraform-fixes", str(source), "--output", str(output)])
    assert main() == 2
    assert output.read_text() == "# TEST_existing_user_file"


def test_new_api_boundaries():
    client = TestClient(app)
    body = imported().model_dump(mode="json")
    assert client.post('/terraform/fixes', json=body).status_code == 200
    for url, value in (("/terraform/fixes", body), ("/terraform/compare", {"before": body, "after": body})):
        assert client.post(url, json=value, headers={"Origin": "https://example.invalid"}).status_code == 403
        assert client.post(url, content=b'x' * (1024 * 1024 + 1)).status_code == 413
        assert client.post(url, json={"DEMO_PRIVATE": True}).status_code == 422
    r = client.post('/terraform/compare', json={"before": body, "after": imported("TEST_gcp_plan_after.json").model_dump(mode="json")})
    assert r.status_code == 200 and any(f["rule_id"] == 'R12' for f in r.json()["resolved"])


@pytest.mark.skipif(os.environ.get("ADR_TF_VALIDATE") != "1", reason="Offline Terraform validator image is opt-in")
@pytest.mark.parametrize("manual", [False, True, "secret"])
def test_generated_hcl_fmt_and_validate_offline(tmp_path, manual):
    project = manual_project() if manual else imported()
    if manual == "secret":
        raw = project.model_dump(mode="json")
        node = next(n for n in raw["nodes"] if n["type"] == "data_store")
        node.update(type="secret", attributes={"storage": "vault", "lifetime": "static", "demo_value": "DEMO_NOT_IMPORTED"})
        project = Project.model_validate(raw)
    code = generate(project)["code"]
    (tmp_path / "security_fixes.tf").write_text(code, encoding="utf-8")
    (tmp_path / "base.tf").write_text((FIXTURES / "validation_base.tf").read_text(), encoding="utf-8")
    image = subprocess.check_output(['docker', 'image', 'inspect', 'adr-terraform-validator:1.14.0-google7.12.0', '--format', '{{.Id}}'], text=True).strip()
    result = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--cap-drop', 'ALL',
                             '--security-opt', 'no-new-privileges', '--memory', '512m', '--tmpfs', '/tmp:size=256m',
                             '--mount', f'type=bind,source={tmp_path},target=/input,readonly', image],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '"valid": true' in result.stdout
