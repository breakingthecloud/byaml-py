"""IO — load/dump .byaml (wire format) into a byaml.Graph."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

import yaml

from .models import Graph


def load(path: Union[str, Path]) -> Graph:
    """Load a .byaml / .yaml / .json file into a Graph (v0.4 model)."""
    p = Path(path)
    text = p.read_text()
    if p.suffix.lower() == ".json":
        raw = json.loads(text)
    else:
        raw = yaml.safe_load(text)
    return Graph.model_validate(raw)


def loads(text: str, fmt: str = "yaml") -> Graph:
    raw = yaml.safe_load(text) if fmt == "yaml" else json.loads(text)
    return Graph.model_validate(raw)


def dump(graph: Graph, path: Union[str, Path]) -> None:
    """Serialize a Graph to .byaml (YAML wire format)."""
    data = graph.model_dump(by_alias=True, exclude_none=True)
    Path(path).write_text(yaml.safe_dump(data, sort_keys=False))
    return data


def dumps(graph: Graph, fmt: str = "yaml") -> str:
    data = graph.model_dump(by_alias=True, exclude_none=True)
    if fmt == "yaml":
        return yaml.safe_dump(data, sort_keys=False)
    return json.dumps(data, indent=2)
