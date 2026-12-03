import json
import socket
import subprocess
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.cai import import_cai, compare, TYPES
from adr.catalog import ROOT
from adr.io import load
from adr.models import Project

FIX = ROOT / "tests/fixtures/cai"


def text(name):
    return (FIX / name).read_text(encoding="utf-8")


def project():
    return load(FIX / "TEST_project.json")


def bindings():
    return json.loads(text("TEST_bindings.json"))


def test_three_layers_detect_all_requested_differences():
    p = project()
    before = p.model_dump_json()
    result = compare(p, text("TEST_assets.json"), bindings(), text("TEST_trace.json"))
    assert {"state_only", "code_only", "configuration_changed", "behavior_outside_model"} <= {
        f["kind"] for f in result["findings"]
    }
    assert any(n["provenance"] == "otel" and n["layers"] == ["behavior"] for n in result["nodes"])
    assert any(set(n["layers"]) >= {"code", "state"} for n in result["nodes"])
    assert any(n["layers"] == ["state"] for n in result["nodes"])
    assert len({n["id"] for n in result["nodes"]}) == len(result["nodes"])
    assert "TEST_SECRET_CAI_NEVER_PERSIST" not in json.dumps(result)
    assert p.model_dump_json() == before
    state = Project.model_validate(result["state"]["project"])
    assert state.import_metadata.source == "cai"
    assert all(n.provenance == "cai" for n in state.nodes)
    assert all(e.provenance == "cai" for e in state.edges)


@pytest.mark.parametrize("kind", list(TYPES))
def test_supported_type_projection(kind):
    data = {"name": "TEST_resource", "email": "am-agent@am-training-demo.iam.gserviceaccount.com"}
    if kind == "run.googleapis.com/Service":
        data.update(
            ingress="INGRESS_TRAFFIC_INTERNAL_ONLY", template={"serviceAccount": data["email"]}
        )
    asset = {
        "name": "//" + kind.split("/")[0] + "/projects/am-training-demo/TEST_resource",
        "assetType": kind,
        "resource": {"version": "v2" if kind.startswith("run.") else "v1", "data": data},
    }
    result = import_cai(json.dumps([asset]))
    if kind == "compute.googleapis.com/Firewall":
        assert result["report"]["unmapped"]  # no resolvable network; no invented reachability
    else:
        assert result["project"]["nodes"] and result["report"]["mapped"]


def test_jsonl_iam_and_conditional_policy_not_inferred():
    rows = json.loads(text("TEST_assets.json"))["assets"]
    rows[1]["iamPolicy"] = {
        "bindings": [
            {
                "role": "roles/storage.objectViewer",
                "members": ["serviceAccount:am-agent@am-training-demo.iam.gserviceaccount.com"],
            }
        ]
    }
    result = import_cai("\n".join(json.dumps(a) for a in rows), project(), bindings())
    assert any("roles/storage.objectViewer" in e["iam_roles"] for e in result["project"]["edges"])
    rows[1]["iamPolicy"]["bindings"][0]["condition"] = {"expression": "TEST_condition"}
    result = import_cai(json.dumps(rows), project(), bindings())
    assert not any(e["iam_roles"] for e in result["project"]["edges"])
    assert any("warunkowy" in w for w in result["report"]["warnings"])


def test_unmapped_search_metadata_unknown_type_and_no_name_guess():
    a = {"name": "//storage.googleapis.com/TEST_data", "assetType": "storage.googleapis.com/Bucket"}
    result = import_cai(json.dumps({"results": [a]}))
    assert result["report"]["unmapped"] == [a["name"]]
    a["assetType"] = "TEST.googleapis.com/Unknown"
    assert import_cai(json.dumps([a]))["report"]["unmapped"]
    result = compare(project(), text("TEST_assets.json"))
    data_nodes = [n for n in result["nodes"] if n["label"] == "TEST_data"]
    assert len(data_nodes) == 2 and not any(
        set(n["layers"]) >= {"state", "code"} for n in data_nodes
    )


