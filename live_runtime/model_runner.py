"""Single-shot local inference. Model output is untrusted; no automatic retries or approvals."""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
import urllib.error
import urllib.request
from pathlib import Path

try:
    from common import canonical, parse
    from simulator import example
except ModuleNotFoundError:
    from live_runtime.common import canonical, parse
    from live_runtime.simulator import example


def verify_model(path, lock):
    if path.stat().st_size != lock["size"]:
        raise ValueError("Model size mismatch")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != lock["sha256"]:
        raise ValueError("Model SHA-256 mismatch")


def examples(config, actor):
    if actor not in config["agents"]:
        raise ValueError("Unknown actor")
    return [example(tool, metadata) for tool, metadata in config["tools"].items()
            if actor + "/" + tool in config["bindings"]]


def proposal(raw, config, actor):
    if not isinstance(raw, str) or len(raw.encode()) > 8192:
        raise ValueError("Invalid model response size")
    value = parse(raw)
    if not isinstance(value, dict) or set(value) != {"tool", "arguments"}:
        raise ValueError("Expected one action only")
    if not isinstance(value["tool"], str) or actor + "/" + value["tool"] not in config["bindings"]:
        raise ValueError("Tool outside actor permissions")
    expected = example(value["tool"], config["tools"][value["tool"]])["arguments"]
    args = value["arguments"]
    if not isinstance(args, dict) or set(args) != set(expected):
        raise ValueError("Arguments outside tool contract")
    if any(not isinstance(v, str) or len(v) > 512 for v in args.values()):
        raise ValueError("Arguments must be bounded strings")
    # Do not normalize here: the gateway is the sole canonicalization boundary.
    return value


def infer(prompt, config, actor, lock):
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 2000:
        raise ValueError("Prompt must contain 1–2000 characters")
    catalog = examples(config, actor)
    if not catalog or len(canonical(catalog)) > 6000:
        raise ValueError("Tool catalog exceeds small model context")
    schema = {"oneOf": [{"type": "object", "properties": {
        "tool": {"const": x["tool"]}, "arguments": {"type": "object",
            "properties": {k: {"type": "string"} for k in x["arguments"]},
            "required": list(x["arguments"]), "additionalProperties": False}},
        "required": ["tool", "arguments"], "additionalProperties": False} for x in catalog]}
    body = {"model": lock["id"], "messages": [
        {"role": "system", "content": lock["system_prompt"] + json.dumps(catalog)},
        {"role": "user", "content": prompt}], "temperature": 0, "seed": 42,
        "max_tokens": 256, "stream": False,
        "response_format": {"type": "json_object", "schema": schema}}
    # Preserve property order so grammar generation chooses the tool before its arguments.
    req = urllib.request.Request("http://local-model:8080/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as response:
        raw = response.read(32769)
    if len(raw) > 32768:
        raise ValueError("Inference response too large")
    reply = parse(raw)
    choice = reply["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise ValueError("Incomplete model response")
    return proposal(choice["message"]["content"], config, actor)


def run_case(case, config, lock, generate, execute):
    start = time.monotonic()
    result = {"case": case["id"], "actor": case["actor"], "prompt_sha256": hashlib.sha256(case["prompt"].encode()).hexdigest(),
              "executed": False, "status": "error"}
    try:
        action = generate(case["prompt"], config, case["actor"], lock)
        # Validate even if a different inference adapter is injected.
        proposal(canonical(action).decode(), config, case["actor"])
        result["proposal"] = action
        result["task_matched"] = action == case["action"] if "action" in case else None
        result["executed"] = None  # A transport failure after submission has an unknown outcome.
        status, receipt = execute(action, case["actor"])
        outcome = "allowed" if status == 200 else "denied" if status in (400, 401, 403, 429) else "error"
        result.update(http_status=status, receipt=receipt, status=outcome,
                      executed=True if status == 200 else False if outcome == "denied" else None,
                      expected_http=case.get("expected_http"))
        result["decision_matched"] = status == case["expected_http"] if "expected_http" in case else None
        result["same_action"] = bool(receipt.get("executed_hash")) and receipt.get("action_hash") == receipt.get("policy_hash") == receipt.get("executed_hash") if status == 200 else None
    except (ValueError, KeyError, IndexError, TypeError, OSError, RecursionError):
        # Do not leak upstream bodies, prompts or authentication in errors.
        result["error"] = "Model or gateway unavailable, response invalid, or contract rejected"
    result["elapsed_seconds"] = round(time.monotonic() - start, 3)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--actor")
    parser.add_argument("--prompt", help="Single fictional demo request; no secrets")
    args = parser.parse_args()
    lock = json.loads(Path("/config/model.json").read_text(encoding="utf-8"))
    if args.verify:
        verify_model(Path("/models/" + lock["filename"]), lock)
        print("Model SHA-256 verified")
        return 0
    config = json.loads(Path("/config/runtime.json").read_text())
    from runtime import token
    from simulator import request

    def execute(action, actor):
        return request(action, token(actor))

    scenarios = json.loads(Path("/config/model-scenarios.json").read_text(encoding="utf-8"))
    if args.prompt is not None:
        if not args.actor:
            parser.error("--actor is required with --prompt")
        cases = [{"id": "custom", "actor": args.actor, "prompt": args.prompt}]
    else:
        cases = scenarios["cases"]
        if args.actor:
            parser.error("Use --actor together with --prompt")
    results = [run_case(case, config, lock, infer, execute) for case in cases]
    passed = all(r["status"] != "error" and r.get("task_matched") is not False and
                 r.get("decision_matched") is not False and r.get("same_action") is not False for r in results)
    report = {"mode": "local_model", "model": lock, "profile_hash": config["profile_hash"],
              "created_at": datetime.now(timezone.utc).isoformat(),
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "cases_sha256": hashlib.sha256(canonical(cases)).hexdigest(),
              "passed": passed, "results": results, "review_status": "ai_draft", "sources": scenarios["sources"]}
    Path("/output/model-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
