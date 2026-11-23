from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]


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


class External(Strict):
    kind: Literal["api", "email", "internet"]
    address: str = "https://example.invalid"


class Human(Strict):
    role: Literal["customer", "operator", "approver"]


class NodeBase(Strict):
    id: Id
    label: str = Field(min_length=1, max_length=160)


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


class HumanNode(NodeBase):
    type: Literal["human"]
    attributes: Human


Node = Annotated[Union[ComputeNode, ZoneNode, AgentNode, MCPNode, ToolNode, DataNode,
                       SecretNode, IdentityNode, ExternalNode, HumanNode], Field(discriminator="type")]


class Edge(Strict):
    id: Id
    type: Literal["runs_on", "calls", "reads", "writes", "receives_input_from",
                  "authenticates_via", "network_reachable", "trusts", "delegates_to"]
    source: Id
    target: Id
    trust: Literal["trusted", "untrusted"] | None = None
    input_kind: Literal["authenticated_user", "anonymous_client", "internet_content", "document",
                        "tool_result", "other_agent"] | None = None


class Attachment(Strict):
    id: Id
    control: Id
    target: Id
    enabled: bool = True


class Project(Strict):
    schema_version: Literal["1.0"] = "1.0"
    id: Id
    name: str = Field(min_length=1, max_length=160)
    education: Education
    nodes: list[Node] = Field(max_length=100)
    edges: list[Edge] = Field(max_length=300)
    controls: list[Attachment] = Field(default_factory=list, max_length=300)

    @model_validator(mode="after")
    def validate_graph(self):
        from adr.catalog import catalog

        nodes = {n.id: n for n in self.nodes}
        edges = {e.id: e for e in self.edges}
        ids = [x.id for x in [*self.nodes, *self.edges, *self.controls]]
        if len(ids) != len(set(ids)):
            raise ValueError("IDs must be globally unique")

        def require(ref, types):
            if ref not in nodes or nodes[ref].type not in types:
                raise ValueError(f"Invalid reference {ref}; expected {types}")

        allowed = {
            "runs_on": ({"agent", "mcp_server"}, {"compute_unit"}),
            "calls": ({"agent"}, {"tool"}),
            "reads": ({"agent", "tool"}, {"data_store", "secret"}),
            "writes": ({"agent", "tool"}, {"data_store", "external_service", "agent"}),
            "receives_input_from": ({"agent"}, {"human", "external_service", "data_store", "tool", "agent"}),
            "authenticates_via": ({"agent", "mcp_server"}, {"identity_provider"}),
            "network_reachable": ({"network_zone", "compute_unit", "external_service"},
                                  {"network_zone", "compute_unit", "external_service"}),
            "trusts": (set(n.type for n in self.nodes), set(n.type for n in self.nodes)),
            "delegates_to": ({"agent"}, {"agent"}),
        }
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
                if not any(a.identity in p.attributes.identities for p in providers):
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
