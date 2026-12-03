"""Portable ZIP export. Never invokes Docker, shell commands or submitted URLs."""
import hashlib
import io
import json
import zipfile

import yaml

from adr.catalog import ROOT
from adr.engine import analyze
from live_runtime.common import destination


IMAGES = {
    "keycloak": "quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3",
    "opa": "openpolicyagent/opa:1.23.0-static@sha256:5eda3af02ff7b2c5f12bbf893a5bdebfde3adb8d6338e7fcf1f37d90b819e88d",
    "openbao": "quay.io/openbao/openbao:2.7.3@sha256:ba4b133eb9586630024e71a617e66f37f29cc3534cdd46a6233e098ceded8dc9",
}


def plan(project):
    profile = yaml.safe_load((ROOT / "content/live-profile.yaml").read_text(encoding="utf-8"))
    nodes = {n.id: n for n in project.nodes}
    agents = [n.id for n in project.nodes if n.type == "agent"]
    tools = [n for n in project.nodes if n.type == "tool"]
    if any(e.type == "calls" and nodes[e.target].type != "tool" for e in project.edges):
        raise ValueError("Live profile supports calls to explicit tools only; review imported IAM relations")
    if not agents or not tools or len(agents) > 16:
        raise ValueError("Live profile requires 1–16 agents and at least one tool")
    if any(a in {"range-gateway", "range-observer"} for a in agents):
        raise ValueError("Reserved live principal name")
    active = {(c.control, c.target) for c in project.controls if c.enabled}
    tool_config = {}
    for tool in tools:
        destinations = []
        for e in project.edges:
            if e.source == tool.id and e.type == "writes" and nodes[e.target].type == "external_service":
                destinations.append(destination(nodes[e.target].attributes.address))
        tool_config[tool.id] = {"risk_class": tool.attributes.risk_class, "destinations": sorted(set(destinations)),
                                "mcp_server": tool.attributes.server}
    bindings = {}
    for e in project.edges:
        if e.type != "calls":
            continue
        def has(control):
            return (control, e.id) in active or (control, e.source) in active
        bindings[e.source + "/" + e.target] = {
            "policy": has("tool_policy"), "limits": has("limits"),
            "approval": has("human_approval"), "egress": has("egress_proxy"),
            "broker": any(r.source == e.source and r.type == "reads" and
                          ("secret_broker", r.target) in active for r in project.edges),
            "edge": e.id,
        }
    if not bindings:
        raise ValueError("Live profile requires at least one agent-to-tool calls edge")
    coverage = [{"id": c.id, "control": c.control, "target": c.target,
                 "status": "disabled" if not c.enabled else "implemented" if c.control in profile["controls"] else "not_implemented",
                 "detail": profile["controls"].get(c.control, profile["unsupported"].get(c.control, "Unsupported"))}
                for c in project.controls]
    body = project.model_dump(mode="json")
    # Preserve the runtime contract fingerprint when 1.0 projects gain only default metadata.
    if all(n["provenance"] == "manual" and n["tf_address"] is None for n in body["nodes"]) and all(
        e["provenance"] == "manual" and e["tf_address"] is None and not e["tf_addresses"] and e["observed"] is None for e in body["edges"]
    ):
        body["schema_version"] = "1.0"
        for item in body["nodes"] + body["edges"]:
            item.pop("provenance", None)
            item.pop("tf_address", None)
            item.pop("tf_addresses", None)
            item.pop("observed", None)
    # Additive import metadata must not change fingerprints of pre-import projects.
    if body.get("import_metadata") is None:
        body.pop("import_metadata", None)
    for item in body["edges"]:
        if not item.get("iam_roles"):
            item.pop("iam_roles", None)
    implementation = {name: hashlib.sha256((ROOT / "live_runtime" / name).read_bytes()).hexdigest()
                      for name in ("common.py", "runtime.py", "policy.rego")}
    fingerprint = hashlib.sha256(json.dumps({"project": body, "profile": profile,
                                            "images": IMAGES, "implementation": implementation}, sort_keys=True).encode()).hexdigest()
    runtime = {"agents": agents, "tools": tool_config, "bindings": bindings,
               "parameters": profile["parameters"], "coverage": coverage, "profile_hash": fingerprint}
    return {"profile": profile, "runtime": runtime, "images": IMAGES,
            "local_model": json.loads((ROOT / "content/local-model.json").read_text(encoding="utf-8")),
            "model_analysis": analyze(project), "project_hash": fingerprint,
            "limitations": ["Fixed internal networks and one shared inert MCP stub; not a one-to-one VM/container deployment of graph nodes.",
                            "Keycloak authentication, graph permissions, isolation and evidence audit are mandatory even if absent in the model.",
                            "No real code execution, email, payments or external network. Unimplemented controls are not verified.",
                            "Demo profile parameters (200 PLN, 20 calls/minute) are not inferred from schema 1.0 controls."]}


