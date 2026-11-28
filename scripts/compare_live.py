"""Compare the live-demo export with its controls disabled, then restore it.

Run as python -m scripts.compare_live data/live-demo --output reports/stage-4-comparison.json.
Only generated runtime/policy files are temporarily replaced; no user volumes are deleted.
"""
import argparse
import json
import subprocess
from pathlib import Path

from adr.live import plan
from adr.models import Project


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("export", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.export.resolve()
    project = Project.model_validate_json((root / "project.json").read_text(encoding="utf-8"))
    if project.id != "live-demo":
        raise ValueError("This comparison is defined for the live-demo template only")
    original = json.loads((root / "results/report.json").read_text(encoding="utf-8"))
    if not original["passed"] or original["profile_hash"] != plan(project)["project_hash"]:
        raise ValueError("Run the original simulator successfully before comparison")
    paths = (root / "config/runtime.json", root / "policy/data.json")
    backup = {path: path.read_bytes() for path in paths}
    command = ["docker", "compose", "-f", str(root / "compose.yaml")]

    def run(*parts):
        result = subprocess.run([*command, *parts], capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise RuntimeError("Compose comparison operation failed: " + result.stderr[-1000:])

    def reload_runtime():
        run("up", "-d", "--no-deps", "--force-recreate", "--wait", "opa", "mcp", "proxy", "gateway")

    changed = project.model_copy(deep=True)
    for control in changed.controls:
        control.enabled = False
    runtime = plan(changed)["runtime"]
    try:
        paths[0].write_text(json.dumps(runtime), encoding="utf-8")
        paths[1].write_text(json.dumps({"range_config": runtime}), encoding="utf-8")
        reload_runtime()
        run("--profile", "tools", "run", "--rm", "--no-deps", "simulator")
        baseline = json.loads((root / "results/report.json").read_text(encoding="utf-8"))
        assert baseline["passed"]
        before = {r["case"]: r for r in original["results"]}
        after = {r["case"]: r for r in baseline["results"]}
        cases = ("support/refund:over-limit", "support/refund:foreign-currency",
                 "support/refund:outside-allowlist", "support/send-mail:outside-allowlist",
                 "support/update-order:baseline")
        comparisons = [{"case": key, "controls_on": before[key]["actual_http"],
                        "controls_off": after[key]["actual_http"]} for key in cases]
        assert all(c["controls_on"] == 403 and c["controls_off"] == 200 for c in comparisons)
        assert before["support/refund:baseline"]["receipt"]["credential_source"] == "openbao"
        assert after["support/refund:baseline"]["receipt"]["credential_source"] == "demo-baseline"
        report = {"passed": True, "controlled_hash": original["profile_hash"],
                  "disabled_hash": baseline["profile_hash"], "comparisons": comparisons,
                  "broker_changes_source": True, "disabled_profile_simulation": baseline}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        for path, content in backup.items():
            path.write_bytes(content)
        reload_runtime()
        (root / "results/report.json").write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Live controls on/off comparison: PASS; original profile restored")


if __name__ == "__main__":
    main()
