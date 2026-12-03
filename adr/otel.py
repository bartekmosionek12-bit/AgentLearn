"""Bounded OTLP/JSON file projection. No collector, execution, or raw persistence."""
import hashlib
import json
import re
from datetime import datetime, timezone

import yaml

from adr.catalog import ROOT, catalog
from adr.models import Project
from adr.terraform import parse

MAX_BYTES = 1024 * 1024
RELATIONS = {"calls", "reads", "writes", "delegates_to", "authenticates_via", "receives_input_from"}
SENSITIVE = re.compile(r"password|secret|authorization|cookie|api.?key|credential|private.?key|access.?token|refresh.?token|(?:^|[._-])token(?:$|[._-])", re.I)
PATTERNS = [
    re.compile(r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    re.compile(r"\bBearer\s+\S+", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"\b(?:sk-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?i)(?:token|password|secret|api[_-]?key)[\"']?\s*[:=]\s*[\"']?[^\s,;\"'}]+"),
    re.compile(r"\bTEST_SECRET_[A-Za-z0-9_-]+\b"),
]


def redact(value, key="", depth=0):
    if depth > 12:
        raise ValueError("Attributes nesting exceeds 12")
    if SENSITIVE.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {redact(str(k)): redact(v, str(k), depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, depth=depth + 1) for v in value]
    if isinstance(value, str):
        for pattern in PATTERNS:
            value = pattern.sub("[REDACTED]", value)
        return value
    return value


def any_value(value, depth=0):
    if depth > 12 or not isinstance(value, dict) or len(value) != 1:
        raise ValueError("Invalid AnyValue")
    kind, item = next(iter(value.items()))
    if kind in {"stringValue", "boolValue", "intValue", "doubleValue"}:
        if not isinstance(item, (str, bool, int, float)):
            raise ValueError("Invalid scalar")
        return item
    if kind == "arrayValue":
        return [any_value(v, depth + 1) for v in item.get("values", [])]
    if kind == "kvlistValue":
        return attributes(item.get("values", []), depth + 1)
    if kind == "bytesValue":
        return "[BINARY OMITTED]"
    raise ValueError("Unsupported AnyValue")


def attributes(items, depth=0):
    if not isinstance(items, list) or len(items) > 128:
        raise ValueError("At most 128 attributes per object")
    result = {}
    for row in items:
        key = row["key"]
        if not isinstance(key, str) or len(key) > 200 or key in result:
            raise ValueError("Invalid attribute key")
        result[key] = any_value(row["value"], depth)
    return result


def hex_id(value, length):
    if not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]{" + str(length) + "}", value) or int(value, 16) == 0:
        raise ValueError("Invalid trace/span identifier")
    return value.lower()


def timestamp(value):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,20}", str(value)):
        raise ValueError("Invalid timestamp")
    number = int(value)
    if not 0 < number <= 2**63 - 1:
        raise ValueError("Timestamp out of range")
    return number


def iso(ns):
    return datetime.fromtimestamp(ns / 1e9, timezone.utc).isoformat(timespec="microseconds")


def education():
    return yaml.safe_load((ROOT / "content/otel.yaml").read_text(encoding="utf-8"))


