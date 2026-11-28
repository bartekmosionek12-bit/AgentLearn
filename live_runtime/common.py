"""Wire contracts shared by local demo components. No external dependencies."""
import hashlib
import json
import re
from decimal import Decimal
from urllib.parse import urlsplit


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite number")))


def destination(value):
    if not isinstance(value, str) or len(value) > 256 or not value.isascii():
        raise ValueError("Destination must be an ASCII demo URL")
    if any(ord(c) < 32 for c in value) or any(c in value for c in ("%", "\\")):
        raise ValueError("Encoded or ambiguous destination")
    url = urlsplit(value.strip())
    if (url.scheme.lower() != "https" or url.username is not None or url.password is not None
            or url.fragment or url.query or url.port not in (None, 443)):
        raise ValueError("Only plain HTTPS demo destinations without credentials/query/fragment")
    host = (url.hostname or "").lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.example\.invalid", host):
        raise ValueError("Destination must end in .example.invalid")
    path = url.path or "/"
    if not re.fullmatch(r"/[A-Za-z0-9/_-]*", path) or "//" in path:
        raise ValueError("Ambiguous path")
    return f"https://{host}{path}"


def normalize(raw, actor, config):
    """Called once, only at the gateway. Downstream accepts this canonical form only."""
    if not isinstance(raw, dict) or set(raw) != {"tool", "arguments"}:
        raise ValueError("Expected tool and arguments only")
    tool = config["tools"].get(raw["tool"]) if isinstance(raw["tool"], str) else None
    if tool is None:
        raise ValueError("Unknown tool")
    args = raw["arguments"]
    kind = tool["risk_class"]
    fields = {"payment": {"amount", "currency", "destination", "record_id"},
              "communication": {"destination", "content"}, "egress": {"destination", "content"},
              "read": {"record_id"}, "write": {"record_id", "value"},
              "destructive": {"record_id"}, "code_exec": {"task"}}[kind]
    if not isinstance(args, dict) or set(args) != fields:
        raise ValueError("Arguments do not match the tool contract")
    result = {}
    for key, value in args.items():
        if not isinstance(value, str) or len(value) > 512:
            raise ValueError("Arguments must be bounded strings")
        if key == "amount":
            value = value.strip()
            if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", value):
                raise ValueError("Use decimal amount with at most two fraction digits")
            result["amount_minor"] = int(Decimal(value) * 100)
        elif key == "destination":
            result[key] = destination(value)
        elif key == "currency":
            if not re.fullmatch(r"[A-Za-z]{3}", value.strip()):
                raise ValueError("Invalid currency")
            result[key] = value.strip().upper()
        elif key == "record_id":
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value.strip()):
                raise ValueError("Invalid record identifier")
            result[key] = value.strip()
        elif key == "task":
            if value != "run_demo_tests":
                raise ValueError("Only the inert run_demo_tests task exists")
            result[key] = value
        else:
            if len(value) > 256 or any(ord(c) < 32 for c in value):
                raise ValueError("Invalid demo content")
            result[key] = value
    return {"actor": actor, "tool": raw["tool"], "kind": kind, "arguments": result,
            "profile_hash": config["profile_hash"]}
