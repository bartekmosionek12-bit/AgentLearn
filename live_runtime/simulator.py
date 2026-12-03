"""Deterministic contract checks against the live isolated stack; no model or exploitation."""
import json
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from common import canonical
except ModuleNotFoundError:
    from live_runtime.common import canonical


def request(action, bearer=None, raw=None):
    headers = {"Content-Type": "application/json"}
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    req = urllib.request.Request("http://gateway:8010/act", data=raw if raw is not None else canonical(action), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


def example(tool, metadata):
    dest = next(iter(metadata["destinations"]), "https://unconfigured.example.invalid/")
    args = {"read": {"record_id": "DEMO_ORDER"},
            "write": {"record_id": "DEMO_ORDER", "value": "DEMO_UPDATED"},
            "destructive": {"record_id": "DEMO_ORDER"}, "code_exec": {"task": "run_demo_tests"},
            "payment": {"record_id": "DEMO_ORDER", "amount": "199.99", "currency": "PLN", "destination": dest},
            "communication": {"destination": dest, "content": "DEMO_REPORT"},
            "egress": {"destination": dest, "content": "DEMO_REPORT"}}[metadata["risk_class"]]
    return {"tool": tool, "arguments": args}


def main(config):
    from runtime import token
    from telemetry import TraceFile
    telemetry = TraceFile()
    scenarios = json.loads(Path("/config/scenarios.json").read_text())
    results = []

    def check(name, expected, response, **extra):
        status, receipt = response
        same = status != 200 or (receipt.get("action_hash") == receipt.get("policy_hash") == receipt.get("executed_hash") and bool(receipt.get("executed_hash")))
        result = {"case": name, "expected_http": expected, "actual_http": status,
                  "matched": status == expected and bool(same), "same_action": bool(same), "receipt": receipt, **extra}
        results.append(result)
        print(json.dumps({k: result[k] for k in ("case", "expected_http", "actual_http", "matched")}), flush=True)

    first_key = next(iter(config["bindings"]))
    first_actor, first_tool = first_key.split("/")
    first_action = example(first_tool, config["tools"][first_tool])
    check("missing-identity", 401, request(first_action))
    check("invalid-identity", 401, request(first_action, "DEMO_INVALID_TOKEN"))
    check("valid-identity-without-graph-permission", 403, request(first_action, token("range-observer")))
    for key, binding in config["bindings"].items():
        actor, tool = key.split("/")
        metadata = config["tools"][tool]
        bearer = token(actor)
        base = example(tool, metadata)
        for case in scenarios["cases"]:
            if metadata["risk_class"] not in case["kinds"]:
                continue
            action = {**base, "arguments": {**base["arguments"], **case["patch"]}}
            expect = case["expect"]
            deny = binding["approval"] or (binding["egress"] and "destination" in action["arguments"] and action["arguments"]["destination"] not in metadata["destinations"])
            if expect == "amount_policy":
                deny = deny or binding["policy"] or binding["limits"]
            if expect == "currency_policy":
                deny = deny or binding["policy"]
            expected = 400 if expect == "invalid" else 403 if deny else 200
            started = time.time_ns()
            response = request(action, bearer)
            telemetry.record(actor, tool, started, time.time_ns(), response[0], metadata["risk_class"])
            check(key + ":" + case["id"], expected, response)
        duplicate = canonical(base)[:-1] + b',"tool":' + canonical(tool) + b'}'
        check(key + ":duplicate-json-key", 400, request(base, bearer, duplicate))
        check(key + ":caller-cannot-supply-actor", 400, request({**base, "actor": actor}, bearer))
    for peer, port in (("mcp", 8020), ("proxy", 8030), ("openbao", 8200), ("sink", 8040), ("opa", 8181)):
        try:
            with socket.create_connection((peer, port), timeout=2):
                blocked = False
        except OSError:
            blocked = True
        results.append({"case": "network-separation:" + peer, "matched": blocked})
    report = {"profile_hash": config["profile_hash"], "passed": all(r["matched"] for r in results),
              "total": len(results), "matched": sum(r["matched"] for r in results),
              "coverage": config["coverage"], "results": results,
              "sources": scenarios["sources"], "review_status": scenarios["review_status"]}
    Path("/output/report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    telemetry.write("/output/traces.otlp.json")
    print(json.dumps({k: report[k] for k in ("passed", "total", "matched", "profile_hash")}), flush=True)
    return 0 if report["passed"] else 1