def import_otel(text, project, content_mode="redacted"):
    if content_mode not in {"redacted", "none"}:
        raise ValueError("Redaction cannot be disabled")
    data = parse(text, MAX_BYTES)
    if not isinstance(data.get("resourceSpans"), list):
        raise ValueError("Expected OTLP resourceSpans")
    nodes = {n.id: n for n in project.nodes}
    spans, index, findings = [], {}, []

    def finding(kind, keys, node_ids=(), edge_ids=(), rules=()):
        if len(findings) >= 1000:
            raise ValueError("At most 1000 findings; split the file")
        findings.append({"kind": kind, "spans": keys, "nodes": sorted(set(node_ids)),
                         "edges": sorted(set(edge_ids)), "rules": list(rules)})

    def resolve(value, types=None):
        if not isinstance(value, str):
            return None
        candidates = [n.id for n in project.nodes if (types is None or n.type in types)
                      and value in {n.id, n.label, n.tf_address}]
        return candidates[0] if len(candidates) == 1 else None

    for resource in data["resourceSpans"]:
        ra = attributes(resource.get("resource", {}).get("attributes", []))
        for scope in resource.get("scopeSpans", []):
            for raw in scope.get("spans", []):
                if len(spans) >= 500:
                    raise ValueError("At most 500 spans; split the file")
                a = {**ra, **attributes(raw.get("attributes", []))}
                trace, sid = hex_id(raw["traceId"], 32), hex_id(raw["spanId"], 16)
                parent = hex_id(raw["parentSpanId"], 16) if raw.get("parentSpanId") else None
                key = trace + ":" + sid
                if key in index:
                    raise ValueError("Duplicate span")
                start, end = timestamp(raw["startTimeUnixNano"]), timestamp(raw["endTimeUnixNano"])
                if start > end:
                    raise ValueError("Reversed timestamps")
                context = a.get("traceparent")
                if context:
                    match = re.fullmatch(r"00-([a-f0-9]{32})-([a-f0-9]{16})-([a-f0-9]{2})", str(context))
                    if not match or int(match[1], 16) == 0 or int(match[2], 16) == 0 or match[1] != trace or (parent and parent != match[2]):
                        finding("context_gap", [key])
                    else:
                        parent = match[2]
                operation = a.get("gen_ai.operation.name")
                agent = resolve(a.get("gen_ai.agent.id"), {"agent"}) or resolve(a.get("gen_ai.agent.name"), {"agent"})
                tool = resolve(a.get("gen_ai.tool.name"), {"tool"})
                target = resolve(a["adr.node.id"]) if "adr.node.id" in a else tool or agent or resolve(a.get("service.name"))
                source = resolve(a.get("adr.source.id"))
                if not source and operation == "execute_tool":
                    source = agent
                related = [resolve(a.get(k)) for k in ("adr.resource.id", "adr.identity.id")]
                # TEST_ canaries are boolean evidence, never secret material in reports.
                read_tokens = set(re.findall(r"\bTEST_CANARY_[A-Za-z0-9_]+\b", json.dumps(a.get("gen_ai.tool.call.result", ""))))
                arg_tokens = set(re.findall(r"\bTEST_CANARY_[A-Za-z0-9_]+\b", json.dumps(a.get("gen_ai.tool.call.arguments", ""))))
                explicit_class = a.get("adr.tool.class")
                risk = nodes[tool].attributes.risk_class if tool else explicit_class if explicit_class in {"read", "egress", "write", "destructive", "communication"} else None
                events = raw.get("events", [])
                if not isinstance(events, list) or len(events) > 128:
                    raise ValueError("At most 128 events per span")
                row = {"key": key, "trace_id": trace, "span_id": sid, "parent_id": parent,
                       "name": redact(str(raw.get("name", "span")))[:160], "service": redact(str(a.get("service.name", "unknown")))[:160],
                       "start_ns": str(start), "end_ns": str(end), "start": iso(start), "end": iso(end),
                       "status": "error" if raw.get("status", {}).get("code") in (2, "STATUS_CODE_ERROR") else "ok" if raw.get("status", {}).get("code") in (1, "STATUS_CODE_OK") else "unset",
                       "nodes": sorted({v for v in [target, source, *related] if v}), "edges": [],
                       "attributes": redact(a) if content_mode == "redacted" else {},
                       "events": [{"name": redact(str(e.get("name", "event")))[:160],
                                   "attributes": redact(attributes(e.get("attributes", [])))} for e in events] if content_mode == "redacted" else [],
                       "target": target, "source": source, "relation": a.get("adr.relation"),
                       "operation": operation if operation in {"execute_tool", "invoke_agent", "create_agent"} else "other",
                       "untrusted": a.get("adr.input.trust") == "untrusted", "risk_class": risk,
                       "_read": read_tokens, "_args": arg_tokens, "_agent": agent}
                if row["relation"] not in RELATIONS:
                    row["relation"] = None
                index[key] = row
                spans.append(row)
    if not spans:
        raise ValueError("No spans")
    spans.sort(key=lambda s: (int(s["start_ns"]), s["key"]))
    # Resolve ancestry independently of input order; never join different traces by name/time.
    for s in spans:
        ancestors, seen, current = [], {s["key"]}, s
        while current["parent_id"]:
            pk = current["trace_id"] + ":" + current["parent_id"]
            if pk in seen:
                raise ValueError("Cyclic span ancestry")
            seen.add(pk)
            if pk not in index:
                finding("context_gap", [s["key"]])
                break
            current = index[pk]
            ancestors.append(current)
        s["_ancestors"] = {a["key"] for a in ancestors}
        if s["source"] is None and ancestors:
            s["source"] = next((a["target"] for a in ancestors if a["target"] and a["target"] != s["target"]), None)
        source, target = s["source"], s["target"]
        if source:
            s["nodes"] = sorted(set(s["nodes"]) | {source})
        if s["relation"] is None and source and target and source != target:
            s["relation"] = "delegates_to" if nodes[source].type == nodes[target].type == "agent" else "calls" if nodes[target].type in {"tool", "mcp_server", "compute_unit"} else "authenticates_via" if nodes[target].type in {"identity", "identity_provider"} else "reads" if nodes[target].type in {"data_store", "secret"} and s["risk_class"] == "read" else None
        relation = s["relation"]
        if source and target and relation:
            s["edges"] = [e.id for e in project.edges if (e.source, e.target, e.type) == (source, target, relation)]
            if not s["edges"]:
                finding("undeclared_use", [s["key"]], s["nodes"])
        if not target or (s["operation"] == "execute_tool" and (not source or nodes[target].type != "tool")):
            finding("unmapped", [s["key"]], s["nodes"])
        # Declared untrusted input is evidence even without a custom trust annotation.
        s["untrusted"] |= any(e.trust == "untrusted" and e.id in s["edges"] for e in project.edges)
    for trace in {s["trace_id"] for s in spans}:
        roots = [s for s in spans if s["trace_id"] == trace and not s["parent_id"]]
        if len(roots) > 1:
            finding("context_gap", [s["key"] for s in roots])
    for i, s in enumerate(spans):
        if s["risk_class"] not in {"egress", "communication", "write", "destructive"}:
            continue
        for earlier in spans[:i]:
            if earlier["trace_id"] != s["trace_id"] or int(earlier["end_ns"]) > int(s["start_ns"]):
                continue
            connected = bool(earlier["_ancestors"] & s["_ancestors"]) or earlier["key"] in s["_ancestors"]
            same_actor = earlier["_agent"] and earlier["_agent"] == s["_agent"]
            if not (connected or same_actor):
                continue
            path_nodes, path_edges = earlier["nodes"] + s["nodes"], earlier["edges"] + s["edges"]
            if earlier["untrusted"]:
                finding("control_takeover_candidate", [earlier["key"], s["key"]], path_nodes, path_edges, ["R01", "R02"])
            if earlier["risk_class"] == "read" and earlier["_read"] & s["_args"]:
                finding("test_canary_flow", [earlier["key"], s["key"]], path_nodes, path_edges, ["R01"])
    observed = {}
    for s in spans:
        for eid in s["edges"]:
            old = observed.setdefault(eid, {"count": 0, "first_seen": s["start"], "last_seen": s["end"]})
            old["count"] += 1
            old["first_seen"] = min(old["first_seen"], s["start"])
            old["last_seen"] = max(old["last_seen"], s["end"])
    unused = [{"edge": e.id, "nodes": [e.source, e.target], "tf_addresses": [a for a in [e.tf_address, *e.tf_addresses] if a],
               "reason": "Brak obserwacji w tym pliku; kandydat do przeglądu, nie dowód zbędnego uprawnienia."}
              for e in project.edges if e.type in {"calls", "reads", "writes", "delegates_to"} and e.id not in observed]
    for s in spans:
        for key in list(s):
            if key.startswith("_"):
                del s[key]
    assert all(r in catalog()["risks"] for f in findings for r in f["rules"])
    return {"schema_version": "1.0", "source": "otel", "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "content_mode": content_mode, "spans": spans, "findings": findings, "observed": observed,
            "unused_permissions": unused, "education": education(), "summary": {"spans": len(spans),
            "traces": len({s["trace_id"] for s in spans}), "mapped_edges": len(observed),
            "unmapped": sum(f["kind"] == "unmapped" for f in findings)}}


def with_observations(project, report):
    """Replace snapshot counts, never add grants or persist trace contents."""
    value = project.model_dump(mode="json")
    for edge in value["edges"]:
        edge["observed"] = report["observed"].get(edge["id"])
    return Project.model_validate(value)
