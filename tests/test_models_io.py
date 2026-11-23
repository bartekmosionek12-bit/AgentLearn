from copy import deepcopy

import pytest
from pydantic import ValidationError

from adr.io import dumps, loads
from adr.models import Project


@pytest.mark.parametrize("format", ["json", "yaml"])
def test_round_trip(demo, format):
    project = Project.model_validate(demo)
    assert loads(dumps(project, format)) == project


@pytest.mark.parametrize("mutation", ["dangling", "wrong_type", "duplicate", "host_missing",
                                     "trust_missing", "real_secret", "unknown_attr", "bad_control",
                                     "bad_target", "unknown_identity"])
def test_invalid_graph_rejected(demo, mutation):
    if mutation == "dangling":
        demo["edges"][0]["target"] = "missing"
    elif mutation == "wrong_type":
        demo["edges"][0]["target"] = "customers"
    elif mutation == "duplicate":
        demo["nodes"].append(deepcopy(demo["nodes"][0]))
    elif mutation == "host_missing":
        demo["edges"] = [e for e in demo["edges"] if e["id"] != "support-host"]
    elif mutation == "trust_missing":
        next(e for e in demo["edges"] if e["id"] == "customer-input")["trust"] = None
    elif mutation == "real_secret":
        next(n for n in demo["nodes"] if n["id"] == "payment-key")["attributes"]["demo_value"] = "actual-key"
    elif mutation == "unknown_attr":
        demo["nodes"][0]["attributes"]["typo"] = True
    elif mutation in {"bad_control", "bad_target"}:
        demo["controls"] = [{"id": "c", "control": "typo" if mutation == "bad_control" else "audit",
                             "target": "payment-key"}]
    elif mutation == "unknown_identity":
        next(n for n in demo["nodes"] if n["type"] == "agent")["attributes"]["identity"] = "unknown"
    with pytest.raises(ValidationError):
        Project.model_validate(demo)


@pytest.mark.parametrize("text", ["a: 1\na: 2", "a: &a [*a]", "!!python/object:os.system {}", "[unclosed", "x" * 1_048_577], ids=["duplicate", "alias", "object", "syntax", "size"])
def test_unsafe_or_ambiguous_yaml_rejected(text):
    with pytest.raises(ValueError):
        loads(text)
