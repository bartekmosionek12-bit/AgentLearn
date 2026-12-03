"""Offline CAI Asset projection through the existing Terraform graph mapper."""

import hashlib
import json
import re

import yaml

from adr.catalog import ROOT
from adr.models import Project
from adr.terraform import import_terraform, unique
from adr.otel import import_otel, redact

TYPES = {
    "run.googleapis.com/Service": "google_cloud_run_v2_service",
    "iam.googleapis.com/ServiceAccount": "google_service_account",
    "storage.googleapis.com/Bucket": "google_storage_bucket",
    "firestore.googleapis.com/Database": "google_firestore_database",
    "secretmanager.googleapis.com/Secret": "google_secret_manager_secret",
    "compute.googleapis.com/Network": "google_compute_network",
    "compute.googleapis.com/Subnetwork": "google_compute_subnetwork",
    "compute.googleapis.com/Firewall": "google_compute_firewall",
    "vpcaccess.googleapis.com/Connector": "google_vpc_access_connector",
}


def education():
    return yaml.safe_load((ROOT / "content/cai.yaml").read_text(encoding="utf-8"))


def document(text):
    if not isinstance(text, str) or len(text.encode()) > 1024 * 1024:
        raise ValueError("CAI limit 1 MiB")

    def reject(_):
        raise ValueError("Non-finite number")

    def decode(s):
        return json.loads(s, object_pairs_hook=unique, parse_constant=reject)

    try:
        value = decode(text)
    except json.JSONDecodeError:
        value = [decode(line) for line in text.splitlines() if line.strip()]
    if isinstance(value, dict):
        if value.get("nextPageToken"):
            raise ValueError("Incomplete paginated export")
        value = value.get("assets", value.get("results", [value]))
    if not isinstance(value, list) or not 1 <= len(value) <= 200:
        raise ValueError("Expected 1–200 assets")
    return value


