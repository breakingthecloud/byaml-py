"""Validation — JSON Schema (pydantic) + catalog types + relationship matrix.

Aligns with ByaML-002 goals:
- pydantic models validate structure
- catalog.yaml validates `type` (WARNING if unknown, strict flag for ERROR)
- relationships.yaml validates edge from/to/type (WARNING if outside matrix)
"""

from __future__ import annotations

import json
import os
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from .models import Graph

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


class ValidationIssue:
    def __init__(self, severity: str, path: str, message: str):
        self.severity = severity  # "error" | "warning"
        self.path = path
        self.message = message

    def __repr__(self) -> str:
        return f"[{self.severity.upper()}] {self.path}: {self.message}"


def _load_yaml(path: str) -> Any:
    with open(path) as f:
        return yaml.safe_load(f)


def _load_json(path: str) -> Any:
    with open(path) as f:
        return json.load(f)


def load_catalog(path: str | None = None) -> dict[str, Any]:
    p = path or os.path.join(_DATA_DIR, "catalog.yaml")
    data = _load_yaml(p)
    return {c["type"]: c for c in data.get("components", [])}


def load_relationships(path: str | None = None) -> dict[str, Any]:
    p = path or os.path.join(_DATA_DIR, "relationships.yaml")
    data = _load_yaml(p)
    # matrix: from_type -> {to_type: set(allowed rel types)}
    matrix: dict[str, dict[str, set[str]]] = {}
    for r in data.get("relationships", []):
        from_t = r["from"]
        to_list = r["to"] if isinstance(r["to"], list) else [r["to"]]
        for to_t in to_list:
            matrix.setdefault(from_t, {}).setdefault(to_t, set()).update(r["type"])
    return {
        "rel_types": set(data.get("rel_types", [])),
        "matrix": matrix,
    }


def validate(graph: Graph | dict[str, Any], schema: str = "v0.4") -> tuple[bool, list[ValidationIssue]]:
    """Validate a Graph (or dict) against v0.4 model + catalog + relationships.

    Returns (ok, issues). `ok` is False if any ERROR; warnings are non-fatal.
    """
    issues: list[ValidationIssue] = []

    if isinstance(graph, dict):
        raw = graph
        try:
            graph = Graph.model_validate(raw)
        except Exception as e:  # pydantic ValidationError
            issues.append(ValidationIssue("error", "$", f"pydantic model error: {e}"))
            return False, issues
    else:
        raw = graph.model_dump(by_alias=True, exclude_none=True)

    # JSON Schema check (draft 2020-12)
    schema_path = os.path.join(_DATA_DIR, "graph-v0.4.schema.json")
    js = _load_json(schema_path)
    validator = Draft202012Validator(js)
    for err in sorted(validator.iter_errors(raw), key=lambda e: list(e.path)):
        issues.append(
            ValidationIssue("error", "/".join(str(p) for p in err.path) or "$", err.message)
        )

    # Catalog type check (WARNING for unknown, to keep catalog open)
    catalog = load_catalog()
    aliases = _load_yaml(os.path.join(_DATA_DIR, "catalog.yaml")).get("aliases", {})
    for i, node in enumerate(graph.nodes):
        t = node.type
        canonical = aliases.get(t, t)
        if canonical not in catalog:
            issues.append(
                ValidationIssue("warning", f"nodes[{i}]", f"unknown type '{t}' not in catalog.yaml")
            )

    # Relationship matrix check (WARNING if outside)
    rel = load_relationships()
    matrix = rel["matrix"]
    for i, edge in enumerate(graph.edges):
        etype = edge.type or "depends_on"
        if etype not in rel["rel_types"]:
            issues.append(
                ValidationIssue("warning", f"edges[{i}]", f"unknown relType '{etype}'")
            )
        # find from-node type
        from_type = None
        to_type = None
        by_id = {n.id: n for n in graph.nodes}
        if edge.from_ in by_id:
            from_type = aliases.get(by_id[edge.from_].type, by_id[edge.from_].type)
        if edge.to in by_id:
            to_type = aliases.get(by_id[edge.to].type, by_id[edge.to].type)
        if from_type and to_type:
            allowed = matrix.get(from_type, {}).get(to_type, set())
            if not allowed:
                issues.append(
                    ValidationIssue(
                        "warning",
                        f"edges[{i}]",
                        f"relationship '{from_type}→{to_type}' not in matrix",
                    )
                )

    errors = [i for i in issues if i.severity == "error"]
    return len(errors) == 0, issues
