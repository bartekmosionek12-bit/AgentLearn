"""Sequential local/CI scanners. Invoke as python -m scripts.security_pipeline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from uuid import uuid4

from adr.catalog import ROOT
from adr.io import load
from adr.live import plan
from adr.pipeline import Check, Report, gate


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def command(args, *, timeout=900):
    return subprocess.run([str(a) for a in args], cwd=ROOT, capture_output=True,
                          timeout=timeout, check=False)


def required(args):
    result = command(args)
    if result.returncode:
        raise RuntimeError("Command failed: " + str(args[0]))
    return result.stdout.decode("utf-8").strip()


def container(image, args, mounts, *, online=False, env=None):
    name = "adr-scan-" + uuid4().hex[:12]
    cmd = ["docker", "run", "--rm", "--name", name, "--memory", "1536m", "--cpus", "1",
           "--pids-limit", "128", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--read-only", "--tmpfs", "/tmp:rw,size=512m,mode=1777", "--user", "10001:10001",
           "--network", "bridge" if online else "none", "-e", "HOME=/tmp"]
    for source, target, writable in mounts:
        cmd += ["--mount", f"type=bind,source={Path(source).resolve()},target={target}" +
                ("" if writable else ",readonly")]
    for key, value in (env or {}).items():
        cmd += ["-e", f"{key}={value}"]
    try:
        return command([*cmd, image, *args])
    finally:
        # Also removes a scanner left running after a host-side timeout.
        command(["docker", "rm", "-f", name], timeout=30)


def trivy_counts(raw):
    counts = {key: 0 for key in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")}
    if raw.get("SchemaVersion") != 2 or not raw.get("ArtifactName"):
        raise ValueError("Invalid Trivy report")
    for result in raw.get("Results", []):
        for item in result.get("Vulnerabilities") or []:
            counts[item.get("Severity", "UNKNOWN")] += 1
    return counts


def model_result(raw, code):
    rows = raw if isinstance(raw, list) else [raw]
    if not rows:
        raise ValueError("Empty scanner report")
    counts = {key: 0 for key in ("CLEAN", "SUSPICIOUS", "MALICIOUS", "UNSUPPORTED", "ERROR")}
    for row in rows:
        verdict = row.get("verdict")
        if row.get("status") == "error" or verdict is None:
            verdict = "ERROR"
        if verdict not in counts:
            raise ValueError("Unknown verdict")
        counts[verdict] += 1
    if counts["ERROR"] or code not in (0, 1, 3, 5):
        return "error", counts
    if counts["MALICIOUS"] or counts["SUSPICIOUS"]:
        return "findings", counts
    if counts["UNSUPPORTED"]:
        return "unsupported", counts
    return ("pass" if code == 0 else "error"), counts


def snapshot(destination):
    paths = required(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    manifest = {}
    for name in sorted(set(paths.split("\0"))):
        if not name:
            continue
        source = ROOT / name
        if not source.is_file():
            continue
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("Source symlinks are not supported")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        manifest[name] = sha(target)
    return manifest


def run(args):
    tools = json.loads((ROOT / "pipeline/tools.json").read_text(encoding="utf-8"))
    if not getattr(args, "terraform_plan", None):
        tools.pop("checkov", None)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    run_id = uuid4().hex
    folder = output / run_id
    folder.mkdir(mode=0o777)
    folder.chmod(0o777)
    cache = ROOT / "data/trivy-cache"
    cache.mkdir(parents=True, exist_ok=True)
    cache.chmod(0o777)
    checks = []

    def record(tool, subject, status, counts=None, note=""):
        check = Check(tool=tool, subject=subject, status=status, counts=counts or {}, note=note)
        checks.append(check)
        print(f"{tool}: {subject}: {status} {counts or {}}", flush=True)

    def attempt(tool, subject, work):
        try:
            work()
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                subprocess.TimeoutExpired):
            record(tool, subject, "error", note="Narzędzie nie ukończyło poprawnego raportu. "
                   "Sprawdź dostępność Docker, obrazów, bazy CVE i certyfikatów.")

    profile = plan(load(args.project))["project_hash"]
    commit = required(["git", "rev-parse", "HEAD"])
    dirty = bool(required(["git", "status", "--porcelain"]))
    with tempfile.TemporaryDirectory(prefix="adr-pipeline-", dir=ROOT / "data") as temp:
        scratch = Path(temp)
        source = scratch / "source"
        source.mkdir()
        sources = snapshot(source)
        write(folder / "source-manifest.json", sources)
        source_hash = sha(folder / "source-manifest.json")
        mounts = [(folder, "/out", True)]

        def leaks():
            for scope, path, verb in (("working-tree", source, "dir"), ("history", ROOT, "git")):
                raw_path = folder / f"gitleaks-{scope}.json"
                result = container(tools["gitleaks"], [verb, "/source", "--redact=100",
                                   "--no-banner", "--report-format", "json", "--report-path",
                                   f"/out/{raw_path.name}"], mounts + [(path, "/source", False)],
                                   env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
                                        "GIT_CONFIG_VALUE_0": "/source"})
                if result.returncode not in (0, 1) or not raw_path.exists():
                    raise ValueError("gitleaks error")
                rows = json.loads(raw_path.read_text(encoding="utf-8"))
                if not isinstance(rows, list) or bool(rows) != (result.returncode == 1):
                    raise ValueError("gitleaks output mismatch")
                # Never expose snippets, matched secrets, paths or commit messages in dashboard.
                record("gitleaks", scope, "findings" if rows else "pass", {"findings": len(rows)},
                       "Domyślne reguły; bez wyjątków DEMO. Raport źródłowy z redakcją 100%.")
        attempt("gitleaks", "source", leaks)

        images = list(args.image)
        if args.compose:
            images += required(["docker", "compose", "-f", args.compose,
                                "--profile", "tools", "config", "--images"]).splitlines()
        seen = set()
        for number, image in enumerate(dict.fromkeys(images)):
            try:
                image_id = required(["docker", "image", "inspect", image, "--format", "{{.Id}}"])
                if image_id in seen:
                    continue
                seen.add(image_id)
                archive = scratch / f"image-{number}.tar"
                required(["docker", "image", "save", "--output", archive, image_id])
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                record("trivy", image[:300], "error", note="Nie udało się wyeksportować obrazu.")
                record("syft", image[:300], "error", note="Brak archiwum obrazu.")
                continue
            subject = f"{image.split('@')[0]} ({image_id})"
            image_mounts = mounts + [(archive, "/image.tar", False)]

            def sbom():
                file = f"sbom-{number}.cdx.json"
                result = container(tools["syft"], ["scan", "docker-archive:/image.tar",
                                   "-o", f"cyclonedx-json=/out/{file}"], image_mounts)
                if result.returncode:
                    raise ValueError("Syft failed")
                raw = json.loads((folder / file).read_text(encoding="utf-8"))
                if raw.get("bomFormat") != "CycloneDX" or not raw.get("components"):
                    raise ValueError("Empty SBOM")
                record("syft", subject, "pass", {"components": len(raw["components"])},
                       "Inwentarz CycloneDX; lista pakietów nie oznacza braku podatności.")
            attempt("syft", subject, sbom)

            def vulnerabilities():
                file = f"trivy-{number}.json"
                # The Java database archive is larger than the RAM-backed /tmp limit.
                # Keep downloads on a dedicated temporary disk directory, not in RAM.
                work = scratch / f"trivy-work-{number}"
                work.mkdir(mode=0o777)
                work.chmod(0o777)
                scan_mounts = image_mounts + [(cache, "/cache", True),
                                              (work, "/work-tmp", True)]
                env = {"TMPDIR": "/work-tmp"}
                if args.ca:
                    scan_mounts += [(args.ca.resolve(), "/ca.pem", False)]
                    env["SSL_CERT_FILE"] = "/ca.pem"
                result = container(tools["trivy"], ["image", "--input", "/image.tar", "--quiet",
                                   "--cache-dir", "/cache", "--scanners", "vuln", "--format",
                                   "json", "--output", f"/out/{file}", "--timeout", "12m"],
                                   scan_mounts, online=True, env=env)
                if result.returncode:
                    raise ValueError("Trivy failed")
                counts = trivy_counts(json.loads((folder / file).read_text(encoding="utf-8")))
                record("trivy", subject, "findings" if counts["HIGH"] + counts["CRITICAL"]
                       else "pass", counts, "Bramka blokuje HIGH/CRITICAL, także bez poprawki. "
                       "Wynik dotyczy tej wersji obrazu i bazy CVE w chwili skanu.")
            attempt("trivy", subject, vulnerabilities)
            archive.unlink()
        if not images:
            for tool in ("trivy", "syft"):
                record(tool, "images", "no_input", note="Nie podano obrazu ani Compose.")

        def models():
            model_id = required(["docker", "image", "inspect", "adr-safeloadai:0.11.1",
                                 "--format", "{{.Id}}"])
            tools["safeloadai"] = "safeloadai==0.11.1; " + model_id
            if args.models is None:
                record("safeloadai", "models", "no_input", note="Brak plików modeli w zakresie. "
                       "Nie oznacza zaliczonego skanu.")
                return
            files = sorted(p for p in args.models.resolve().rglob("*") if p.is_file())
            if not files:
                record("safeloadai", "models", "no_input", note="Katalog modeli jest pusty.")
                return
            if len(files) > 100:
                raise ValueError("Too many model files")
            for index, file in enumerate(files):
                if file.is_symlink() or file.stat().st_size > 128 * 1024 * 1024:
                    raise ValueError("Model file exceeds local profile limits")
                result = container(model_id, ["scan", "/model" + file.suffix, "--json"],
                                   [(file, "/model" + file.suffix, False)])
                raw = json.loads(result.stdout)
                status, counts = model_result(raw, result.returncode)
                write(folder / f"model-{index}.json", raw)
                prefix = "DEMO: " if file.name.startswith("DEMO_") else ""
                record("safeloadai", f"{prefix}model-{index} sha256:{sha(file)}", status, counts,
                       "Skan ładowania pliku, bez oceny zachowania modelu; domyślne opcje. "
                       "Brak wywołania safe_load i trybu deep.")
        attempt("safeloadai", "models", models)

        if getattr(args, "terraform_plan", None):
            def checkov_scan():
                from scripts.checkov_scan import scan
                report = scan(args.terraform_plan)
                write(folder / "checkov.json", report.model_dump())
                counts = {s: sum(c.status == s for c in report.checks) for s in ("passed", "failed", "skipped")}
                status = "no_input" if report.scan_status != "complete" else "findings" if counts["failed"] else "unsupported" if counts["skipped"] else "pass"
                record("checkov", "plan sha256:" + report.plan_sha256, status, counts,
                       "Offline Terraform plan; polityki GCP, bez deklaracji pełnego pokrycia CIS. Raport bez fragmentów kodu i wartości.")
            attempt("checkov", "Terraform plan", checkov_scan)

        def signing():
            keys = scratch / "keys"
            keys.mkdir(mode=0o777)
            keys.chmod(0o777)
            signing_mounts = mounts + [(keys, "/keys", True)]
            env = {"COSIGN_PASSWORD": "DEMO_ephemeral_signing_only"}
            # Manifest binds scanner results as well as raw artifacts, even when the gate fails.
            write(folder / "checks.json", [c.model_dump() for c in checks])
            manifest = {p.name: sha(p) for p in folder.iterdir() if p.is_file()}
            write(folder / "manifest.json", {"run_id": run_id, "profile": profile,
                  "commit": commit, "dirty": dirty, "tools": tools, "artifacts": manifest})
            for cmd in (["generate-key-pair", "--output-key-prefix", "/keys/demo"],
                        ["sign-blob", "--yes", "--tlog-upload=false", "--key", "/keys/demo.key",
                         "--output-signature", "/out/manifest.sig", "/out/manifest.json"]):
                if container(tools["cosign"], cmd, signing_mounts, env=env).returncode:
                    raise ValueError("Signing failed")
            shutil.copyfile(keys / "demo.pub", folder / "demo.pub")
            verify = ["verify-blob", "--key", "/out/demo.pub", "--signature", "/out/manifest.sig",
                      "--insecure-ignore-tlog=true", "--offline", "/out/manifest.json"]
            if container(tools["cosign"], verify, mounts).returncode:
                raise ValueError("Verification failed")
            tampered = folder / "tampered.json"
            tampered.write_bytes((folder / "manifest.json").read_bytes() + b" ")
            negative = container(tools["cosign"], [*verify[:-1], "/out/tampered.json"], mounts)
            tampered.unlink()
            if negative.returncode != 1:
                raise ValueError("Tamper test did not reject signature")
            record("cosign", "manifest.json", "pass", {"verified": 1, "tamper_rejected": 1},
                   "Podpis lokalnym kluczem DEMO; bez rejestru i tożsamości wydawcy. "
                   "Potwierdza integralność manifestu, nie bezpieczeństwo artefaktów.")
        attempt("cosign", "manifest.json", signing)

    report = Report(run_id=run_id, created_at=datetime.now(timezone.utc).isoformat(),
                    commit=commit, dirty=dirty, profile=profile, source_hash=source_hash,
                    tools=tools, checks=checks)
    write(folder / "report.json", report.model_dump())
    temporary = output / (run_id + ".tmp")
    write(temporary, report.model_dump())
    os.replace(temporary, output / "latest.json")
    print(f"Report: {folder / 'report.json'}; gate: {gate(report)}", flush=True)
    return 0 if gate(report) == "pass" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", action="append", default=[])
    parser.add_argument("--compose", type=Path)
    parser.add_argument("--project", type=Path, default=ROOT / "templates/live-demo.yaml")
    parser.add_argument("--models", type=Path, help="Directory containing only intended model files")
    parser.add_argument("--terraform-plan", type=Path, help="Optional offline Terraform show JSON plan for Checkov")
    parser.add_argument("--output", type=Path, default=ROOT / "data/security-reports")
    parser.add_argument("--ca", type=Path, help="Optional trusted corporate CA PEM")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