def import_cai(text, code=None, bindings=None):
    records, bindings = document(text), bindings or {}
    known = {n.tf_address for n in code.nodes if n.tf_address} if code else set()
    if (
        not isinstance(bindings, dict)
        or len(bindings) > 200
        or not all(
            isinstance(k, str) and isinstance(v, str) and v in known for k, v in bindings.items()
        )
    ):
        raise ValueError("Bindings must reference existing Terraform resource addresses")
    if len(set(bindings.values())) != len(bindings):
        raise ValueError("Ambiguous binding")
    merged = {}
    for asset in records:
        name, typ = asset.get("name"), asset.get("assetType")
        if (
            not isinstance(name, str)
            or not name.startswith("//")
            or len(name) > 500
            or not isinstance(typ, str)
            or len(typ) > 160
        ):
            raise ValueError("Invalid asset identity")
        if name in merged:
            old = merged[name]
            if old["assetType"] != typ or any(
                k in old and old[k] != asset[k] for k in ("resource", "iamPolicy") if k in asset
            ):
                raise ValueError("Conflicting duplicate asset")
            old.update(asset)
        else:
            merged[name] = dict(asset)
    if not bindings.keys() <= merged.keys():
        raise ValueError("Binding references absent asset")
    resources, address_names, warnings, unmapped, uncertain = [], {}, [], [], []
    for name, asset in merged.items():
        typ = TYPES.get(asset["assetType"])
        d = asset.get("resource", {}).get("data")
        if not typ or not isinstance(d, dict):
            unmapped.append(name)
            warnings.append("Brak obsługi typu lub resource.data: " + name)
            continue
        address = bindings.get(name, typ + ".cai_" + hashlib.sha256(name.encode()).hexdigest()[:16])
        if address in bindings.values() and not re.search(r"(?:^|\.)" + typ + r"\.", address):
            raise ValueError("Binding resource type mismatch")
        address_names[address] = name
        labels = d.get("labels", d.get("metadata", {}).get("labels", {})) or {}
        v = {
            "name": name.rsplit("/", 1)[-1],
            "id": name.removeprefix("//" + name[2:].split("/")[0] + "/"),
            "labels": {
                k: labels[k]
                for k in ("agent_role", "tool_class", "sensitivity", "mcp_server")
                if k in labels
            },
        }
        if typ == "google_service_account":
            v["email"] = d.get("email", name.rsplit("/", 1)[-1])
        elif typ == "google_secret_manager_secret":
            v["secret_id"] = v["id"]
        elif typ in {
            "google_compute_subnetwork",
            "google_vpc_access_connector",
            "google_compute_firewall",
        }:
            v["network"] = d.get("network")
        if typ == "google_compute_firewall":
            for src, dst in [
                ("direction", "direction"),
                ("disabled", "disabled"),
                ("sourceRanges", "source_ranges"),
                ("allowed", "allow"),
                ("denied", "deny"),
                ("targetTags", "target_tags"),
                ("targetServiceAccounts", "target_service_accounts"),
                ("sourceTags", "source_tags"),
                ("sourceServiceAccounts", "source_service_accounts"),
            ]:
                if src in d:
                    v[dst] = d[src]
        if typ == "google_cloud_run_v2_service":
            version = asset["resource"].get("version", "")
            if version == "v1":
                t = d.get("spec", {}).get("template", {})
                spec, ann = t.get("spec", {}), t.get("metadata", {}).get("annotations", {})
                ingress = (
                    d.get("metadata", {}).get("annotations", {}).get("run.googleapis.com/ingress")
                )
                v["ingress"] = {
                    "all": "INGRESS_TRAFFIC_ALL",
                    "internal": "INGRESS_TRAFFIC_INTERNAL_ONLY",
                    "internal-and-cloud-load-balancing": "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER",
                }.get(ingress)
                vpc = {
                    "connector": ann.get("run.googleapis.com/vpc-access-connector"),
                    "egress": {
                        "all-traffic": "ALL_TRAFFIC",
                        "private-ranges-only": "PRIVATE_RANGES_ONLY",
                    }.get(ann.get("run.googleapis.com/vpc-access-egress")),
                }
                template = {"service_account": spec.get("serviceAccountName")}
                if any(vpc.values()):
                    template["vpc_access"] = vpc
            elif version == "v2":
                t = d.get("template", {})
                v["ingress"] = d.get("ingress")
                template = {"service_account": t.get("serviceAccount")}
                if t.get("vpcAccess"):
                    access = t["vpcAccess"]
                    template["vpc_access"] = {
                        "connector": access.get("connector"),
                        "egress": access.get("egress"),
                        "network_interfaces": [
                            {"network": x.get("network")}
                            for x in access.get("networkInterfaces", [])
                        ],
                    }
            else:
                unmapped.append(name)
                warnings.append("Nieobsługiwana wersja Cloud Run: " + name)
                continue
            # Do not import environment values, payloads, images or arbitrary configuration.
            v["template"] = template
            uncertain.append(address)  # absent egress is not evidence of reachability in CAI
            warnings.append(
                "Cloud Run: referencje sekretów i niejawne wartości domyślne wymagają przeglądu: "
                + name
            )
        if d.get("selfLink"):
            v["self_link"] = d["selfLink"]
        resources.append({"address": address, "type": typ, "values": v, "mode": "managed"})
        policy = asset.get("iamPolicy", {})
        iam_target = {
            "google_storage_bucket": ("google_storage_bucket_iam_binding", "bucket", v["name"]),
            "google_secret_manager_secret": (
                "google_secret_manager_secret_iam_binding",
                "secret_id",
                v["id"],
            ),
            "google_cloud_run_v2_service": (
                "google_cloud_run_v2_service_iam_binding",
                "name",
                v["name"],
            ),
        }.get(typ)
        for i, binding in enumerate(policy.get("bindings", [])):
            if not iam_target or binding.get("condition"):
                warnings.append(
                    "IAM poza zakresem lub warunkowy — nie wywnioskowano efektywnych uprawnień: "
                    + name
                )
                continue
            it, field, target = iam_target
            ia = it + ".cai_" + hashlib.sha256(name.encode()).hexdigest()[:12] + "_" + str(i)
            address_names[ia] = name
            resources.append(
                {
                    "address": ia,
                    "type": it,
                    "mode": "managed",
                    "values": {
                        field: target,
                        "role": binding.get("role"),
                        "members": binding.get("members", []),
                    },
                }
            )
    # Resolve canonical CAI references to the mapper's exact aliases, never basename-match.
    aliases = {}
    for r in resources:
        name = address_names[r["address"]]
        for alias in (
            name,
            name.removeprefix("//" + name[2:].split("/")[0] + "/"),
            r["values"].get("self_link"),
        ):
            if alias:
                aliases.setdefault(alias, set()).add(r["address"])
    for r in resources:
        for container, key in [
            (r["values"], "network"),
            (r["values"].get("template", {}).get("vpc_access", {}), "connector"),
        ]:
            candidates = aliases.get(container.get(key), set())
            if len(candidates) == 1:
                container[key] = next(iter(candidates))
    snapshot = {
        "format_version": "1.0",
        "planned_values": {"root_module": {"resources": resources}},
        "resource_changes": [
            {"address": a, "change": {"after_unknown": {"_cai_defaults": True}}} for a in uncertain
        ],
    }
    result = import_terraform(json.dumps(snapshot))
    value = result["project"]
    node_resources = {
        n["id"]: address_names[n["tf_address"]]
        for n in value["nodes"]
        if n["tf_address"] in address_names
    }
    for item in [*value["nodes"], *value["edges"]]:
        item["provenance"] = "cai"
        if item.get("tf_address") not in bindings.values():
            item["tf_address"] = None
        if "tf_addresses" in item:
            item["tf_addresses"] = [a for a in item["tf_addresses"] if a in bindings.values()]
    digest = hashlib.sha256(text.encode()).hexdigest()
    value.update(
        id="cai-" + digest[:12],
        name="Cloud Asset Inventory / stan",
        education={k: education()[k] for k in ("description", "sources", "review_status")},
    )
    mapped = sorted({address_names[a] for a in result["report"]["mapped"] if a in address_names})
    unmapped = sorted(
        set(unmapped)
        | {address_names[a] for a in result["report"]["unmapped"] if a in address_names}
    )
    metadata = {
        "source": "cai",
        "kind": "state",
        "sha256": digest,
        "mapped": mapped,
        "unmapped": unmapped,
        "warnings": (
            warnings
            + ["Ograniczenia wspólnego mapowania: " + x for x in result["report"]["warnings"]]
        )[:500],
    }
    value["import_metadata"] = metadata
    state = Project.model_validate(value)
    return {
        "project": state.model_dump(mode="json"),
        "report": metadata,
        "node_resources": node_resources,
        "education": education(),
    }