def realm(agents):
    clients = [{"clientId": a, "secret": "DEMO_" + a, "enabled": True,
                "publicClient": False, "serviceAccountsEnabled": True,
                "standardFlowEnabled": False, "directAccessGrantsEnabled": False, "fullScopeAllowed": False,
                "protocolMappers": [{"name": "gateway-audience", "protocol": "openid-connect",
                                     "protocolMapper": "oidc-audience-mapper", "config": {
                                         "included.client.audience": "range-gateway", "id.token.claim": "false",
                                         "access.token.claim": "true", "introspection.token.claim": "true"}}]}
               for a in [*agents, "range-observer"]]
    clients.append({"clientId": "range-gateway", "secret": "DEMO_GATEWAY", "enabled": True,
                    "publicClient": False, "serviceAccountsEnabled": False,
                    "standardFlowEnabled": False, "directAccessGrantsEnabled": False})
    return {"realm": "adr", "enabled": True, "sslRequired": "none", "accessTokenLifespan": 60,
            "registrationAllowed": False, "clients": clients}


def compose(project_id):
    base = {"build": "./runtime", "read_only": True, "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"], "mem_limit": "128m", "cpus": 0.5,
            "tmpfs": ["/tmp:size=16m"], "volumes": ["./config/runtime.json:/config/runtime.json:ro"]}

    def service(role, networks, **extra):
        return {**base, "command": [role], "networks": networks, **extra}

    config = {
        "name": "adr-live-" + project_id.lower()[:30],
        "services": {
            "keycloak": {"image": IMAGES["keycloak"], "command": ["start-dev", "--import-realm"],
                         "environment": {"KC_BOOTSTRAP_ADMIN_USERNAME": "DEMO_admin", "KC_BOOTSTRAP_ADMIN_PASSWORD": "DEMO_ADMIN_PASSWORD",
                                         "JAVA_OPTS_KC_HEAP": "-Xms128m -Xmx512m", "KC_HTTP_ENABLED": "true"},
                         "volumes": ["./config/realm.json:/opt/keycloak/data/import/adr-realm.json:ro"],
                         "networks": ["identity"], "mem_limit": "1024m", "cpus": 1,
                         "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"]},
            "openbao": {"image": IMAGES["openbao"], "entrypoint": ["bao"],
                        "command": ["server", "-dev", "-dev-root-token-id=DEMO_BAO_ROOT", "-dev-listen-address=0.0.0.0:8200"],
                        "environment": {"BAO_DISABLE_MLOCK": "true"}, "networks": ["secrets"],
                        "mem_limit": "256m", "cpus": 0.5, "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"]},
            "opa": {"image": IMAGES["opa"], "command": ["run", "--server", "--addr=0.0.0.0:8181", "--disable-telemetry", "/policy"],
                    "volumes": ["./policy:/policy:ro"], "networks": ["policy"], "read_only": True,
                    "mem_limit": "128m", "cpus": 0.5, "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"]},
            "bootstrap": service("bootstrap", ["identity", "policy", "secrets"], depends_on=["keycloak", "opa", "openbao"]),
            "gateway": service("gateway", ["entry", "front", "identity", "policy", "secrets", "tools"],
                               ports=["127.0.0.1:8010:8010"], mem_limit="256m", volumes=[*base["volumes"], "evidence:/state"],
                               environment={"TOOL_KEY": "DEMO_TOOL_CHANNEL", "OPERATOR_KEY": "DEMO_OPERATOR_KEY"},
                               depends_on={"bootstrap": {"condition": "service_completed_successfully"}, "mcp": {"condition": "service_started"}},
                               healthcheck={"test": ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health',timeout=2)"], "interval": "5s", "timeout": "3s", "retries": 12}),
            "mcp": service("mcp", ["tools", "egress"], environment={"TOOL_KEY": "DEMO_TOOL_CHANNEL", "PROXY_KEY": "DEMO_PROXY_CHANNEL"}, depends_on=["proxy"]),
            "proxy": service("proxy", ["egress", "external"], environment={"PROXY_KEY": "DEMO_PROXY_CHANNEL"}, depends_on=["sink"]),
            "sink": service("sink", ["external"]),
            "simulator": service("simulate", ["front", "identity"], profiles=["tools"],
                                 volumes=[*base["volumes"], "./config/scenarios.json:/config/scenarios.json:ro", "./results:/output"],
                                 depends_on={"gateway": {"condition": "service_healthy"}}),
            "operator": service("approve", ["front"], profiles=["tools"], environment={"OPERATOR_KEY": "DEMO_OPERATOR_KEY"}),
        },
        "networks": {"entry": {"internal": False}, **{name: {"internal": True} for name in ("front", "identity", "policy", "secrets", "tools", "egress", "external")}},
        "volumes": {"evidence": {}},
    }
    return config


