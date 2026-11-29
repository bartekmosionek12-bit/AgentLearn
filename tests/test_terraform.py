import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.engine import analyze
from adr.models import Project
from adr.terraform import import_terraform, parse, uid

FIXTURES = Path(__file__).parent / "fixtures/terraform"


def fixture(kind="plan"):
    return json.loads((FIXTURES / f"TEST_gcp_{kind}.json").read_text(encoding="utf-8"))


def run(data=None, annotations=""):
    return import_terraform(json.dumps(data or fixture()), annotations)


def resource(data, type_, name=None):
    return next(r for r in data["planned_values"]["root_module"]["resources"]
                if r["type"] == type_ and (name is None or r["name"] == name))


@pytest.mark.parametrize("kind", ["plan", "state"])
def test_plan_state_and_every_supported_resource(kind):
    result = run(fixture(kind))
    project = Project.model_validate(result["project"])
    assert result["report"]["kind"] == kind
    mapped = result["report"]["mapped"]
    for type_ in ("google_service_account", "google_cloud_run_v2_service", "google_storage_bucket",
                  "google_firestore_database", "google_secret_manager_secret", "google_compute_network",
                  "google_compute_subnetwork", "google_vpc_access_connector", "google_compute_firewall",
                  "google_project_iam_member", "google_storage_bucket_iam_binding",
                  "google_cloud_run_v2_service_iam_member", "google_secret_manager_secret_iam_member"):
        assert any(type_ + "." in address for address in mapped), type_
    assert {n.type for n in project.nodes} >= {"compute_unit", "identity", "agent", "mcp_server",
                                              "tool", "data_store", "secret", "network_zone"}
    assert any(e.type == "authenticates_via" and e.source == uid("google_cloud_run_v2_service.am_agent:compute") for e in project.edges)
    assert not any(e.type == "runs_on" and e.target == uid("google_service_account.am_agent:identity") for e in project.edges)
    assert any(e.iam_roles == ["roles/editor", "roles/storage.objectViewer"] for e in project.edges)


def test_values_secrets_outputs_unknown_resources_are_not_retained():
    result = run()
    dumped = json.dumps(result)
    for marker in ("DEMO_MUST_NOT_APPEAR", "DEMO_SECRET_PAYLOAD_NEVER_COPY", "DEMO_UNKNOWN_NEVER_COPY", "DEMO_OUTPUT_NEVER_COPY"):
        assert marker not in dumped
    assert set(result["report"]["unmapped"]) == {"google_unknown_resource.am_future", "google_secret_manager_secret_version.am_payload"}
    assert all(n["attributes"]["demo_value"] == "DEMO_NOT_IMPORTED" for n in result["project"]["nodes"] if n["type"] == "secret")


def test_imported_graph_runs_trifecta_iam_public_ingress_and_secret_egress_rules():
    project = Project.model_validate(run()["project"])
    found = {f["rule_id"] for f in analyze(project)["findings"]}
    assert {"R01", "R03", "R11", "R12", "R13", "R14"} <= found


def test_annotations_tools_links_controls_and_override():
    annotations = (FIXTURES / "TEST_annotations.yaml").read_text()
    result = run(annotations=annotations)
    assert result["project"]["controls"][0]["control"] == "audit"
    assert any(e["type"] == "reads" and e["source"] == uid("google_cloud_run_v2_service.am_tools:tool") for e in result["project"]["edges"])
    assert any("deklaracją operatora" in w for w in result["report"]["warnings"])
    with pytest.raises(ValueError):
        run(annotations='version: "1"\nresources:\n  missing: {agent_role: test}')


def test_unknown_plan_values_do_not_create_safe_or_public_assumptions():
    data = fixture()
    service = resource(data, "google_cloud_run_v2_service", "am_agent")
    data["resource_changes"] = [{"address": service["address"], "change": {"actions": ["update"], "after_unknown": {"ingress": True, "template": True}}}]
    result = run(data)
    host = uid(service["address"] + ":compute")
    assert not any(e["type"] == "network_reachable" and host in (e["source"], e["target"]) for e in result["project"]["edges"])
    assert result["report"]["warnings"]


def test_sensitive_metadata_is_redacted_and_conditional_iam_not_unconditional():
    data = fixture()
    bucket = resource(data, "google_storage_bucket")
    bucket["values"]["name"] = "DEMO_SENSITIVE_BUCKET_NAME"
    bucket["sensitive_values"] = {"name": True}
    iam = resource(data, "google_project_iam_member")
    iam["values"]["condition"] = [{"expression": "DEMO_CONDITION_NEVER_COPY"}]
    iam["sensitive_values"] = {"condition": True}
    result = run(data)
    assert "DEMO_SENSITIVE_BUCKET_NAME" not in json.dumps(result)
    assert "DEMO_CONDITION_NEVER_COPY" not in json.dumps(result)
    assert iam["address"] in result["report"]["unmapped"]
    assert not any("roles/editor" in n["attributes"].get("roles", []) for n in result["project"]["nodes"])