def compare(code, text, bindings=None, trace=None):
    imported = import_cai(text, code, bindings)
    state = Project.model_validate(imported["project"])
    cn, sn = {n.id: n for n in code.nodes}, {n.id: n for n in state.nodes}
    findings = []

    def add(kind, nodes=(), edges=(), detail=""):
        findings.append(
            {"kind": kind, "nodes": list(nodes), "edges": list(edges), "detail": detail}
        )

    for key in sorted(cn.keys() | sn.keys()):
        if key not in cn:
            add(
                "state_only",
                [key],
                detail="W stanie, nie w kodzie — kandydat dryfu; sprawdź kompletność mapowania i eksportów.",
            )
        elif key not in sn:
            add(
                "code_only",
                [key],
                detail="W kodzie, nie w stanie — możliwe niewdrożenie lub niepełny eksport/mapowanie.",
            )
        elif cn[key].attributes != sn[key].attributes:
            fields = sorted(
                k
                for k in cn[key].attributes.model_dump()
                if cn[key].attributes.model_dump()[k] != sn[key].attributes.model_dump().get(k)
            )
            add("configuration_changed", [key], detail="Różne pola projekcji: " + ", ".join(fields))

    def triple(e):
        return (e.type, e.source, e.target)

    ce, se = {triple(e): e for e in code.edges}, {triple(e): e for e in state.edges}
    edges = dict(ce)
    for key, e in se.items():
        if key not in edges:
            edges[key] = e
    for key in sorted(ce.keys() | se.keys()):
        e = edges[key]
        if key not in ce:
            add("state_relation_only", [e.source, e.target], [e.id])
        elif key not in se:
            add("code_relation_only", [e.source, e.target], [e.id])
        elif set(ce[key].iam_roles) != set(se[key].iam_roles):
            add(
                "iam_changed",
                [e.source, e.target],
                [e.id],
                "Inny zestaw ról w ograniczonym modelu IAM.",
            )
    union = code.model_dump(mode="json")
    union["nodes"] = [n.model_dump(mode="json") for n in {**sn, **cn}.values()]
    union["edges"] = [e.model_dump(mode="json") for e in edges.values()]
    # Code remains authoritative for node references; duplicated runs_on from state is a difference, not a second host.
    hosts = set()
    filtered = []
    for e in union["edges"]:
        if e["type"] == "runs_on":
            if e["source"] in hosts:
                continue
            hosts.add(e["source"])
        filtered.append(e)
    union["edges"] = filtered
    graph = Project.model_validate(union)
    visual_nodes = [
        {
            "id": n.id,
            "label": n.label,
            "type": n.type,
            "provenance": n.provenance,
            "layers": [
                x for x, present in [("code", n.id in cn), ("state", n.id in sn)] if present
            ],
        }
        for n in graph.nodes
    ]
    visual_edges = [
        {
            "id": e.id,
            "source": e.source,
            "target": e.target,
            "type": e.type,
            "provenance": e.provenance,
            "layers": [
                x
                for x, present in [("code", triple(e) in ce), ("state", triple(e) in se)]
                if present
            ],
        }
        for e in edges.values()
    ]
    observed = None
    if trace:
        observed = import_otel(trace, graph, "none")
        by_id = {n["id"]: n for n in visual_nodes}
        for span in observed["spans"]:
            for key in span["nodes"]:
                if "behavior" not in by_id[key]["layers"]:
                    by_id[key]["layers"].append("behavior")
            for e in visual_edges:
                if e["id"] in span["edges"] and "behavior" not in e["layers"]:
                    e["layers"].append("behavior")
        represented = set()
        for finding in observed["findings"]:
            if finding["kind"] not in {"unmapped", "undeclared_use"}:
                continue
            span = next(s for s in observed["spans"] if s["key"] == finding["spans"][0])
            if span["key"] in represented:
                continue
            represented.add(span["key"])
            nid = "otel-" + hashlib.sha256(span["key"].encode()).hexdigest()[:20]
            visual_nodes.append(
                {
                    "id": nid,
                    "label": redact(span["name"]),
                    "type": "unmapped",
                    "provenance": "otel",
                    "layers": ["behavior"],
                }
            )
            add(
                "behavior_outside_model",
                [*span["nodes"], nid],
                detail="Span wskazuje element lub relację poza kodem i stanem; możliwy brak adnotacji/instrumentacji.",
            )
            if span["source"]:
                visual_edges.append(
                    {
                        "id": "edge-" + nid,
                        "source": span["source"],
                        "target": nid,
                        "type": "observed attempt",
                        "provenance": "otel",
                        "layers": ["behavior"],
                    }
                )
    if len(visual_nodes) > 100 or len(visual_edges) > 300:
        raise ValueError("Combined graph exceeds 100 nodes / 300 edges")
    return {
        "state": imported,
        "nodes": visual_nodes,
        "edges": visual_edges,
        "findings": findings,
        "otel": observed,
        "education": education(),
        "bindings_count": len(bindings or {}),
    }
