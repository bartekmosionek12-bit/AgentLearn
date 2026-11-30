import json
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.pipeline import Report, gate, latest
from scripts.security_pipeline import model_result, trivy_counts
from scripts.security_pipeline import write, sha
from scripts.verify_pipeline import verify_hashes


def sample():
    return {"schema_version": "1.0", "run_id": "a" * 32,
            "created_at": datetime.now(timezone.utc).isoformat(), "commit": "b" * 40,
            "dirty": False, "profile": "c" * 64, "source_hash": "d" * 64, "tools": {},
            "checks": [{"tool": tool, "subject": "DEMO", "status": "pass", "counts": {},
                        "note": "DEMO"}
                       for tool in ("trivy", "syft", "gitleaks", "cosign", "safeloadai")]}


def test_optional_checkov_gate_requires_complete_report():
    data = sample()
    data["tools"]["checkov"] = "TEST_pinned_image"
    assert gate(Report.model_validate(data)) == "incomplete"
    data["checks"].append({"tool": "checkov", "subject": "TEST_plan", "status": "findings", "note": "TEST"})
    assert gate(Report.model_validate(data)) == "blocked"
    data["checks"][-1]["status"] = "error"
    assert gate(Report.model_validate(data)) == "error"
    data["checks"][-1]["status"] = "pass"
    assert gate(Report.model_validate(data)) == "pass"


@pytest.mark.parametrize("status,expected", [("error", "error"), ("findings", "blocked"),
                         ("no_input", "incomplete"), ("unsupported", "incomplete"),
                         ("pass", "pass")])
def test_gate_never_treats_missing_or_failed_scans_as_pass(status, expected):
    data = sample()
    data["checks"][-1]["status"] = status
    assert gate(Report.model_validate(data)) == expected


def test_missing_tool_cannot_be_replaced_by_duplicate():
    data = sample()
    data["checks"][-1] = data["checks"][0]
    assert gate(Report.model_validate(data)) == "incomplete"


def test_readonly_api_rejects_invalid_and_oversized_report(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_PIPELINE_DIR", str(tmp_path))
    client = TestClient(app)
    assert client.get("/pipeline").json()["state"] == "empty"
    path = tmp_path / "latest.json"
    for raw in ("{", "x" * (1024 * 1024 + 1), json.dumps({**sample(), "secret": "DEMO"})):
        path.write_text(raw)
        result = client.get("/pipeline")
        assert result.json()["state"] == "invalid"
        assert result.json()["report"] is None
        assert result.headers["cache-control"] == "no-store"
    assert client.post("/pipeline").status_code == 405


def test_stale_future_and_naive_timestamps(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_PIPELINE_DIR", str(tmp_path))
    data = sample()
    data["created_at"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    path = tmp_path / "latest.json"
    path.write_text(json.dumps(data))
    assert latest()["stale"] is True
    for date in (datetime.now(timezone.utc) + timedelta(days=1), datetime.now()):
        data["created_at"] = date.isoformat()
        path.write_text(json.dumps(data))
        assert latest()["state"] == "invalid"


@pytest.mark.parametrize("verdict,code,status", [("CLEAN", 0, "pass"),
                         ("CLEAN", 6, "error"), ("SUSPICIOUS", 3, "findings"),
                         ("MALICIOUS", 1, "findings"), ("UNSUPPORTED", 5, "unsupported"),
                         (None, 6, "error")])
def test_safeloadai_full_verdicts(verdict, code, status):
    assert model_result({"verdict": verdict}, code)[0] == status


def test_scanner_malformed_output_fails_closed():
    with pytest.raises(ValueError):
        model_result([], 0)
    with pytest.raises(ValueError):
        model_result({"verdict": "NEW_VERDICT"}, 0)
    with pytest.raises(ValueError):
        trivy_counts({})


def test_trivy_counts_including_unfixed_and_multiple_targets():
    counts = trivy_counts({"SchemaVersion": 2, "ArtifactName": "DEMO",
                          "Results": [{"Vulnerabilities": [{"Severity": "CRITICAL"}]},
                                      {"Vulnerabilities": [{"Severity": "HIGH"}]}, {}]})
    assert counts == {"CRITICAL": 1, "HIGH": 1, "MEDIUM": 0, "LOW": 0, "UNKNOWN": 0}


def test_manifest_rejects_artifact_and_report_tampering(tmp_path):
    data = sample()
    write(tmp_path / "source-manifest.json", {"DEMO.py": "e" * 64})
    write(tmp_path / "checks.json", [c for c in data["checks"] if c["tool"] != "cosign"])
    artifacts = {p.name: sha(p) for p in tmp_path.iterdir()}
    data["source_hash"] = artifacts["source-manifest.json"]
    manifest = {key: data[key] for key in ("run_id", "profile", "commit", "dirty", "tools")}
    manifest["artifacts"] = artifacts
    write(tmp_path / "manifest.json", manifest)
    write(tmp_path / "report.json", data)
    verify_hashes(tmp_path)
    data["checks"][0]["status"] = "findings"
    write(tmp_path / "report.json", data)
    with pytest.raises(ValueError, match="Checks differ"):
        verify_hashes(tmp_path)
    data["checks"][0]["status"] = "pass"
    write(tmp_path / "report.json", data)
    write(tmp_path / "source-manifest.json", {"changed": True})
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_hashes(tmp_path)


def test_manifest_rejects_paths_outside_evidence(tmp_path):
    write(tmp_path / "manifest.json", {"artifacts": {"../DEMO": "a" * 64}})
    with pytest.raises(ValueError, match="Unsafe artifact"):
        verify_hashes(tmp_path)
