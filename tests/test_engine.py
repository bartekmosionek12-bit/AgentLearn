from copy import deepcopy

import pytest

from adr.catalog import catalog
from adr.engine import AnalysisLimit, analyze, witnesses
from adr.models import Project


def findings(data, rule):
    return [f for f in analyze(Project.model_validate(data))["findings"] if f["rule_id"] == rule]


def attachment(control, target, enabled=True):
    return {"id": "ctrl-" + target + "-" + control, "control": control,
            "target": target, "enabled": enabled}


def extend(demo, rule):
    if rule in {"R06", "R09"}:
        agent = deepcopy(next(n for n in demo["nodes"] if n["id"] == "support"))
        agent["id"] = "delegate"
        demo["nodes"].append(agent)
        demo["edges"].append({"id": "delegate-host", "type": "runs_on", "source": "delegate", "target": "server"})
        if rule == "R06":
            for node in demo["nodes"]:
                if node["type"] == "agent":
                    node["attributes"]["identity"] = "DEMO_support"
                    demo["edges"].append({"id": "auth-" + node["id"], "type": "authenticates_via",
                                          "source": node["id"], "target": "idp"})
        else:
            demo["edges"].append({"id": "delegation", "type": "delegates_to", "source": "support", "target": "delegate"})
    if rule == "R08":
        next(n for n in demo["nodes"] if n["id"] == "update-order")["attributes"]["risk_class"] = "code_exec"
    if rule == "R12":
        demo["nodes"].append({"id":"iam", "label":"DEMO IAM", "type":"identity",
                              "attributes":{"principal":"DEMO_SA", "roles":["roles/editor"]}})
    if rule == "R13":
        external = next(n["id"] for n in demo["nodes"] if n["type"] == "external_service")
        demo["edges"] += [{"id":"host-secret", "type":"reads", "source":"server", "target":"payment-key"},
                          {"id":"host-out", "type":"network_reachable", "source":"server", "target":external}]
    return demo


CASES = [
    ("R12", [("iam_least_privilege", "iam")], "reduced"),
    ("R13", [("segmentation", "host-out")], "reduced"),
    ("R14", [("segmentation", "public-entry")], "mitigated"),
    ("R01", [("egress_proxy", "call-mail")], "reduced"),
    ("R02", [("human_approval", "support")], "mitigated"),
    ("R03", [("secret_broker", "payment-key")], "mitigated"),
    ("R04", [("supply_chain", "crm-mcp")], "reduced"),
    ("R05", [("agent_identity", "support")], "reduced"),
    ("R06", [("agent_identity", "support"), ("agent_identity", "delegate")], "reduced"),
    ("R07", [("memory_provenance", "support")], "reduced"),
    ("R08", [("sandbox", "server")], "reduced"),
    ("R09", [("delegation_scope", "delegation")], "reduced"),
    ("R10", [("audit", "support")], "mitigated"),
    ("R11", [("segmentation", "public-entry")], "mitigated"),
]


@pytest.mark.parametrize("rule,controls,status", CASES)
def test_each_rule_before_after_and_disabled(demo, rule, controls, status):
    extend(demo, rule)
    baseline = findings(demo, rule)
    assert baseline and all(f["status"] == "open" for f in baseline)
    demo["controls"] = [attachment(*c) for c in controls]
    after = findings(demo, rule)
    assert len(after) == len(baseline)
    assert all(f["status"] == status for f in after)
    for control in demo["controls"]:
        control["enabled"] = False
    assert findings(demo, rule) == baseline


def test_every_catalog_rule_has_regression_case():
    assert set(catalog()["risks"]) == {case[0] for case in CASES}


@pytest.mark.parametrize("rule,edge", [("R01", "mail-send"), ("R02", "call-refund"),
                                      ("R03", "secret-read"), ("R11", "public-entry")])
def test_removed_edge_removes_witness(demo, rule, edge):
    before = findings(demo, rule)
    demo["edges"] = [e for e in demo["edges"] if e["id"] != edge]
    after = findings(demo, rule)
    assert len(after) < len(before)
    assert all(edge not in f["path"]["edges"] for f in after)


def test_control_scope_does_not_protect_other_call(demo):
    demo["controls"] = [attachment("human_approval", "call-refund")]
    result = findings(demo, "R02")
    assert all(f["status"] == ("mitigated" if "call-refund" in f["path"]["edges"] else "open") for f in result)


def test_audit_never_blocks_exfiltration(demo):
    demo["controls"] = [attachment("audit", "support")]
    assert all(f["status"] == "open" for f in findings(demo, "R01"))


def test_unrelated_proxy_does_not_reduce_exfiltration(demo):
    demo["controls"] = [attachment("egress_proxy", "call-refund")]
    assert all(f["status"] == "open" for f in findings(demo, "R01"))


def test_shared_identity_needs_both_controls(demo):
    extend(demo, "R06")
    demo["controls"] = [attachment("agent_identity", "support")]
    result = findings(demo, "R06")
    assert len(result) == 1 and result[0]["status"] == "open"


def test_safe_sources_and_public_data_do_not_match_triple(demo):
    for edge in demo["edges"]:
        if edge["type"] == "receives_input_from":
            edge["trust"] = "trusted"
    assert not findings(demo, "R01")
    assert not findings(demo, "R02")
    assert not findings(demo, "R07")


def test_executor_host_not_agent_host(demo):
    extend(demo, "R08")
    demo["nodes"].append({"id": "executor", "label": "executor", "type": "compute_unit",
                          "attributes": {"zone": "dmz", "isolation": "none"}})
    next(e for e in demo["edges"] if e["id"] == "mcp-host")["target"] = "executor"
    demo["controls"] = [attachment("sandbox", "server")]
    assert findings(demo, "R08")[0]["status"] == "open"
    demo["controls"] = [attachment("sandbox", "executor")]
    assert findings(demo, "R08")[0]["status"] == "reduced"


def test_determinism_with_shuffled_input(demo):
    extend(demo, "R06")
    before = analyze(Project.model_validate(demo))
    demo["nodes"].reverse()
    demo["edges"].reverse()
    assert analyze(Project.model_validate(demo)) == before


def test_budget_fails_explicitly_instead_of_partial_report(demo):
    pattern = catalog()["risks"]["R01"]["patterns"][0]
    with pytest.raises(AnalysisLimit):
        list(witnesses(demo, pattern, [0]))


def test_four_controls_leave_residual_risk(demo):
    demo["controls"] = [attachment("human_approval", "support"), attachment("audit", "support"),
                        attachment("secret_broker", "payment-key"), attachment("egress_proxy", "call-mail")]
    report = analyze(Project.model_validate(demo))
    assert report["summary"] == {"mitigated": 9, "open": 6, "reduced": 2}
    assert report["active_severity"] == {"high": 6, "medium": 2}
