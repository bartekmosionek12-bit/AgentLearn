"""Read-only, bounded dashboard projection. No scanner or Docker access in the API."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from adr.catalog import ROOT


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Check(Record):
    tool: Literal["trivy", "syft", "gitleaks", "cosign", "safeloadai", "checkov"]
    subject: str = Field(max_length=300)
    status: Literal["pass", "findings", "error", "no_input", "unsupported"]
    counts: dict[str, int] = Field(default_factory=dict, max_length=20)
    note: str = Field(max_length=600)


class Report(Record):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created_at: str = Field(max_length=40)
    commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    dirty: bool
    profile: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    tools: dict[str, str] = Field(max_length=6)
    checks: list[Check] = Field(min_length=5, max_length=100)


def gate(report: Report) -> str:
    checks = report.checks
    if not {"trivy", "syft", "gitleaks", "cosign", "safeloadai"} <= {c.tool for c in checks}:
        return "incomplete"
    if "checkov" in report.tools and not any(c.tool == "checkov" for c in checks):
        return "incomplete"
    if any(c.status == "error" for c in checks):
        return "error"
    if any(c.status == "findings" for c in checks):
        return "blocked"
    if any(c.status in {"no_input", "unsupported"} for c in checks):
        return "incomplete"
    return "pass"


def latest():
    path = Path(os.getenv("ADR_PIPELINE_DIR", ROOT / "data/security-reports")) / "latest.json"
    if not path.exists():
        return {"state": "empty", "report": None}
    try:
        with path.open("rb") as stream:
            data = stream.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("too large")
        report = Report.model_validate(json.loads(data))
        date = datetime.fromisoformat(report.created_at)
        if date.tzinfo is None:
            raise ValueError("timezone required")
        age = (datetime.now(timezone.utc) - date).total_seconds()
        if age < -300:
            raise ValueError("future report")
    except (ValueError, OSError, TypeError):
        return {"state": "invalid", "report": None}
    return {"state": "ready", "gate": gate(report), "stale": age > 86400,
            "report": report.model_dump()}
