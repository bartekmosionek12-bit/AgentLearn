from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def catalog():
    result = {}
    for group in ("controls", "risks", "node_types", "edge_types"):
        items = {}
        for path in sorted((ROOT / "content" / group).glob("*.yaml")):
            item = yaml.safe_load(path.read_text(encoding="utf-8"))
            if item["id"] in items:
                raise ValueError(f"Duplicate catalog ID: {item['id']}")
            if not item.get("sources") or item.get("review_status") not in {"ai_draft", "reviewed"}:
                raise ValueError(f"Missing educational metadata: {path}")
            if group == "controls" and item.get("enforcement_level") not in {"infrastructure", "application", "organizational"}:
                raise ValueError(f"Missing enforcement level: {path}")
            items[item["id"]] = item
        result[group] = items
    result["frameworks"] = yaml.safe_load((ROOT / "content" / "frameworks.yaml").read_text(encoding="utf-8"))
    return result
