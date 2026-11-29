"""Verify a pipeline's signature AND every artifact digest; no scanner execution."""
import argparse
import json
from pathlib import Path
import re

from adr.catalog import ROOT
from adr.pipeline import Report
from scripts.security_pipeline import container, sha


def verify_hashes(folder):
    folder = folder.resolve()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["artifacts"].items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in {".", ".."}:
            raise ValueError("Unsafe artifact name")
        file = folder / name
        if file.is_symlink() or not file.resolve().is_relative_to(folder) or sha(file) != digest:
            raise ValueError("Artifact digest mismatch")
    report = Report.model_validate_json((folder / "report.json").read_bytes())
    for field in ("run_id", "profile", "commit", "dirty", "tools"):
        if getattr(report, field) != manifest[field]:
            raise ValueError("Report does not match signed manifest")
    if report.source_hash != manifest["artifacts"]["source-manifest.json"]:
        raise ValueError("Source manifest mismatch")
    recorded = json.loads((folder / "checks.json").read_text(encoding="utf-8"))
    if recorded != [c.model_dump() for c in report.checks if c.tool != "cosign"]:
        raise ValueError("Checks differ from signed evidence")


def verify(folder, key):
    tools = json.loads((ROOT / "pipeline/tools.json").read_text(encoding="utf-8"))
    result = container(tools["cosign"], ["verify-blob", "--key", "/key.pub",
                       "--signature", "/evidence/manifest.sig", "--insecure-ignore-tlog=true",
                       "--offline", "/evidence/manifest.json"],
                       [(folder, "/evidence", False), (key, "/key.pub", False)])
    if result.returncode:
        raise ValueError("Signature verification failed")
    verify_hashes(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--key", type=Path, help="Independently trusted public key; default DEMO")
    args = parser.parse_args()
    verify(args.folder, args.key or args.folder / "demo.pub")
    print("Signature and artifact hashes verified. DEMO key is not publisher identity.")
