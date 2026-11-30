"""Explicit host CLI: scan one offline plan in isolated Checkov; persist only a projection."""
import argparse
import hashlib
import json
import tempfile
import subprocess
from pathlib import Path

from adr.catalog import ROOT
from adr.checkov import normalize
from adr.terraform import import_terraform, read_file
from scripts.security_pipeline import container


def scan(path):
    text = read_file(path, 1024 * 1024)
    imported = import_terraform(text)
    if imported["report"]["kind"] != "plan":
        raise ValueError("Checkov stage requires a Terraform plan JSON")
    image = json.loads((ROOT / "pipeline/tools.json").read_text())["checkov"]
    # Scan a snapshot of exactly the bytes hashed by the importer; never mount the workspace.
    with tempfile.TemporaryDirectory(prefix="adr-checkov-") as tmp:
        plan = Path(tmp) / "plan.json"
        plan.write_bytes(text.encode())
        result = container(image, ["-f", "/input/plan.json", "--framework", "terraform_plan", "--skip-download",
                                   "--output", "json", "--compact"], [(plan, "/input/plan.json", False)],
                           env={"LOG_LEVEL": "ERROR", "BC_SKIP_MAPPING": "TRUE"})
    if len(result.stdout) > 8 * 1024 * 1024:
        raise ValueError("Checkov output exceeds 8 MiB")
    report = normalize(json.loads(result.stdout), result.returncode, hashlib.sha256(text.encode()).hexdigest(), image)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = scan(args.plan)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired):
        # Do not echo raw Checkov output: it may contain plan secrets.
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"error": "Checkov scan failed; no complete report"}), encoding="utf-8")
        print("Checkov failed; no complete report. Check Docker/image and input format.")
        return 2
    print(f"Checkov: {len(report.checks)} checks; {sum(c.status == 'failed' for c in report.checks)} failed; output: {args.output}")
    return 1 if report.scan_status != "complete" or any(c.status != "passed" for c in report.checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
