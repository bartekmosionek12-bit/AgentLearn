"""Offline report validation/projection only. This module never launches scanners."""
from collections import Counter
from typing import Literal

from pydantic import Field

from adr.models import Strict, TfAddress


class CheckovCheck(Strict):
    check_id: str = Field(pattern=r"^CKV2?_GCP_[0-9]+$")
    tf_address: TfAddress
    status: Literal["passed", "failed", "skipped"]


class CheckovReport(Strict):
    schema_version: Literal["1.0"] = "1.0"
    plan_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    image: str = Field(max_length=250, pattern=r"^bridgecrew/checkov:[0-9.]+@sha256:[a-f0-9]{64}$")
    reported_version: str = Field(max_length=40)
    scan_status: Literal["complete", "error", "empty"]
    checks: list[CheckovCheck] = Field(default_factory=list, max_length=1000)


def normalize(raw, code, plan_sha256, image):
    if not isinstance(raw, dict) or raw.get("check_type") != "terraform_plan" or code not in (0, 1):
        raise ValueError("Checkov did not produce a Terraform plan report")
    summary = raw["summary"]
    if summary.get("parsing_errors") or raw["results"].get("parsing_errors"):
        raise ValueError("Checkov parsing errors")
    checks = []
    for group, status in (("passed_checks", "passed"), ("failed_checks", "failed"), ("skipped_checks", "skipped")):
        rows = raw["results"][group]
        if summary.get(status) != len(rows):
            raise ValueError("Checkov count mismatch")
        for item in rows:
            checks.append(CheckovCheck(check_id=item["check_id"],
                                       tf_address=item.get("resource_address") or item["resource"], status=status))
    if code != (1 if any(c.status == "failed" for c in checks) else 0):
        raise ValueError("Unexpected Checkov exit status")
    return CheckovReport(plan_sha256=plan_sha256, image=image, reported_version=summary["checkov_version"],
                         scan_status="complete" if checks else "empty", checks=checks)


def project_report(report, project):
    metadata = project.import_metadata
    if not metadata or metadata.source != "terraform" or metadata.kind != "plan" or metadata.sha256 != report.plan_sha256:
        return {"status": "mismatch", "checks": [], "message": "Raport nie dotyczy tego samego planu Terraform."}
    if report.scan_status != "complete" or not report.checks:
        return {"status": report.scan_status if report.scan_status != "complete" else "empty", "checks": [],
                "message": "Brak kompletnego wyniku skanowania; wymaga przeglądu ręcznego."}
    records = []
    for row in report.checks:
        nodes = {n.id for n in project.nodes if n.tf_address == row.tf_address}
        edges = {e.id for e in project.edges if row.tf_address in [e.tf_address, *e.tf_addresses]}
        if not nodes:
            nodes = {n for e in project.edges if e.id in edges for n in (e.source, e.target)}
        records.append({**row.model_dump(), "nodes": sorted(nodes), "edges": sorted(edges), "unmapped": not nodes})
    return {"status": "complete", "checks": records, "summary": dict(Counter(c.status for c in report.checks)),
            "unmapped": sum(r["unmapped"] for r in records), "image": report.image,
            "reported_version": report.reported_version,
            "message": "Checkov: polityki GCP dla tego planu. Brak potwierdzonego pełnego pokrycia CIS; brak certyfikacji."}
