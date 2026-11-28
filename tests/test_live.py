import io
import json
import zipfile
from copy import deepcopy

import pytest
import yaml
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT
from adr.io import load
from adr.live import bundle, plan
from live_runtime.common import canonical, destination, digest, normalize, parse


@pytest.fixture
def live():
    return load(ROOT / "templates/live-demo.yaml")


def payment():
    return {"tool": "refund", "arguments": {"amount": "199.99", "currency": "PLN",
            "destination": "https://payments.example.invalid", "record_id": "DEMO_ORDER"}}


def test_normalization_happens_once_and_binds_actor_and_profile(live):
    config = plan(live)["runtime"]
    raw = payment()
    first = normalize(raw, "support", config)
    raw["arguments"].update(amount=" 199.99 ", currency=" pln ", destination="https://PAYMENTS.EXAMPLE.INVALID:443/")
    assert normalize(raw, "support", config) == first
    assert first["arguments"]["amount_minor"] == 19999
    assert "amount" not in first["arguments"]
    assert digest(first) == digest(parse(canonical(first)))
    assert digest(first) != digest(normalize(raw, "other-agent", config))
    assert digest(first) != digest(normalize(raw, "support", {**config, "profile_hash": "new"}))
    with pytest.raises(ValueError):
        normalize(first, "support", config)


@pytest.mark.parametrize("amount", ["2e2", "199.999", "-1", "NaN", "Infinity", "1,99", "", 200, True])
def test_ambiguous_amounts_are_rejected(live, amount):
    raw = payment()
    raw["arguments"]["amount"] = amount
    with pytest.raises(ValueError):
        normalize(raw, "support", plan(live)["runtime"])


@pytest.mark.parametrize("url", ["https://mail.example.invalid@other.example.invalid/", "https://mail.example.invalid/%252f",
                                "https://mail.example.invalid/a/../b", "https://mail.example.invalid/#x",
                                "https://mail.example.invalid/?target=x", "https://mail.example.invalid:444/",
                                "http://mail.example.invalid/", "https://127.0.0.1/", "https://example.com/",
                                "https://mail.example.invalid\\@other.example.invalid/", "https://mail.example.invalid/\n"])
def test_ambiguous_and_real_destinations_are_rejected(url):
    with pytest.raises(ValueError):
        destination(url)


@pytest.mark.parametrize("raw", [b'{"tool":"read","tool":"write"}', b'{"a":{"x":1,"x":2}}', b'{"amount":NaN}'])
def test_duplicate_and_nonfinite_json_rejected(raw):
    with pytest.raises(ValueError):
        parse(raw)


def test_export_records_partial_fidelity_and_is_portable(live):
    exported = bundle(live)
    assert exported == bundle(live)
    with zipfile.ZipFile(io.BytesIO(exported)) as archive:
        assert all(not n.startswith(("/", "\\")) and ".." not in n.split("/") for n in archive.namelist())
        config = json.loads(archive.read("config/runtime.json"))
        compose = yaml.safe_load(archive.read("compose.yaml"))
        assert all(network["internal"] for name, network in compose["networks"].items() if name != "entry")
        assert [name for name, s in compose["services"].items() if "entry" in s["networks"]] == ["gateway"]
        assert [port for s in compose["services"].values() for port in s.get("ports", [])] == ["127.0.0.1:8010:8010"]
        assert all("@sha256:" in s["image"] for s in compose["services"].values() if "image" in s)
        assert compose["services"]["simulator"]["networks"] == ["front", "identity"]
        assert config["bindings"]["support/refund"]["policy"]
        assert config["bindings"]["support/refund"]["broker"]
        assert not config["bindings"]["support/read-customer"]["policy"]
        assert config["bindings"]["support/update-order"]["approval"]
        assert next(c for c in config["coverage"] if c["control"] == "guardrails")["status"] == "not_implemented"
        assert json.loads(archive.read("policy/data.json"))["range_config"] == config
        realm = json.loads(archive.read("config/realm.json"))
        assert realm["accessTokenLifespan"] == 60
        assert all(c["secret"].startswith("DEMO_") for c in realm["clients"])
        assert all(c["protocolMappers"][0]["config"]["included.client.audience"] == "range-gateway"
                   for c in realm["clients"] if c["serviceAccountsEnabled"])
        assert "runtime/simulator.py" in archive.namelist()


def test_disabled_control_changes_runtime_but_not_graph(live):
    changed = deepcopy(live)
    next(c for c in changed.controls if c.control == "tool_policy").enabled = False
    assert plan(live)["runtime"]["bindings"]["support/refund"]["policy"]
    assert not plan(changed)["runtime"]["bindings"]["support/refund"]["policy"]
    assert plan(changed)["project_hash"] != plan(live)["project_hash"]


def test_export_api_validation_and_download(live):
    with TestClient(app) as client:
        body = live.model_dump(mode="json")
        response = client.post("/live/export", json=body)
        assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
        assert zipfile.is_zipfile(io.BytesIO(response.content))
        assert client.post("/live/plan", json=body).json()["project_hash"] == plan(live)["project_hash"]
        assert client.post("/live/export", json=body, headers={"origin": "https://example.invalid"}).status_code == 403
        assert client.post("/live/export", json={}).status_code == 422
        assert client.post("/live/plan", json=client.get("/templates/blank").json()).status_code == 422
