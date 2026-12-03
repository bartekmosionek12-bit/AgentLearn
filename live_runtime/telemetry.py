"""Minimal OTLP JSON file writer for the simulator; no SDK/exporter/network."""
import json
import time
from pathlib import Path
from uuid import uuid4


class TraceFile:
    def __init__(self):
        self.trace_id = uuid4().hex
        self.root_id = uuid4().hex[:16]
        self.start = time.time_ns()
        self.spans = []

    def record(self, actor, tool, start, end, status, risk_class):
        # Never record bearer tokens, arguments, receipts, or model/prompt content.
        attrs = {"gen_ai.operation.name": "execute_tool", "gen_ai.agent.name": actor,
                 "gen_ai.tool.name": tool, "adr.source.id": actor, "adr.node.id": tool,
                 "adr.relation": "calls", "adr.tool.class": risk_class,
                 "adr.outcome": "success" if status == 200 else "denied_or_error"}
        self.spans.append({"traceId": self.trace_id, "spanId": uuid4().hex[:16], "parentSpanId": self.root_id,
                           "name": "execute_tool " + tool, "kind": 1, "startTimeUnixNano": str(start),
                           "endTimeUnixNano": str(end), "status": {"code": 1 if status == 200 else 2},
                           "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs.items()]})

    def document(self):
        root = {"traceId": self.trace_id, "spanId": self.root_id, "name": "TEST_simulator", "kind": 1,
                "startTimeUnixNano": str(self.start), "endTimeUnixNano": str(time.time_ns()), "attributes": []}
        return {"resourceSpans": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "am-simulator"}}]},
                                   "scopeSpans": [{"scope": {"name": "agentlearn.simulator", "version": "1.0"}, "spans": [root, *self.spans]}]}]}

    def write(self, path):
        Path(path).write_text(json.dumps(self.document(), indent=2), encoding="utf-8")
