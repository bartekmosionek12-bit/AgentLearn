from typing import Annotated, Literal, Union
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Provenance = Literal["manual", "tf_plan", "tf_state", "cai", "otel"]
TfAddress = Annotated[str, Field(min_length=1, max_length=300)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Education(Strict):
    description: str
    sources: list[str] = Field(min_length=1)
    review_status: Literal["ai_draft", "reviewed"] = "ai_draft"


class Compute(Strict):
    kind: Literal["server", "vm", "container"] = "container"
    zone: Id
    isolation: Literal["none", "container", "gvisor", "vm"]
    admin_access: list[Id] = []


class Zone(Strict):
    classification: Literal["internet", "dmz", "internal", "restricted"]
    default_traffic: Literal["deny", "allow"] = "deny"


class Agent(Strict):
    role: str
    autonomy: Literal["suggest", "approval", "autonomous"]
    identity: Id | None = None
    memory: Literal["none", "session", "long_term"]
    model: Literal["local", "remote"]


class MCP(Strict):
    authentication: Literal["none", "token", "mtls", "oauth"]
    origin: Literal["own", "registry"]
    version: str | None = None
    signed_manifest: bool = False


class Tool(Strict):
    server: Id
    risk_class: Literal["read", "write", "destructive", "egress", "code_exec", "payment", "communication"]
    data_scope: list[str]


class Data(Strict):
    kind: Literal["customer_db", "rag", "files", "crm"]
    sensitivity: Literal["public", "internal", "pii", "secrets", "financial"]


class Secret(Strict):
    storage: Literal["environment", "file", "vault"]
    lifetime: Literal["static", "dynamic"]
    demo_value: Annotated[str, Field(pattern=r"^DEMO_[A-Za-z0-9_-]+$")] = "DEMO_PAYMENT_KEY"


class IdentityProvider(Strict):
    provider: str
    identities: list[Id]


class ServiceIdentity(Strict):
    principal: str = Field(max_length=320)
    roles: list[str] = Field(default_factory=list, max_length=100)


class External(Strict):
    kind: Literal["api", "email", "internet"]
    address: str = "https://example.invalid"


class Human(Strict):
    role: Literal["customer", "operator", "approver"]


class NodeBase(Strict):
    id: Id
    label: str = Field(min_length=1, max_length=160)
    provenance: Provenance = "manual"
    tf_address: TfAddress | None = None


class ComputeNode(NodeBase):
    type: Literal["compute_unit"]
    attributes: Compute


class ZoneNode(NodeBase):
    type: Literal["network_zone"]
    attributes: Zone


class AgentNode(NodeBase):
    type: Literal["agent"]
    attributes: Agent


class MCPNode(NodeBase):
    type: Literal["mcp_server"]
    attributes: MCP


class ToolNode(NodeBase):
    type: Literal["tool"]
    attributes: Tool


class DataNode(NodeBase):
    type: Literal["data_store"]
    attributes: Data


class SecretNode(NodeBase):
    type: Literal["secret"]
    attributes: Secret


class IdentityNode(NodeBase):
    type: Literal["identity_provider"]
    attributes: IdentityProvider


class ExternalNode(NodeBase):
    type: Literal["external_service"]
    attributes: External


class ServiceIdentityNode(NodeBase):
    type: Literal["identity"]
    attributes: ServiceIdentity


class HumanNode(NodeBase):
    type: Literal["human"]
    attributes: Human


Node = Annotated[Union[ComputeNode, ZoneNode, AgentNode, MCPNode, ToolNode, DataNode,
                       SecretNode, IdentityNode, ServiceIdentityNode, ExternalNode, HumanNode], Field(discriminator="type")]


class Observed(Strict):
    count: int = Field(ge=1, le=10**12, strict=True)
    first_seen: datetime
    last_seen: datetime

    @model_validator(mode="after")
    def time_order(self):
        if self.first_seen.tzinfo is None or self.last_seen.tzinfo is None or self.first_seen > self.last_seen:
            raise ValueError("Observed timestamps require timezone and chronological order")
        return self


class Edge(Strict):
    id: Id
    type: Literal["runs_on", "calls", "reads", "writes", "receives_input_from",
                  "authenticates_via", "network_reachable", "trusts", "delegates_to"]
    source: Id
    target: Id
    iam_roles: list[str] = Field(default_factory=list, max_length=100)
    provenance: Provenance = "manual"
    tf_address: TfAddress | None = None
    tf_addresses: list[TfAddress] = Field(default_factory=list, max_length=200)
    observed: Observed | None = None
    trust: Literal["trusted", "untrusted"] | None = None
    input_kind: Literal["authenticated_user", "anonymous_client", "internet_content", "document",
                        "tool_result", "other_agent"] | None = None


class Attachment(Strict):
    id: Id
    control: Id
    target: Id
    enabled: bool = True


class Position(Strict):
    x: float = Field(allow_inf_nan=False, ge=-100000, le=100000)
    y: float = Field(allow_inf_nan=False, ge=-100000, le=100000)


class ImportMetadata(Strict):
    source: Literal["terraform", "cai", "otel"] = "terraform"
    kind: Literal["plan", "state"]
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    mapped: list[str] = Field(max_length=200)
    unmapped: list[str] = Field(max_length=200)
    warnings: list[str] = Field(max_length=500)


class Project(Strict):
    schema_version: Literal["1.1"] = "1.1"
    id: Id
    name: str = Field(min_length=1, max_length=160)
    education: Education
    nodes: list[Node] = Field(max_length=100)
    edges: list[Edge] = Field(max_length=300)
    controls: list[Attachment] = Field(default_factory=list, max_length=300)
    layout: dict[Id, Position] = Field(default_factory=dict, max_length=100)
    import_metadata: ImportMetadata | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_v1(cls, value):
        if isinstance(value, dict) and value.get("schema_version") == "1.0":
            return {**value, "schema_version": "1.1"}
        return value

    @model_validator(mode="after")
    def validate_graph(self):
        from adr.catalog import catalog

        nodes = {n.id: n for n in self.nodes}
        if not self.layout.keys() <= nodes.keys():
            raise ValueError("Layout must reference existing nodes")
        edges = {e.id: e for e in self.edges}
        ids = [x.id for x in [*self.nodes, *self.edges, *self.controls]]
        if len(ids) != len(set(ids)):
            raise ValueError("IDs must be globally unique")

        def require(ref, types):
            if ref not in nodes or ("*" not in types and nodes[ref].type not in types):
                raise ValueError(f"Invalid reference {ref}; expected {types}")

        allowed = {key: (value["source_types"], value["target_types"])
                   for key, value in catalog()["edge_types"].items()}
        triples = set()
        for e in self.edges:
            require(e.source, allowed[e.type][0])
            require(e.target, allowed[e.type][1])
            if e.source == e.target:
                raise ValueError("Self edges are not supported")
            triple = (e.type, e.source, e.target)
            if triple in triples:
                raise ValueError("Duplicate edge relation")
            triples.add(triple)
            if e.type == "receives_input_from" and (e.trust is None or e.input_kind is None):
                raise ValueError("Input edges require explicit trust and input_kind")
            if e.type != "receives_input_from" and (e.trust is not None or e.input_kind is not None):
                raise ValueError("Trust and input_kind belong to input edges only")
        for n in self.nodes:
            a = n.attributes
            if n.type in {"agent", "mcp_server"}:
                if sum(e.type == "runs_on" and e.source == n.id for e in self.edges) != 1:
                    raise ValueError(f"{n.id} needs exactly one runs_on edge")
            if n.type == "compute_unit":
                require(a.zone, {"network_zone"})
                for admin in a.admin_access:
                    require(admin, {"human"})
            if n.type == "tool":
                require(a.server, {"mcp_server"})
            if n.type == "agent" and a.identity is not None:
                providers = [nodes[e.target] for e in self.edges
                             if e.source == n.id and e.type == "authenticates_via"]
                if not any((p.type == "identity" and a.identity == p.id) or
                           (p.type == "identity_provider" and a.identity in p.attributes.identities)
                           for p in providers):
                    raise ValueError(f"Identity for {n.id} must be issued by a connected provider")
        controls = catalog()["controls"]
        pairs = set()
        for c in self.controls:
            if c.control not in controls:
                raise ValueError(f"Unknown control: {c.control}")
            target = nodes.get(c.target) or edges.get(c.target)
            if target is None or target.type not in controls[c.control]["targets"]:
                raise ValueError(f"Invalid target for control {c.control}: {c.target}")
            if (c.control, c.target) in pairs:
                raise ValueError("Duplicate control on target")
            pairs.add((c.control, c.target))
        return self
