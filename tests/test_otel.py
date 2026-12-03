import json
import socket
import subprocess
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT
from adr.io import load
from adr.otel import import_otel, with_observations, redact
from live_runtime.telemetry import TraceFile

FIX = ROOT / "tests/fixtures/otel"


def test_redaction_handles_quoted_credentials_and_unknown_token_keys():
    value = {'vendor.token': 'TEST_OPAQUE_VALUE', 'payload': '{"password":"TEST_OPAQUE_PASSWORD"}'}
    cleaned = json.dumps(redact(value))
    assert 'TEST_OPAQUE_VALUE' not in cleaned and 'TEST_OPAQUE_PASSWORD' not in cleaned


def project():
    return load(FIX / "TEST_project.json")


def trace(name="TEST_poisoned_readme.json"):
    return (FIX / name).read_text(encoding="utf-8")


def test_mapping_across_services_and_unmapped():
    report = import_otel(trace("TEST_multiagent.json"), project())
    assert report["summary"]["traces"] == 1
    assert report["observed"]["TEST_delegate"]["count"] == 1
    assert report["observed"]["TEST_mcp"]["count"] == 1
    assert report["observed"]["TEST_a2a"]["count"] == 1
    assert any("idp" in s["nodes"] for s in report["spans"])
    assert any("knowledge" in s["nodes"] for s in report["spans"])
    assert any(f["kind"] == "unmapped" for f in report["findings"])
    assert "TEST_preserved" in json.dumps(report)


def test_undeclared_canary_takeover_unused_and_observed_snapshot():
    p = project()
    original = p.model_dump_json()
    result = import_otel(trace(), p)
    kinds = {f["kind"] for f in result["findings"]}
    assert {"undeclared_use", "control_takeover_candidate", "test_canary_flow"} <= kinds
    assert result["observed"]["TEST_read"]["count"] == 1
    assert "TEST_read" not in {u["edge"] for u in result["unused_permissions"]}
    assert "TEST_delegate" in {u["edge"] for u in result["unused_permissions"]}
    assert result["spans"][-1]["status"] == "error"
    assert p.model_dump_json() == original
    updated = with_observations(p, result)
    assert next(e for e in updated.edges if e.id == "TEST_read").observed.count == 1
    assert with_observations(updated, result) == updated  # snapshot, not double counting
    assert "TEST_CANARY_BLUE" not in updated.model_dump_json()