def test_binding_validation_duplicates_and_limits():
    rows = json.loads(text("TEST_assets.json"))["assets"]
    with pytest.raises(ValueError):
        import_cai(
            text("TEST_assets.json"),
            project(),
            {rows[0]["name"]: "google_storage_bucket.TEST_data"},
        )
    with pytest.raises(ValueError):
        import_cai(
            text("TEST_assets.json"),
            project(),
            {"//missing/TEST": "google_storage_bucket.TEST_data"},
        )
    bad = deepcopy(rows[0])
    bad["resource"]["data"]["email"] = "TEST_other"
    with pytest.raises(ValueError):
        import_cai(json.dumps([rows[0], bad]))
    with pytest.raises(ValueError):
        import_cai(json.dumps({"assets": rows, "nextPageToken": "TEST_next"}))
    with pytest.raises(ValueError):
        import_cai("x" * (1024 * 1024 + 1))
    with pytest.raises(ValueError):
        import_cai(json.dumps(rows * 51))


def test_offline_and_api_no_reflection(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No network or processes during import")

    with monkeypatch.context() as scoped:
        scoped.setattr(socket.socket, "connect", forbidden)
        scoped.setattr(subprocess, "run", forbidden)
        assert compare(project(), text("TEST_assets.json"), bindings(), text("TEST_trace.json"))[
            "nodes"
        ]
    client = TestClient(app)
    body = {
        "project": project().model_dump(mode="json"),
        "cai": text("TEST_assets.json"),
        "bindings": bindings(),
    }
    assert client.post("/cai/compare", json=body).status_code == 200
    assert (
        client.post(
            "/cai/compare", json=body, headers={"Origin": "https://example.invalid"}
        ).status_code
        == 403
    )
    assert client.post("/cai/compare", content=b"x" * (1024 * 1024 + 1)).status_code == 413
    response = client.post("/cai/compare", json={**body, "cai": "TEST_SECRET_NEVER_REFLECT"})
    assert response.status_code == 422 and "TEST_SECRET_NEVER_REFLECT" not in response.text


def test_network_firewall_and_cloud_run_v1():
    network = {
        "name": "//compute.googleapis.com/projects/am-training-demo/global/networks/TEST_net",
        "assetType": "compute.googleapis.com/Network",
        "resource": {"version": "v1", "data": {"name": "TEST_net"}},
    }
    firewall = {
        "name": "//compute.googleapis.com/projects/am-training-demo/global/firewalls/TEST_rule",
        "assetType": "compute.googleapis.com/Firewall",
        "resource": {
            "version": "v1",
            "data": {
                "network": network["name"],
                "sourceRanges": ["0.0.0.0/0"],
                "allowed": [{"IPProtocol": "tcp", "ports": ["443"]}],
            },
        },
    }
    service = {
        "name": "//run.googleapis.com/projects/am-training-demo/locations/europe-west1/services/TEST_run",
        "assetType": "run.googleapis.com/Service",
        "resource": {
            "version": "v1",
            "data": {
                "metadata": {
                    "labels": {"agent_role": "TEST_agent"},
                    "annotations": {"run.googleapis.com/ingress": "all"},
                },
                "spec": {
                    "template": {
                        "spec": {
                            "serviceAccountName": "am-agent@am-training-demo.iam.gserviceaccount.com"
                        }
                    }
                },
            },
        },
    }
    result = import_cai(json.dumps([network, firewall, service]))
    assert firewall["name"] in result["report"]["mapped"]
    assert sum(e["type"] == "network_reachable" for e in result["project"]["edges"]) == 2
    assert any(n["type"] == "agent" for n in result["project"]["nodes"])


def test_changed_iam_and_aggregate_graph_limit():
    rows = json.loads(text("TEST_assets.json"))["assets"]
    rows[1]["iamPolicy"] = {
        "bindings": [
            {
                "role": "roles/storage.objectViewer",
                "members": ["serviceAccount:am-agent@am-training-demo.iam.gserviceaccount.com"],
            }
        ]
    }
    before = Project.model_validate(import_cai(json.dumps(rows), project(), bindings())["project"])
    rows[1]["iamPolicy"]["bindings"][0]["role"] = "roles/storage.objectAdmin"
    result = compare(before, json.dumps(rows), bindings())
    assert any(f["kind"] == "iam_changed" for f in result["findings"])
    many = [
        {
            "name": f"//storage.googleapis.com/TEST_{i}",
            "assetType": "storage.googleapis.com/Bucket",
            "resource": {"data": {}},
        }
        for i in range(100)
    ]
    with pytest.raises(ValueError):
        compare(project(), json.dumps(many))
