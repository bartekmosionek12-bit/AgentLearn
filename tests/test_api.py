import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.io import dumps, loads
from adr.models import Project


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADR_DB", str(tmp_path / "projects.sqlite3"))
    with TestClient(app) as client:
        yield client


def test_main_flow_template_save_reload_analyze_export(client):
    project = client.get("/templates/customer-service").json()
    assert client.put("/projects/customer-service", json=project).status_code == 200
    reloaded = client.get("/projects/customer-service").json()
    assert reloaded == project
    assert client.get("/projects").json() == [{"id": project["id"], "name": project["name"]}]
    report = client.post("/analyze", json=reloaded)
    assert report.status_code == 200
    assert len(report.json()["findings"]) == 16
    md = client.post("/analyze?format=markdown", json=reloaded)
    assert "szkic - do weryfikacji" in md.text and "R01" in md.text
    yaml = client.get("/projects/customer-service?format=yaml")
    assert loads(yaml.text) == Project.model_validate(project)
    assert client.put("/projects/customer-service", content=yaml.content).status_code == 200
    project["name"] = "Updated"
    client.put("/projects/customer-service", json=project)
    assert client.get("/projects/customer-service").json()["name"] == "Updated"


def test_errors_and_local_boundary(client, demo):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/projects/missing").status_code == 404
    assert client.get("/templates/not-a-file").status_code == 422
    assert client.put("/projects/wrong-id", json=demo).status_code == 422
    assert client.post("/analyze", json={}).status_code == 422
    assert client.post("/analyze", content=b"x" * 1_048_577).status_code == 413
    assert client.put("/projects/customer-service", json=demo, headers={"origin": "https://evil.invalid"}).status_code == 403
    assert client.get("/health", headers={"host": "evil.invalid"}).status_code == 400
    assert client.post("/analyze", json=demo, headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_schema_and_catalog(client):
    assert "Project" == client.get("/schema").json()["title"]
    cat = client.get("/catalog").json()
    assert len(cat["risks"]) == 11
    assert cat["frameworks"]["review_status"] == "ai_draft"
    assert cat["frameworks"]["sources"]
    for framework in ("agentic", "llm"):
        metadata = cat["frameworks"][framework]
        assert len(metadata["ids"]) == 10
        for rule in cat["risks"].values():
            assert all(mapping in {f"{id}:{metadata['edition']}" for id in metadata["ids"]}
                       for mapping in rule["owasp"][framework])
    for group in (cat[key] for key in ("risks", "controls", "node_types", "edge_types")):
        for item in group.values():
            assert item["sources"] and item["review_status"] == "ai_draft"


def test_cli_analyze_and_reject_invalid_file(tmp_path, demo):
    path = tmp_path / "project.yaml"
    path.write_text(dumps(Project.model_validate(demo), "yaml"), encoding="utf-8")
    out = tmp_path / "report.md"
    result = subprocess.run([sys.executable, "-m", "adr.cli", "analyze", str(path),
                             "--format", "markdown", "--output", str(out)], capture_output=True)
    assert result.returncode == 0
    assert "R01" in out.read_text(encoding="utf-8")
    path.write_text("bad: data", encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "adr.cli", "validate", str(path)], capture_output=True)
    assert result.returncode == 2