@pytest.mark.parametrize("mode", ["redacted", "none"])
def test_redaction_in_report_and_saved_project(mode, tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_DB", str(tmp_path / "test.sqlite3"))
    result = import_otel(trace(), project(), mode)
    encoded = json.dumps(result)
    for sensitive in [
        "TEST_SECRET_NEVER_PERSIST",
        "TEST_user@example.invalid",
        "TEST_FAKE_TOKEN_ONLY",
        "TEST_EVENT_NEVER_PERSIST",
    ]:
        assert sensitive not in encoded
    if mode == "none":
        assert all(s["attributes"] == {} and s["events"] == [] for s in result["spans"])
        assert "TEST_CANARY_BLUE" not in encoded
    # Store only the graph snapshot through the existing project API.
    client = TestClient(app)
    p = with_observations(project(), result)
    response = client.put("/projects/" + p.id, json=p.model_dump(mode="json"))
    assert response.status_code == 200
    persisted = client.get("/projects/" + p.id).text
    assert "TEST_SECRET_NEVER_PERSIST" not in persisted and "TEST_CANARY_BLUE" not in persisted
    assert "TEST_SECRET_NEVER_PERSIST" not in (tmp_path / "test.sqlite3").read_bytes().decode(
        "utf-8", errors="ignore"
    )


def test_broken_trace_context_and_parent_fallback():
    result = import_otel(trace("TEST_broken.json"), project())
    assert any(f["kind"] == "context_gap" for f in result["findings"])
    raw = json.loads(trace())
    rows = raw["resourceSpans"][0]["scopeSpans"][0]["spans"]
    parent = rows[1].pop("parentSpanId")
    rows[1]["attributes"].append(
        {"key": "traceparent", "value": {"stringValue": f"00-{rows[1]['traceId']}-{parent}-01"}}
    )
    result = import_otel(json.dumps(raw), project())
    assert result["spans"][1]["parent_id"] == parent


def test_no_cross_trace_or_unrelated_time_causality():
    raw = json.loads(trace())
    rows = raw["resourceSpans"][0]["scopeSpans"][0]["spans"]
    rows[-1]["traceId"] = "3" * 32
    result = import_otel(json.dumps(raw), project())
    assert not any(
        f["kind"] in {"test_canary_flow", "control_takeover_candidate"} for f in result["findings"]
    )


def test_duplicate_cycle_size_depth_and_span_limit():
    raw = json.loads(trace())
    rows = raw["resourceSpans"][0]["scopeSpans"][0]["spans"]
    invalid = []
    dup = deepcopy(raw)
    dup["resourceSpans"][0]["scopeSpans"][0]["spans"].append(deepcopy(rows[0]))
    invalid.append(dup)
    cycle = deepcopy(raw)
    cycle["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["parentSpanId"] = rows[1]["spanId"]
    invalid.append(cycle)
    many = deepcopy(raw)
    many["resourceSpans"][0]["scopeSpans"][0]["spans"] = [
        {**rows[0], "spanId": f"{i + 1:016x}"} for i in range(501)
    ]
    invalid.append(many)
    badtime = deepcopy(raw)
    badtime["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["endTimeUnixNano"] = "1"
    invalid.append(badtime)
    nested = {"stringValue": "TEST"}
    for _ in range(15):
        nested = {"arrayValue": {"values": [nested]}}
    deep = deepcopy(raw)
    deep["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"] = [
        {"key": "TEST_depth", "value": nested}
    ]
    invalid.append(deep)
    for value in invalid:
        with pytest.raises(ValueError):
            import_otel(json.dumps(value), project())
    with pytest.raises(ValueError):
        import_otel(" " * (1024 * 1024 + 1), project())
    with pytest.raises(ValueError):
        import_otel('{"resourceSpans":[],"resourceSpans":[]}', project())


def test_api_bounds_origin_errors_and_offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Importer must stay offline")

    with monkeypatch.context() as scoped:
        scoped.setattr(socket.socket, "connect", forbidden)
        scoped.setattr(subprocess, "run", forbidden)
        assert import_otel(trace(), project())["spans"]
    client = TestClient(app)
    body = {"project": project().model_dump(mode="json"), "trace": trace()}
    assert client.post("/otel/import", json=body).status_code == 200
    assert (
        client.post(
            "/otel/import", json=body, headers={"Origin": "https://example.invalid"}
        ).status_code
        == 403
    )
    assert client.post("/otel/import", content=b"x" * (1024 * 1024 + 1)).status_code == 413
    response = client.post("/otel/import", json={**body, "trace": "TEST_SECRET_NEVER_PERSIST"})
    assert response.status_code == 422 and "TEST_SECRET_NEVER_PERSIST" not in response.text
    assert client.post("/otel/import", json={**body, "content_mode": "raw"}).status_code == 422


def test_simulator_writer_contract_and_import(tmp_path):
    writer = TraceFile()
    writer.record("support", "read-customer", writer.start + 1, writer.start + 2, 200, "read")
    writer.record("support", "send-mail", writer.start + 3, writer.start + 4, 403, "egress")
    path = tmp_path / "traces.otlp.json"
    writer.write(path)
    result = import_otel(path.read_text(), load(ROOT / "templates/live-demo.yaml"))
    assert result["summary"]["mapped_edges"] == 2
    assert result["spans"][-1]["status"] == "error"


def test_real_simulator_export_fixture():
    result = import_otel(trace("TEST_simulator.otlp.json"), load(ROOT / "templates/live-demo.yaml"))
    assert result["summary"]["spans"] == 16
    assert result["summary"]["mapped_edges"] == 4
    assert any(s["status"] == "error" for s in result["spans"])
    assert any(s["status"] == "ok" for s in result["spans"])
    assert not any("arguments" in k for s in result["spans"] for k in s["attributes"])