def test_storage_role_does_not_grant_firestore_or_cross_project_access():
    data = fixture()
    iam = resource(data, "google_project_iam_member")
    iam["values"]["role"] = "roles/storage.objectViewer"
    result = run(data)
    db = uid("module.am_database.google_firestore_database.am_db:data")
    assert not any(e["target"] == db for e in result["project"]["edges"])
    iam["values"]["project"] = "am-other-project"
    assert iam["address"] in run(data)["report"]["unmapped"]


def test_complex_firewall_and_custom_role_are_unmapped():
    data = fixture()
    fw = resource(data, "google_compute_firewall")
    fw["values"]["target_tags"] = ["am-private"]
    iam = resource(data, "google_project_iam_member")
    iam["values"]["role"] = "projects/am-training-demo/roles/TEST_custom"
    result = run(data)
    assert {fw["address"], iam["address"]} <= set(result["report"]["unmapped"])


def test_deleted_and_data_resources_do_not_become_nodes():
    data = fixture()
    bucket = resource(data, "google_storage_bucket")
    data["resource_changes"] = [{"address": bucket["address"], "change": {"actions": ["delete"]}}]
    resource(data, "google_compute_subnetwork")["mode"] = "data"
    result = run(data)
    assert not any(n["id"] == uid(bucket["address"] + ":data") for n in result["project"]["nodes"])


@pytest.mark.parametrize("text", ['resource "x" "y" {}', '{"a":1,"a":2}', '{"x":NaN}', '[1]', '{'])
def test_json_only_and_ambiguity_rejected(text):
    with pytest.raises(ValueError):
        parse(text)


def test_duplicate_resources_and_graph_limits():
    data = fixture()
    root = data["planned_values"]["root_module"]
    root["resources"].append(deepcopy(root["resources"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        run(data)
    with pytest.raises(ValueError):
        parse(" " * (4 * 1024 * 1024 + 1))
    with pytest.raises(ValueError):
        run(annotations="version: '1'\nresources: &x {}\nlinks: *x")


def test_a2a_annotations_and_role_edit_change_analysis():
    data = fixture()
    resource(data, "google_cloud_run_v2_service", "am_tools")["values"]["labels"]["agent_role"] = "reviewer"
    annotation = '''version: "1"
links:
  - source: google_cloud_run_v2_service.am_agent#agent
    target: google_cloud_run_v2_service.am_tools#agent
    relation: delegates_to
'''
    result = run(data, annotation)
    assert any(e["type"] == "delegates_to" for e in result["project"]["edges"])
    project = Project.model_validate(result["project"])
    assert any(f["rule_id"] == "R12" for f in analyze(project)["findings"])
    next(n for n in project.nodes if n.type == "identity").attributes.roles = ["roles/storage.objectViewer"]
    assert not any(f["rule_id"] == "R12" for f in analyze(project)["findings"])


def test_import_has_no_network_or_subprocess_side_effects(monkeypatch):
    import socket
    import subprocess
    def forbidden(*args, **kwargs):
        raise AssertionError("Import must remain offline")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert run()["report"]["kind"] == "plan"


def test_resource_and_result_size_limits_are_not_silent_truncation():
    data = fixture()
    data["planned_values"]["root_module"] = {"resources": [
        {"address": f"google_unknown_resource.am_{i}", "type": "google_unknown_resource", "values": {}}
        for i in range(201)]}
    with pytest.raises(ValueError, match="at most 200"):
        run(data)
    data["planned_values"]["root_module"] = {"resources": [
        {"address": f"google_storage_bucket.am_{i}", "type": "google_storage_bucket", "values": {"name": f"am-{i}"}}
        for i in range(101)]}
    with pytest.raises(ValueError):
        run(data)


def test_api_preview_save_reload_and_redacted_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_DB", str(tmp_path / "test.sqlite3"))
    client = TestClient(app)
    response = client.post("/terraform/import", json={"terraform": json.dumps(fixture())})
    assert response.status_code == 200
    project = response.json()["project"]
    assert client.put("/projects/" + project["id"], json=project).status_code == 200
    assert client.get("/projects/" + project["id"]).json()["import_metadata"]["kind"] == "plan"
    assert client.post("/analyze", json=project).status_code == 200
    for value in ({"format_version": "2.0"}, {"format_version": "1.2", "planned_values": {"root_module": {"resources": ["DEMO_PRIVATE"]}}}):
        error = client.post("/terraform/import", json={"terraform": json.dumps(value)})
        assert error.status_code == 422
        assert "DEMO_PRIVATE" not in error.text
    assert client.post("/terraform/import", content=b"x" * (9 * 1024 * 1024 + 1)).status_code == 413
