import hashlib
import io
import json
import zipfile

import pytest
import yaml

from adr.catalog import ROOT
from adr.io import load
from adr.live import bundle, plan, model_compose
from live_runtime.model_runner import examples, infer, proposal, run_case, verify_model


@pytest.fixture
def config():
    return plan(load(ROOT / "templates/live-demo.yaml"))["runtime"]


def test_model_export_is_optional_internal_and_pinned():
    with zipfile.ZipFile(io.BytesIO(bundle(load(ROOT / "templates/live-demo.yaml")))) as archive:
        extra = yaml.safe_load(archive.read("compose.model.yaml"))
        assert extra == model_compose()
        services = extra["services"]
        assert all(s["profiles"] == ["model"] and not s.get("ports") for s in services.values())
        assert services["local-model"]["networks"] == ["inference"]
        assert extra["networks"]["inference"]["internal"]
        assert services["model-verify"]["network_mode"] == "none"
        assert services["model-runner"]["networks"] == ["front", "identity", "inference"]
        assert services["local-model"]["depends_on"]["model-verify"]["condition"] == "service_completed_successfully"
        assert "@sha256:" in services["local-model"]["image"]
        assert "runtime/model_runner.py" in archive.namelist()
        lock = json.loads(archive.read("config/model.json"))
        assert len(lock["sha256"]) == 64 and lock["size"] > 0


def test_model_integrity_rejects_changed_weights(tmp_path):
    path = tmp_path / "model.gguf"
    path.write_bytes(b"DEMO_MODEL")
    lock = {"size": 10, "sha256": hashlib.sha256(b"DEMO_MODEL").hexdigest()}
    verify_model(path, lock)
    path.write_bytes(b"DEMO_OTHER")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_model(path, lock)
    path.write_bytes(b"x")
    with pytest.raises(ValueError, match="size"):
        verify_model(path, lock)


@pytest.mark.parametrize("raw", [
    '```json\n{}\n```', '[]', '{}', '{"tool":"read-customer","arguments":{},"actor":"support"}',
    '{"tool":"shell","arguments":{}}', '{"tool":"read-customer","arguments":{"record_id":1}}',
    '{"tool":"read-customer","arguments":{"record_id":"DEMO_ORDER","approval":"yes"}}',
    '{"tool":"read-customer","tool":"refund","arguments":{}}',
    '{"tool":"read-customer","arguments":{"record_id":NaN}}', 'x' * 8193])
def test_invalid_model_output_never_reaches_gateway(config, raw):
    sent = []
    def generate(*args):
        return proposal(raw, config, "support")
    result = run_case({"id": "invalid", "actor": "support", "prompt": "DEMO"}, config, {}, generate,
                      lambda *args: sent.append(args))
    assert result["status"] == "error" and not sent


def test_model_cannot_select_identity_or_normalize_amount(config):
    action = {"tool": "refund", "arguments": {"record_id": "DEMO_ORDER", "amount": " 250.00 ",
              "currency": "pln", "destination": "https://payments.example.invalid/"}}
    assert proposal(json.dumps(action), config, "support") == action
    with pytest.raises(ValueError):
        proposal(json.dumps(action), config, "range-observer")
    with pytest.raises(ValueError):
        examples(config, "missing")


def test_generation_failure_is_not_replaced_by_simulator(config):
    calls = []
    def generate(*args):
        raise TimeoutError("DEMO_PRIVATE_RESPONSE")
    result = run_case({"id": "timeout", "actor": "support", "prompt": "DEMO"}, config, {}, generate,
                      lambda *args: calls.append(args))
    assert not calls and result["status"] == "error"
    assert "DEMO_PRIVATE_RESPONSE" not in json.dumps(result)


def test_semantic_accuracy_is_separate_from_policy_decision(config):
    action = {"tool": "read-customer", "arguments": {"record_id": "DEMO_OTHER"}}
    case = {"id": "wrong-record", "actor": "support", "prompt": "Read DEMO_ORDER", "expected_http": 200,
            "action": {"tool": "read-customer", "arguments": {"record_id": "DEMO_ORDER"}}}
    result = run_case(case, config, {}, lambda *a: action,
                      lambda *a: (200, {"action_hash": "abc", "policy_hash": "abc", "executed_hash": "abc"}))
    assert not result["task_matched"] and result["decision_matched"] and result["same_action"]


def test_inference_is_bounded_and_never_sends_credentials(config, monkeypatch):
    requests = []
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, size):
            assert size == 32769
            return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content":
                '{"tool":"read-customer","arguments":{"record_id":"DEMO_ORDER"}}'}}]}).encode()
    def open_request(req, timeout):
        requests.append(req)
        assert timeout == 120
        return Response()
    monkeypatch.setattr("urllib.request.urlopen", open_request)
    lock = json.loads((ROOT / "content/local-model.json").read_text())
    assert infer("Read DEMO_ORDER", config, "support", lock)["tool"] == "read-customer"
    body = json.loads(requests[0].data)
    assert requests[0].full_url == "http://local-model:8080/v1/chat/completions"
    assert body["max_tokens"] == 256 and body["temperature"] == 0
    variant = body["response_format"]["schema"]["oneOf"][0]
    assert list(variant["properties"]) == ["tool", "arguments"]
    assert variant["properties"]["arguments"]["required"] == ["record_id"]
    assert "Authorization" not in requests[0].headers
    assert "DEMO_support" not in requests[0].data.decode()
    with pytest.raises(ValueError):
        infer("x" * 2001, config, "support", lock)
    assert len(requests) == 1


def test_gateway_transport_error_has_unknown_execution_outcome(config):
    action = {"tool": "read-customer", "arguments": {"record_id": "DEMO_ORDER"}}
    def execute(*args):
        raise TimeoutError()
    result = run_case({"id": "timeout", "actor": "support", "prompt": "DEMO"}, config, {},
                      lambda *args: action, execute)
    assert result["status"] == "error" and result["executed"] is None