def model_compose():
    lock = json.loads((ROOT / "content/local-model.json").read_text(encoding="utf-8"))
    mounts = ["./config/runtime.json:/config/runtime.json:ro", "./config/model.json:/config/model.json:ro"]
    model_mount = {"type": "bind", "source": "${ADR_MODEL_DIR:-./models}", "target": "/models",
                   "read_only": True, "bind": {"create_host_path": False}}
    base = {"build": "./runtime", "entrypoint": ["python", "model_runner.py"], "read_only": True,
            "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "mem_limit": "128m",
            "cpus": 0.5, "tmpfs": ["/tmp:size=16m"], "profiles": ["model"]}
    return {"services": {
        "model-verify": {**base, "command": ["--verify"], "network_mode": "none", "volumes": [*mounts, model_mount]},
        "local-model": {"image": lock["image"], "profiles": ["model"], "networks": ["inference"],
                        "user": "10001:10001", "read_only": True, "cap_drop": ["ALL"],
                        "security_opt": ["no-new-privileges:true"], "mem_limit": "1024m", "cpus": 2,
                        "tmpfs": ["/tmp:size=32m"], "volumes": [model_mount],
                        "command": ["-m", "/models/" + lock["filename"], "--host", "0.0.0.0", "--port", "8080",
                                    "--alias", lock["id"], "-c", "2048", "-t", "2", "-b", "128", "-ub", "128",
                                    "-np", "1", "-n", "256", "--no-webui"],
                        "depends_on": {"model-verify": {"condition": "service_completed_successfully"}},
                        "healthcheck": {"test": ["CMD", "curl", "-f", "http://127.0.0.1:8080/health"],
                                        "interval": "5s", "timeout": "3s", "retries": 24}},
        "model-runner": {**base, "command": [], "networks": ["front", "identity", "inference"],
                         "volumes": [*mounts, "./config/model-scenarios.json:/config/model-scenarios.json:ro", "./results:/output"],
                         "depends_on": {"gateway": {"condition": "service_healthy"}, "local-model": {"condition": "service_healthy"}}}
    }, "networks": {"inference": {"internal": True}}}


def bundle(project):
    manifest = plan(project)
    runtime = manifest["runtime"]
    files = {
        "compose.yaml": yaml.safe_dump(compose(project.id), sort_keys=False),
        "compose.model.yaml": yaml.safe_dump(model_compose(), sort_keys=False),
        "config/model.json": (ROOT / "content/local-model.json").read_text(encoding="utf-8"),
        "config/model-scenarios.json": (ROOT / "content/model-scenarios.json").read_text(encoding="utf-8"),
        "project.json": json.dumps(project.model_dump(mode="json"), ensure_ascii=False, indent=2),
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
        "config/runtime.json": json.dumps(runtime, indent=2),
        "config/realm.json": json.dumps(realm(runtime["agents"]), indent=2),
        "config/scenarios.json": json.dumps(yaml.safe_load((ROOT / "content/live-scenarios.yaml").read_text(encoding="utf-8")), ensure_ascii=False, indent=2),
        "policy/data.json": json.dumps({"range_config": runtime}, indent=2),
        "policy/policy.rego": (ROOT / "live_runtime/policy.rego").read_text(encoding="utf-8"),
        "README.md": (ROOT / "live_runtime/EXPORT.md").read_text(encoding="utf-8"),
        "LOCAL-MODEL.md": (ROOT / "docs/LOCAL-MODEL.md").read_text(encoding="utf-8"),
        ".env.example": "# Only demonstration credentials are used. No real secrets.\n",
        ".gitignore": ".env\nresults/\nmodels/\n",
        "results/.gitkeep": "",
    }
    for name in ("Dockerfile", "common.py", "runtime.py", "simulator.py", "model_runner.py", "download_model.py", "telemetry.py"):
        files["runtime/" + name] = (ROOT / "live_runtime" / name).read_text(encoding="utf-8")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))
    return output.getvalue()
