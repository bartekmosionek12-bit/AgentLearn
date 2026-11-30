"""Bounded offline Terraform show JSON projection. Never invokes Terraform or GCP."""
import hashlib
import json
from pathlib import Path
import re

import yaml
from pydantic import Field

from adr.catalog import ROOT, catalog
from adr.io import UniqueLoader
from adr.models import Project, Strict

MAX_INPUT = 4 * 1024 * 1024


class Annotation(Strict):
    agent_role: str | None = Field(default=None, max_length=100)
    mcp_server: bool = False
    tool_class: str | None = None
    sensitivity: str | None = None
    service_account: str | None = None
    controls: list[str] = Field(default_factory=list, max_length=20)


class Link(Strict):
    source: str
    target: str
    relation: str
    trust: str | None = None
    input_kind: str | None = None


class Annotations(Strict):
    version: str = "1"
    resources: dict[str, Annotation] = Field(default_factory=dict, max_length=200)
    links: list[Link] = Field(default_factory=list, max_length=200)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON keys")
        result[key] = value
    return result


def parse(text, limit=MAX_INPUT):
    if len(text.encode("utf-8")) > limit:
        raise ValueError("Terraform JSON exceeds 4 MiB")
    def bad_constant(_):
        raise ValueError("Non-finite JSON number")
    try:
        data = json.loads(text, object_pairs_hook=unique, parse_constant=bad_constant)
        def depth(item, level=0):
            if level > 50:
                raise ValueError("JSON nesting exceeds 50")
            for value in item.values() if isinstance(item, dict) else item if isinstance(item, list) else []:
                depth(value, level + 1)
        depth(data)
        if not isinstance(data, dict):
            raise ValueError("Expected Terraform show JSON object")
        return data
    except (RecursionError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid Terraform JSON") from exc


def annotations(text):
    if not text:
        return Annotations()
    if len(text.encode("utf-8")) > 128 * 1024:
        raise ValueError("Annotations exceed 128 KiB")
    try:
        value = Annotations.model_validate(yaml.load(text, Loader=UniqueLoader))
        if value.version != "1":
            raise ValueError("Unsupported annotations version")
        return value
    except (yaml.YAMLError, RecursionError, TypeError) as exc:
        raise ValueError("Invalid annotations") from exc


def mask(value, hidden):
    if hidden is True:
        return None
    if isinstance(value, dict):
        return {k: mask(v, hidden.get(k, False) if isinstance(hidden, dict) else False)
                for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, hidden[i] if isinstance(hidden, list) and i < len(hidden) else False)
                for i, v in enumerate(value)]
    return value


def any_hidden(value):
    if isinstance(value, dict):
        return any(any_hidden(v) for v in value.values())
    if isinstance(value, list):
        return any(any_hidden(v) for v in value)
    return value is True


def block(value):
    if isinstance(value, list):
        return value[0] if value and isinstance(value[0], dict) else {}
    return value if isinstance(value, dict) else {}


def uid(value):
    return "tf-" + hashlib.sha256(value.encode()).hexdigest()[:20]


