import argparse
import json
import sys
from pathlib import Path

from adr.engine import analyze, markdown
from adr.io import dumps, load


def main():
    parser = argparse.ArgumentParser(description="Agent Defense Range — lokalna analiza grafu")
    parser.add_argument("command", choices=["analyze", "validate", "convert", "live-export", "terraform-import", "terraform-fixes"])
    parser.add_argument("project", type=Path)
    parser.add_argument("--format", choices=["json", "markdown", "yaml"], default="json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--import-report", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "terraform-import":
            from adr.terraform import import_terraform, read_file
            try:
                result = import_terraform(read_file(args.project), read_file(args.annotations, 128 * 1024) if args.annotations else "")
            except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError):
                raise ValueError("Invalid Terraform JSON or annotations; input omitted for privacy") from None
            if args.output is None:
                raise ValueError("terraform-import requires --output project.json")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result["project"], ensure_ascii=False, indent=2), encoding="utf-8")
            if args.import_report:
                args.import_report.parent.mkdir(parents=True, exist_ok=True)
                args.import_report.write_text(json.dumps(result["report"], ensure_ascii=False, indent=2), encoding="utf-8")
            print("Imported Terraform " + result["report"]["kind"] + "; inspect warnings before relying on analysis")
            return 0
        project = load(args.project)
        if args.command == "terraform-fixes":
            from adr.terraform_fixes import generate
            result = generate(project)
            if args.output is None:
                raise ValueError("terraform-fixes requires --output NEW_FILE.tf; existing files are never overwritten")
            if args.import_report and args.import_report.exists():
                raise ValueError("Report already exists; choose a new path")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(result["code"])
            if args.import_report:
                with args.import_report.open("x", encoding="utf-8") as stream:
                    json.dump(result, stream, ensure_ascii=False, indent=2)
            print("Created separate IAM suggestions; review manual changes and validate a new plan")
            return 0
        if args.command == "live-export":
            from adr.live import bundle
            if args.output is None:
                raise ValueError("live-export requires --output archive.zip")
            data = bundle(project)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(data)
            print(f"Exported local demo bundle: {args.output}")
            return 0
        if args.command == "validate":
            output = f"OK: {project.id}; {len(project.nodes)} nodes; {len(project.edges)} edges"
        elif args.command == "convert":
            if args.format == "markdown":
                raise ValueError("Conversion supports JSON or YAML")
            output = dumps(project, args.format)
        else:
            if args.format == "yaml":
                raise ValueError("Analysis supports JSON or Markdown")
            report = analyze(project)
            output = markdown(report) if args.format == "markdown" else json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output + "\n", encoding="utf-8")
        else:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            print(output)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
