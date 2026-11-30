"""Explicit host-side download; inference containers never download weights."""
import argparse
import json
import ssl
import urllib.request
from pathlib import Path

from model_runner import verify_model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ca", help="Optional trusted CA bundle; TLS verification remains enabled")
    parser.add_argument("--directory", type=Path, default=Path("models"))
    args = parser.parse_args()
    lock = json.loads(Path("config/model.json").read_text(encoding="utf-8"))
    args.directory.mkdir(parents=True, exist_ok=True)
    target = args.directory / lock["filename"]
    if target.exists():
        verify_model(target, lock)
        print("Existing model SHA-256 verified")
        return
    url = f'https://huggingface.co/{lock["repository"]}/resolve/{lock["revision"]}/{lock["filename"]}'
    partial = target.with_suffix(".partial")
    count = 0
    try:
        with urllib.request.urlopen(url, timeout=60, context=ssl.create_default_context(cafile=args.ca)) as response:
            with partial.open("xb") as output:
                while chunk := response.read(1024 * 1024):
                    count += len(chunk)
                    if count > lock["size"]:
                        raise ValueError("Download exceeds pinned size")
                    output.write(chunk)
        verify_model(partial, lock)
        partial.replace(target)
    except Exception:
        # Keep partial bytes for inspection; never load or promote them.
        raise SystemExit("Download failed. Inspect/remove the .partial file before retrying; no model activated.") from None
    print("Downloaded model SHA-256 verified:", lock["sha256"])


if __name__ == "__main__":
    main()