def import_terraform(text, annotation_text=""):
    data = parse(text)
    config = yaml.safe_load((ROOT / "content/terraform.yaml").read_text(encoding="utf-8"))
    ann = annotations(annotation_text)
    if not isinstance(data.get("format_version"), str) or not data["format_version"].startswith("1."):
        raise ValueError("Only Terraform show JSON format 1.x is supported")
    kind = "plan" if "planned_values" in data else "state"
    values = data.get("planned_values" if kind == "plan" else "values")
    if not isinstance(values, dict) or not isinstance(values.get("root_module"), dict):
        raise ValueError("Missing planned_values/root_module or values/root_module")
    resources, warnings, unmapped, mapped = {}, [], [], []
    changes = {c.get("address"): c.get("change", {}) for c in data.get("resource_changes", [])}

    def warn(address, message):
        item = f"{address}: {message}"
        if item not in warnings:
            warnings.append(item)

    def walk(module):
        for resource in module.get("resources", []):
            address, resource_type = resource.get("address"), resource.get("type")
            if not isinstance(address, str) or len(address) > 300 or not isinstance(resource_type, str):
                raise ValueError("Invalid Terraform resource identity")
            if address in resources:
                raise ValueError("Duplicate resource address")
            if len(resources) >= 200:
                raise ValueError("Import supports at most 200 resources; split the input")
            change = changes.get(address, {})
            raw = mask(resource.get("values") or {}, resource.get("sensitive_values", {}))
            raw = mask(mask(raw, change.get("after_sensitive", {})), change.get("after_unknown", {}))
            if any_hidden(change.get("after_unknown")):
                warn(address, "Plan zawiera wartości nieznane; nie są uznawane za zabezpieczenia.")
            resources[address] = {"type": resource_type, "values": raw or {},
                                  "mode": resource.get("mode", "managed"),
                                  "uncertain": any_hidden(change.get("after_unknown")) or
                                  any_hidden(change.get("after_sensitive")) or
                                  any_hidden(resource.get("sensitive_values"))}
            if change.get("actions") == ["delete"]:
                resources[address]["mode"] = "deleted"
        for child in module.get("child_modules", []):
            walk(child)
    walk(values["root_module"])
    for address in ann.resources:
        if address not in resources:
            raise ValueError("Annotation references a resource absent from the imported values")
    nodes, edges, controls, node_map, semantics = {}, {}, [], {}, {}

    def node(address, suffix, type_, attributes, label=None):
        key = uid(address + ":" + suffix)
        nodes[key] = {"id": key, "type": type_, "label": (label or address)[-160:],
                      "provenance": "tf_" + kind, "tf_address": address if address in resources else None,
                      "attributes": attributes}
        node_map.setdefault(address, {})[suffix] = key
        return key

    def edge(type_, source, target, role=None, provenance=None, **extra):
        if source == target:
            return
        key = uid(type_ + source + target)
        if key not in edges:
            edges[key] = {"id": key, "type": type_, "source": source, "target": target,
                          "provenance": provenance or "tf_" + kind, "tf_address": None, "tf_addresses": [],
                          "iam_roles": [], **extra}
        if provenance != "manual" and address in resources:
            if address not in edges[key]["tf_addresses"]:
                edges[key]["tf_addresses"].append(address)
            if edges[key]["tf_address"] is None or role:
                edges[key]["tf_address"] = address
        if role and role not in edges[key]["iam_roles"]:
            edges[key]["iam_roles"].append(role)

    internet = None
    external = None

    def world():
        nonlocal internet, external
        if internet is None:
            internet = node("internet", "zone", "network_zone",
                            {"classification": "internet", "default_traffic": "allow"}, "Internet")
            external = node("internet", "external", "external_service",
                            {"kind": "internet", "address": "https://example.invalid"}, "Wyjście internetowe")
        return internet, external

    for address, r in resources.items():
        v, t = r["values"], r["type"]
        if r["mode"] != "managed":
            unmapped.append(address)
            continue
        labels = v.get("labels") or {}
        settings = {k: labels[k] for k in ("agent_role", "tool_class", "sensitivity") if k in labels}
        if labels.get("mcp_server") == "true":
            settings["mcp_server"] = True
        if address in ann.resources:
            settings.update(ann.resources[address].model_dump(exclude_unset=True))
        semantics[address] = Annotation.model_validate(settings)
        label = v.get("name") or v.get("account_id") or v.get("secret_id") or address
        if t == "google_service_account":
            node(address, "identity", "identity", {"principal": v.get("email") or "DEMO_unresolved",
                 "roles": []}, label)
        elif t in {"google_storage_bucket", "google_firestore_database"}:
            node(address, "data", "data_store", {"kind": "files" if t.endswith("bucket") else "customer_db",
                 "sensitivity": settings.get("sensitivity", "internal")}, label)
            if "sensitivity" not in settings:
                warn(address, "Wrażliwość danych nieznana; domyślnie internal — uzupełnij adnotację.")
        elif t == "google_secret_manager_secret":
            node(address, "secret", "secret", {"storage": "vault", "lifetime": "static",
                 "demo_value": "DEMO_NOT_IMPORTED"}, label)
        elif t in {"google_compute_network", "google_compute_subnetwork", "google_vpc_access_connector"}:
            node(address, "zone", "network_zone", {"classification": "internal", "default_traffic": "deny"}, label)
            warn(address, "Strefa modelowa; default deny nie jest dowodem reguł sieci GCP.")
        elif t == "google_cloud_run_v2_service":
            zone = node(address, "zone", "network_zone", {"classification": "dmz" if v.get("ingress") == "INGRESS_TRAFFIC_ALL" else "internal", "default_traffic": "deny"}, str(label) + " / strefa")
            host = node(address, "compute", "compute_unit", {"kind": "container", "zone": zone,
                        "isolation": "container", "admin_access": []}, label)
            if settings.get("agent_role"):
                agent = node(address, "agent", "agent", {"role": settings["agent_role"], "autonomy": "autonomous",
                             "memory": "none", "model": "remote", "identity": None}, str(label) + " / agent")
                edge("runs_on", agent, host)
                warn(address, "Autonomia autonomous, pamięć none i model remote to jawne wartości startowe edytora.")
            if settings.get("mcp_server") or settings.get("tool_class"):
                mcp = node(address, "mcp", "mcp_server", {"authentication": "none", "origin": "own",
                           "version": None, "signed_manifest": False}, str(label) + " / MCP")
                edge("runs_on", mcp, host)
                warn(address, "Uwierzytelnienie, wersja i podpis MCP wymagają uzupełnienia; Cloud Run IAM nie dowodzi protokołu MCP.")
                if settings.get("tool_class"):
                    node(address, "tool", "tool", {"server": mcp, "risk_class": settings["tool_class"],
                         "data_scope": []}, str(label) + " / narzędzie")
        elif t == "google_compute_firewall" or re.fullmatch(r"google_.+_iam_(member|binding)", t):
            continue
        else:
            unmapped.append(address)
            continue
        mapped.append(address)

    def resolve(value, types):
        if not isinstance(value, str) or not value:
            return None
        candidates = []
        for address, r in resources.items():
            if r["type"] not in types or address not in node_map:
                continue
            v = r["values"]
            aliases = [address] + [v.get(k) for k in ("id", "name", "email", "account_id", "secret_id", "self_link")]
            if value in aliases:
                candidates.append(address)
        return candidates[0] if len(candidates) == 1 else None

    sa_type = {"google_service_account"}
    service_type = {"google_cloud_run_v2_service"}
    net_types = {"google_compute_network", "google_compute_subnetwork", "google_vpc_access_connector"}
    for address, r in resources.items():
        if r["type"] in net_types and address in node_map and r["values"].get("network"):
            parent = resolve(r["values"]["network"], {"google_compute_network"})
            if parent:
                edge("network_reachable", node_map[address]["zone"], node_map[parent]["zone"])
            else:
                warn(address, "Nie rozwiązano sieci nadrzędnej strefy.")
    consumers = {}
    for address, r in resources.items():
        if address not in node_map or r["type"] != "google_cloud_run_v2_service":
            continue
        v, ids = r["values"], node_map[address]
        template = block(v.get("template"))
        sa = resolve(semantics[address].service_account or template.get("service_account"), sa_type)
        if sa:
            identity = node_map[sa]["identity"]
            for part in ("compute", "agent", "mcp"):
                if part in ids:
                    edge("authenticates_via", ids[part], identity)
                    consumers.setdefault(identity, []).append(ids[part])
            if "agent" in ids:
                nodes[ids["agent"]]["attributes"]["identity"] = identity
        else:
            warn(address, "Nie rozwiązano konta usługi; brak domyślania tożsamości domyślnej.")
        ingress = v.get("ingress")
        if ingress == "INGRESS_TRAFFIC_ALL":
            edge("network_reachable", world()[0], ids["compute"])
            warn(address, "Ingress ALL oznacza publiczny endpoint sieciowy; anonimowy dostęp zależy osobno od IAM.")
        elif ingress not in {"INGRESS_TRAFFIC_INTERNAL_ONLY", "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"}:
            warn(address, "Ingress nieznany; nie zakładamy prywatności ani publicznego dostępu.")
        elif ingress == "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER":
            warn(address, "Ingress przez load balancer wymaga analizy LB poza zakresem importu.")
        vpc = block(template.get("vpc_access"))
        interfaces = vpc.get("network_interfaces") or []
        network = resolve(vpc.get("connector") or (interfaces[0].get("network") if interfaces else None), net_types)
        if network:
            edge("network_reachable", ids["compute"], node_map[network]["zone"])
        if (not vpc and not r["uncertain"]) or vpc.get("egress") == "PRIVATE_RANGES_ONLY":
            edge("network_reachable", ids["compute"], world()[1])
            if "agent" in ids:
                edge("writes", ids["agent"], world()[1])
            warn(address, "Wyjście internetowe modelowane jako możliwość bezpośredniego egress, nie dowód wysłania danych.")
        else:
            warn(address, "Egress przez VPC/nieznany: NAT, routing i firewall nie dowodzą dostępu do internetu.")
        # Only references are read; env.value and secret payloads never enter the graph.
        refs = []
        for container in template.get("containers") or []:
            for env in container.get("env") or []:
                ref = block(block(env.get("value_source")).get("secret_key_ref")).get("secret")
                if ref:
                    refs.append(ref)
        for volume in template.get("volumes") or []:
            ref = block(volume.get("secret")).get("secret")
            if ref:
                refs.append(ref)
        for ref in refs:
            secret = resolve(ref, {"google_secret_manager_secret"})
            if secret:
                for part in ("compute", "agent", "mcp"):
                    if part in ids:
                        edge("reads", ids[part], node_map[secret]["secret"])
            else:
                warn(address, "Nie rozwiązano odwołania do sekretu; wartość nie została importowana.")

    for address, r in resources.items():
        t, v = r["type"], r["values"]
        if r["mode"] != "managed":
            continue
        if re.fullmatch(r"google_.+_iam_(member|binding)", t):
            role = v.get("role")
            spec = config["roles"].get(role)
            if not spec or v.get("condition") or r["uncertain"]:
                unmapped.append(address)
                warn(address, "Nieznana rola lub warunkowy IAM: brak wnioskowania o efektywnych uprawnieniach.")
                continue
            if t.startswith("google_project_iam_"):
                targets = [a for a, item in resources.items() if v.get("project") and item["values"].get("project") == v["project"] and a in node_map and item["type"] in spec["types"]]
            else:
                target = None
                for field, types in (("bucket", {"google_storage_bucket"}), ("secret_id", {"google_secret_manager_secret"}),
                                     ("name", service_type), ("service", service_type), ("database", {"google_firestore_database"})):
                    target = resolve(v.get(field), types) or target
                targets = [target] if target else []
            targets = [a for a in targets if resources[a]["type"] in spec["types"]]
            members = v.get("members") or ([v["member"]] if v.get("member") else [])
            if not targets or not members:
                warn(address, "Nie rozwiązano celu IAM lub członka.")
                unmapped.append(address)
                continue
            mapped.append(address)
            for member in members:
                if member in {"allUsers", "allAuthenticatedUsers"} and role == "roles/run.invoker":
                    for target in targets:
                        ids = node_map[target]
                        if "agent" in ids:
                            client = node("public-client", "human", "human", {"role": "customer"}, "Klient usługi")
                            edge("receives_input_from", ids["agent"], client, trust="untrusted",
                                 input_kind="anonymous_client" if member == "allUsers" else "authenticated_user")
                    continue
                sa = resolve(member.removeprefix("serviceAccount:") if isinstance(member, str) and member.startswith("serviceAccount:") else None, sa_type)
                if not sa:
                    warn(address, "Członek IAM poza znanymi kontami usług; nie odwzorowano nadania.")
                    continue
                identity = node_map[sa]["identity"]
                attr = nodes[identity]["attributes"]
                attr["roles"] = sorted(set(attr["roles"] + [role]))
                for target in targets:
                    ids = node_map[target]
                    for relation in spec["relations"]:
                        endpoint = ids.get("data") if relation in {"reads", "writes"} else ids.get("tool") or ids.get("mcp") or ids.get("compute")
                        if relation == "reads" and role == "roles/secretmanager.secretAccessor":
                            endpoint = ids.get("secret")
                        if endpoint:
                            for subject in [identity, *consumers.get(identity, [])]:
                                edge(relation, subject, endpoint, role)
        elif t == "google_compute_firewall":
            network = resolve(v.get("network"), net_types)
            simple = (network and not v.get("disabled") and v.get("direction", "INGRESS") == "INGRESS"
                      and "0.0.0.0/0" in (v.get("source_ranges") or []) and v.get("allow")
                      and not any(v.get(k) for k in ("target_tags", "target_service_accounts", "source_tags", "source_service_accounts", "deny")))
            if simple:
                edge("network_reachable", world()[0], node_map[network]["zone"])
                mapped.append(address)
                warn(address, "Firewall: potencjalne wejście do strefy; porty/protokoły uproszczone, priorytety/deny/routing nierozstrzygnięte.")
            else:
                unmapped.append(address)
                warn(address, "Firewall z selektorami, deny lub innym kierunkiem wymaga przeglądu.")

    def endpoint(reference):
        if reference in node_map:
            address, part = reference, ""
        else:
            address, _, part = reference.rpartition("#")
        ids = node_map.get(address, {})
        if part:
            result = ids.get(part)
        else:
            result = next((ids[p] for p in ("agent", "tool", "mcp", "data", "secret", "identity", "compute", "zone") if p in ids), None)
        if not result:
            raise ValueError("Annotation endpoint cannot be resolved")
        return result
    for link in ann.links:
        extra = {"trust": link.trust, "input_kind": link.input_kind} if link.relation == "receives_input_from" else {}
        edge(link.relation, endpoint(link.source), endpoint(link.target), provenance="manual", **extra)
    for address, settings in semantics.items():
        for control in settings.controls:
            target = endpoint(address)
            if control not in catalog()["controls"] or nodes[target]["type"] not in catalog()["controls"][control]["targets"]:
                raise ValueError("Annotation control target is invalid")
            controls.append({"id": uid(control + target), "control": control, "target": target, "enabled": True})
            warn(address, "Kontrolka z adnotacji jest deklaracją operatora, nie wynikiem weryfikacji GCP.")
    metadata = {"source": "terraform", "kind": kind, "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "mapped": sorted(set(mapped)), "unmapped": sorted(set(unmapped)), "warnings": warnings}
    project = Project.model_validate({"id": "terraform-" + metadata["sha256"][:12], "name": "Terraform / " + kind,
              "education": {k: config[k] for k in ("description", "sources", "review_status")},
              "nodes": list(nodes.values()), "edges": list(edges.values()), "controls": controls,
              "import_metadata": metadata})
    return {"project": project.model_dump(mode="json"), "report": metadata,
            "education": {k: config[k] for k in ("description", "limitations", "sources", "review_status")}}


def read_file(path, limit=MAX_INPUT):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Input file exceeds size limit")
    return raw.decode("utf-8-sig")
