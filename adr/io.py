import json
from pathlib import Path

import yaml

from adr.models import Project

MAX_BYTES = 1_048_576


class UniqueLoader(yaml.SafeLoader):
    """Reject ambiguous duplicate keys and aliases in user-supplied YAML."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are not supported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(k, deep=deep) for k, _ in node.value]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate YAML/JSON keys")
        return super().construct_mapping(node, deep=deep)


def loads(text: str):
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Project exceeds 1 MiB")
    try:
        return Project.model_validate(yaml.load(text, Loader=UniqueLoader))
    except (yaml.YAMLError, RecursionError, TypeError) as exc:
        raise ValueError("Invalid project YAML/JSON") from exc


def load(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Project exceeds 1 MiB")
    return loads(data.decode("utf-8-sig"))


def dumps(project, format="json"):
    data = project.model_dump(mode="json")
    if format == "yaml":
        return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    return json.dumps(data, ensure_ascii=False, indent=2)
