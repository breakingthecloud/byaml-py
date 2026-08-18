"""BYaML Architecture Graph v0.4 — pydantic models (graph-first).

One model that nan-graph consumes as the engine. `.byaml` is just the wire format.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Layer = Literal[
    "edge", "networking", "compute", "data", "storage", "security", "integration", "observability", "other"
]

Source = Literal["sofe", "terraform", "cdk", "cloudformation", "manual", "aws"]


class Cost(BaseModel):
    monthly: Optional[float] = None
    currency: str = "USD"
    tags: Optional[dict[str, float]] = None


class Findings(BaseModel):
    count: int = 0
    worst: Optional[str] = None
    policies: list[str] = Field(default_factory=list)


class GeneratedFrom(BaseModel):
    source: Source
    eval_id: Optional[str] = None
    account: Optional[str] = None
    scanned_at: Optional[str] = None
    provider: Optional[str] = None


class Node(BaseModel):
    id: str
    type: str
    layer: Optional[Layer] = None
    region: Optional[str] = None
    account: Optional[str] = None
    label: Optional[str] = None
    cost: Optional[Cost] = None
    findings: Optional[Findings] = None
    owner: Optional[str] = None
    attributes: Optional[dict[str, Any]] = None


class Edge(BaseModel):
    from_: str = Field(alias="from")
    to: str
    type: Optional[str] = None
    label: Optional[str] = None
    weight: Optional[float] = None

    model_config = {"populate_by_name": True}


class CostChain(BaseModel):
    path: list[str]
    monthly: Optional[float] = None


class Insights(BaseModel):
    spof: list[str] = Field(default_factory=list)
    blast_radius: dict[str, list[str]] = Field(default_factory=dict)
    cost_chains: list[CostChain] = Field(default_factory=list)


class Graph(BaseModel):
    version: str = "0.4"
    id: Optional[str] = None
    generated_from: Optional[GeneratedFrom] = None
    nodes: list[Node] = Field(min_length=1)
    edges: list[Edge] = Field(default_factory=list)
    insights: Optional[Insights] = None
