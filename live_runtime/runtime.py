"""Isolated training runtime. Only local fixed peers; no user-supplied upstream URLs."""
import hashlib
import hmac
import html
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from common import canonical, digest, normalize, parse

CONFIG = json.loads(Path(os.environ.get("RANGE_CONFIG", "/config/runtime.json")).read_text())
ROLE = sys.argv[1] if len(sys.argv) > 1 else "gateway"
KEYCLOAK = "http://keycloak:8080/realms/adr/protocol/openid-connect"
BAO = "http://openbao:8200/v1"


class Failure(Exception):
    def __init__(self, status, reason):
        self.status, self.reason = status, reason


def call(url, body=None, headers=None, method=None):
    data = canonical(body) if body is not None and not isinstance(body, bytes) else body
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})}, method=method)
    with urllib.request.urlopen(req, timeout=5) as response:
        raw = response.read(262144)
        return json.loads(raw) if raw else {}


def token(actor):
    return call(KEYCLOAK + "/token", urllib.parse.urlencode({
        "grant_type": "client_credentials", "client_id": actor,
        "client_secret": "DEMO_" + actor}).encode(),
        {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]


def identity(bearer):
    if not bearer.startswith("Bearer ") or len(bearer) > 8192:
        raise Failure(401, "valid_identity_required")
    result = call(KEYCLOAK + "/token/introspect", urllib.parse.urlencode({
        "client_id": "range-gateway", "client_secret": "DEMO_GATEWAY",
        "token": bearer[7:]}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    actor = result.get("client_id") or result.get("azp")
    if not result.get("active") or actor not in [*CONFIG["agents"], "range-observer"]:
        raise Failure(401, "invalid_identity")
    return actor


def state():
    conn = sqlite3.connect("/state/evidence.sqlite3")
    conn.execute("CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS approvals (hash TEXT PRIMARY KEY, expires REAL NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS rates (actor TEXT PRIMARY KEY, window INTEGER, count INTEGER)")
    return conn


def record(receipt):
    # Store evidence only; no bearer tokens, credentials or raw action content.
    with state() as conn:
        conn.execute("INSERT INTO audit(body) VALUES (?)", (json.dumps(receipt),))
        conn.execute("DELETE FROM audit WHERE seq <= (SELECT COALESCE(MAX(seq),0)-1000 FROM audit)")


def secret():
    result = call(BAO + "/auth/approle/login", {"role_id": "DEMO_BROKER_ROLE", "secret_id": "DEMO_BROKER_SECRET"})
    credentials = result["auth"]
    headers = {"X-Vault-Token": credentials["client_token"]}
    try:
        value = call(BAO + "/secret/data/service", headers=headers)["data"]["data"]["credential"]
        if not value.startswith("DEMO_") or credentials["lease_duration"] > 60:
            raise Failure(503, "unexpected_broker_contract")
        return value, credentials["lease_duration"]
    finally:
        call(BAO + "/auth/token/revoke-self", {}, headers)


def execute(raw, bearer):
    actor = identity(bearer)
    action = normalize(raw, actor, CONFIG)
    body, action_hash = canonical(action), digest(action)
    binding = CONFIG["bindings"].get(actor + "/" + action["tool"], {})
    with state() as conn:
        approval = conn.execute("SELECT expires FROM approvals WHERE hash=?", (action_hash,)).fetchone()
    approved = bool(approval and approval[0] > time.time())
    decision = call("http://opa:8181/v1/data/range/decision", {"input": {"action": action, "approved": approved}}).get("result")
    if not isinstance(decision, dict) or canonical(decision.get("action")) != body:
        raise Failure(503, "policy_contract_mismatch")
    receipt = {"actor": actor, "tool": action["tool"], "action_hash": action_hash,
               "policy_hash": digest(decision["action"]), "allowed": decision.get("allow") is True,
               "reasons": decision.get("reasons", []), "executed_hash": None, "profile_hash": CONFIG["profile_hash"]}
    if not receipt["allowed"]:
        record(receipt)
        return 403, receipt
    with state() as conn:
        # HTTPServer serializes execution; consumption and rate increments are transactional.
        if binding.get("approval"):
            count = conn.execute("DELETE FROM approvals WHERE hash=? AND expires>?", (action_hash, time.time())).rowcount
            if count != 1:
                raise Failure(403, "approval_expired_or_consumed")
        if binding.get("limits"):
            window = int(time.time() // 60)
            row = conn.execute("SELECT window,count FROM rates WHERE actor=?", (actor,)).fetchone()
            count = row[1] if row and row[0] == window else 0
            if count >= CONFIG["parameters"]["max_calls_per_minute"]:
                raise Failure(429, "rate_limit")
            conn.execute("INSERT OR REPLACE INTO rates VALUES (?,?,?)", (actor, window, count + 1))
    credential, ttl = secret() if binding.get("broker") else ("DEMO_SERVICE_CREDENTIAL", None)
    headers = {"X-Action-Hash": action_hash, "X-Channel-Signature": hmac.new(os.environ["TOOL_KEY"].encode(), body, hashlib.sha256).hexdigest(),
               "X-Demo-Credential": credential}
    try:
        result = call("http://mcp:8020/execute", body, headers)
    except urllib.error.HTTPError as exc:
        receipt.update(policy_allowed=True, allowed=False, reasons=["downstream_denied" if exc.code == 403 else "downstream_unavailable"])
        record(receipt)
        return 403 if exc.code == 403 else 503, receipt
    if result.get("executed_hash") != action_hash:
        raise Failure(503, "execution_contract_mismatch")
    receipt.update(executed_hash=result["executed_hash"], credential_source="openbao" if ttl else "demo-baseline",
                   credential_ttl=ttl, destination_checked=result.get("destination_checked", False), outcome="demo_executed")
    record(receipt)
    return 200, receipt


def downstream(raw, headers):
    action = parse(raw)
    # No normalization here. The exact gateway bytes must match the signature and canonical form.
    if canonical(action) != raw or headers.get("X-Action-Hash") != digest(action):
        raise Failure(400, "noncanonical_action")
    signature = hmac.new(os.environ["TOOL_KEY"].encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(headers.get("X-Channel-Signature", ""), signature):
        raise Failure(403, "invalid_channel")
    key = action["actor"] + "/" + action["tool"]
    if key not in CONFIG["bindings"]:
        raise Failure(403, "unknown_binding")
    checked = False
    if "destination" in action["arguments"]:
        proof = call("http://proxy:8030/forward", raw, {"X-Action-Hash": digest(action),
                     "X-Proxy-Key": os.environ["PROXY_KEY"], "X-Demo-Credential": headers.get("X-Demo-Credential", "")})
        checked = proof["destination_checked"]
    # All classes, including code_exec and destructive, are inert demonstrations.
    return {"executed_hash": digest(action), "destination_checked": checked}


def forward(raw, headers):
    if not hmac.compare_digest(headers.get("X-Proxy-Key", ""), os.environ["PROXY_KEY"]):
        raise Failure(403, "proxy_auth_required")
    action = parse(raw)
    if canonical(action) != raw or digest(action) != headers.get("X-Action-Hash"):
        raise Failure(400, "noncanonical_proxy_action")
    binding = CONFIG["bindings"].get(action["actor"] + "/" + action["tool"])
    if binding is None:
        raise Failure(403, "unknown_binding")
    if binding["egress"] and action["arguments"]["destination"] not in CONFIG["tools"][action["tool"]]["destinations"]:
        raise Failure(403, "destination_not_allowlisted")
    # Destination is a label, NEVER a connection target. Even disabled allowlists cannot reach Internet.
    result = call("http://sink:8040/receive", raw, {"X-Demo-Credential": headers.get("X-Demo-Credential", "")})
    if result.get("received_hash") != digest(action):
        raise Failure(503, "sink_contract_mismatch")
    return {"destination_checked": binding["egress"]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, status, value, content_type="application/json"):
        data = canonical(value) if content_type == "application/json" else value.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if ROLE == "gateway" and self.headers.get("Host") not in {"gateway:8010", "127.0.0.1:8010", "localhost:8010"}:
            return self.respond(400, {"error": "untrusted_host"})
        if self.path == "/health":
            return self.respond(200, {"status": "ok", "role": ROLE})
        if ROLE == "gateway" and self.path in {"/", "/report"}:
            with state() as conn:
                receipts = [json.loads(r[0]) for r in conn.execute("SELECT body FROM audit ORDER BY seq DESC LIMIT 1000")]
                receipts = [r for r in receipts if r.get("profile_hash") == CONFIG["profile_hash"]][:100]
            report = {"profile_hash": CONFIG["profile_hash"], "coverage": CONFIG["coverage"], "receipts": receipts,
                      "note": "Local demo evidence; hashes compare policy and execution, not a proof of complete security."}
            if self.path == "/report":
                return self.respond(200, report)
            rows = "".join("<tr>" + "".join(f"<td>{html.escape(str(r.get(k, '—')))}</td>" for k in ("tool", "allowed", "outcome", "reasons")) + "</tr>" for r in receipts[:20])
            coverage = "".join(f"<li><b>{html.escape(c['control'])}</b> → {html.escape(c['target'])}: {html.escape(c['status'])}</li>" for c in CONFIG["coverage"])
            return self.respond(200, '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>ADR — wykonanie</title><style>body{font:16px system-ui;margin:32px auto;max-width:1100px;padding:16px;color:#243247;background:#f3f7fa}section{background:white;padding:24px;margin:20px 0;border-radius:12px}td,th{padding:10px;text-align:left;border-bottom:1px solid #ddd}table{width:100%;overflow-wrap:anywhere}code{overflow-wrap:anywhere}</style><h1>Laboratorium wykonania</h1><p>Szkic — do weryfikacji · tylko lokalne atrapy</p><section><h2>Model a wdrożenie</h2><p>„implemented” oznacza mechanizm w tym profilu, nie pełne potwierdzenie obietnicy modelu. „not_implemented” pozostaje niezweryfikowane.</p><ul>' + coverage + '</ul></section><section><h2>Ostatnie decyzje</h2><p>Odśwież po uruchomieniu symulatora. Pełne hashe i dowody: <a href="/report">raport JSON</a>.</p><table><tr><th>Narzędzie</th><th>Zezwolono</th><th>Wynik</th><th>Powód</th></tr>' + rows + '</table></section></html>', "text/html; charset=utf-8")
        self.respond(404, {"error": "not_found"})

    def do_POST(self):
        try:
            self.connection.settimeout(10)
            if ROLE == "gateway" and self.headers.get("Host") not in {"gateway:8010", "127.0.0.1:8010", "localhost:8010"}:
                raise Failure(400, "untrusted_host")
            if self.headers.get("Transfer-Encoding") or not self.headers.get("Content-Length", "").isdigit():
                raise Failure(400, "content_length_required")
            size = int(self.headers["Content-Length"])
            if size > 16384:
                raise Failure(413, "request_too_large")
            if self.headers.get("Origin") and self.headers["Origin"] != "http://" + self.headers.get("Host", ""):
                raise Failure(403, "foreign_origin")
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise Failure(403, "cross_site")
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise Failure(400, "incomplete_body")
            if ROLE == "gateway" and self.path == "/act":
                status, value = execute(parse(raw), self.headers.get("Authorization", ""))
            elif ROLE == "gateway" and self.path == "/approve":
                if not hmac.compare_digest(self.headers.get("X-Operator-Key", ""), os.environ["OPERATOR_KEY"]):
                    raise Failure(403, "operator_required")
                value = parse(raw)
                if set(value) != {"action_hash"} or not re.fullmatch(r"[a-f0-9]{64}", value["action_hash"]):
                    raise Failure(400, "invalid_approval_hash")
                with state() as conn:
                    conn.execute("INSERT OR REPLACE INTO approvals VALUES (?,?)", (value["action_hash"], time.time()+60))
                status, value = 200, {"approved": True, "expires_in": 60}
            elif ROLE == "mcp" and self.path == "/execute":
                status, value = 200, downstream(raw, self.headers)
            elif ROLE == "proxy" and self.path == "/forward":
                status, value = 200, forward(raw, self.headers)
            elif ROLE == "sink" and self.path == "/receive":
                if self.headers.get("X-Demo-Credential") != "DEMO_SERVICE_CREDENTIAL":
                    raise Failure(403, "demo_credential_required")
                status, value = 200, {"received_hash": digest(parse(raw))}
            else:
                raise Failure(404, "not_found")
        except Failure as exc:
            status, value = exc.status, {"error": exc.reason}
        except (ValueError, KeyError, TypeError):
            status, value = 400, {"error": "invalid_or_ambiguous_action"}
        except urllib.error.HTTPError as exc:
            status, value = (403 if exc.code == 403 else 503), {"error": "upstream_denied" if exc.code == 403 else "dependency_unavailable"}
        except (OSError, TimeoutError):
            status, value = 503, {"error": "dependency_unavailable"}
        if ROLE == "gateway" and "error" in value:
            record({"allowed": False, "error": value["error"], "executed_hash": None, "profile_hash": CONFIG["profile_hash"]})
        self.respond(status, value)


def bootstrap():
    for _ in range(90):
        try:
            call(BAO + "/sys/health")
            call("http://opa:8181/health")
            token(CONFIG["agents"][0])
            break
        except (OSError, KeyError):
            time.sleep(2)
    else:
        raise RuntimeError("Dependencies not ready")
    root = {"X-Vault-Token": "DEMO_BAO_ROOT"}
    mounts = call(BAO + "/sys/auth", headers=root)
    if "approle/" not in mounts:
        call(BAO + "/sys/auth/approle", {"type": "approle"}, root)
    call(BAO + "/sys/policies/acl/broker", {"policy": 'path "secret/data/service" { capabilities = ["read"] }'}, root)
    call(BAO + "/secret/data/service", {"data": {"credential": "DEMO_SERVICE_CREDENTIAL"}}, root)
    call(BAO + "/auth/approle/role/broker", {"token_policies": ["broker"], "token_ttl": "60s", "token_max_ttl": "60s"}, root)
    call(BAO + "/auth/approle/role/broker/role-id", {"role_id": "DEMO_BROKER_ROLE"}, root)
    login = {"role_id": "DEMO_BROKER_ROLE", "secret_id": "DEMO_BROKER_SECRET"}
    try:
        auth = call(BAO + "/auth/approle/login", login)["auth"]
    except urllib.error.HTTPError as exc:
        if exc.code not in (400, 403):
            raise
        call(BAO + "/auth/approle/role/broker/custom-secret-id", {"secret_id": "DEMO_BROKER_SECRET"}, root)
        auth = call(BAO + "/auth/approle/login", login)["auth"]
    scoped = {"X-Vault-Token": auth["client_token"]}
    if auth["lease_duration"] > 60:
        raise RuntimeError("Broker token TTL exceeds contract")
    call(BAO + "/secret/data/service", headers=scoped)
    try:
        call(BAO + "/secret/data/not-permitted", headers=scoped)
    except urllib.error.HTTPError as exc:
        if exc.code != 403:
            raise
    else:
        raise RuntimeError("Broker scope not enforced")
    call(BAO + "/auth/token/revoke-self", {}, scoped)
    try:
        call(BAO + "/secret/data/service", headers=scoped)
    except urllib.error.HTTPError as exc:
        if exc.code != 403:
            raise
    else:
        raise RuntimeError("Broker revocation not enforced")
    print("OpenBao verification: scope denied outside service path, TTL <= 60s, revoke effective")
    print("Demo realm and scoped OpenBao broker ready")


if __name__ == "__main__":
    if ROLE == "bootstrap":
        bootstrap()
    elif ROLE == "simulate":
        from simulator import main
        raise SystemExit(main(CONFIG))
    elif ROLE == "approve":
        print(json.dumps(call("http://gateway:8010/approve", {"action_hash": sys.argv[2]}, {"X-Operator-Key": os.environ["OPERATOR_KEY"]})))
    else:
        HTTPServer(("0.0.0.0", {"gateway": 8010, "mcp": 8020, "proxy": 8030, "sink": 8040}[ROLE]), Handler).serve_forever()
