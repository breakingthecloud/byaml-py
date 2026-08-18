"""Convert — produce a BYaML v0.4 Graph from IaC (Terraform plan) or SOFE evaluation.

Derived, not authored: the graph is generated (scan/plan), never handwritten in prod.
Converters are one-way (v0.3 has no migration — wire format changed).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Cost, Edge, Findings, GeneratedFrom, Graph, Node

# Terraform AWS resource type prefix → BYaML canonical type
_TF_MAP = {
    "aws_lambda_function": "aws.lambda",
    "aws_apigatewayv2_api": "aws.apigateway",
    "aws_api_gateway_rest_api": "aws.apigateway",
    "aws_dynamodb_table": "aws.dynamodb",
    "aws_s3_bucket": "aws.s3",
    "aws_db_instance": "aws.rds",
    "aws_instance": "aws.ec2",
    "aws_cloudfront_distribution": "aws.cloudfront",
    "aws_sqs_queue": "aws.sqs",
    "aws_sns_topic": "aws.sns",
    "aws_cloudwatch_event_rule": "aws.eventbridge",
    "aws_cloudwatch_log_group": "aws.cloudwatch.logs",
    "aws_lb": "aws.alb",
    "aws_alb": "aws.alb",
    "aws_lb_target_group": "aws.alb",
    "aws_ecs_service": "aws.ecs",
    "aws_ecs_cluster": "aws.ecs",
    "aws_eks_cluster": "aws.eks",
    "aws_eks_node_group": "aws.eks",
    "aws_elasticache_cluster": "aws.elasticache",
    "aws_redshift_cluster": "aws.redshift",
    "aws_route53_zone": "aws.route53",
    "aws_sagemaker_endpoint": "aws.sagemaker",
    "aws_secretsmanager_secret": "aws.secretsmanager",
    "aws_iam_role": "aws.iam",
    "aws_iam_policy": "aws.iam",
    "aws_kms_key": "aws.kms",
    "aws_efs_file_system": "aws.efs",
    "aws_ebs_volume": "aws.ebs",
}


def _tf_type_to_byaml(tf_type: str) -> str:
    return _TF_MAP.get(tf_type, f"terraform.{tf_type}")


def _parse_tf_plan(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten terraform show -json planned_values.root_module resources (recursive)."""
    out: list[dict[str, Any]] = []
    root = raw.get("planned_values", {}).get("root_module", {})

    def walk(mod: dict[str, Any]) -> None:
        for r in mod.get("resources", []):
            out.append(r)
            for child in r.get("child_modules", []):
                walk(child)
        if isinstance(mod.get("root_module"), dict):
            walk(mod["root_module"])

    walk(root)
    return out


def from_terraform(plan_path: str, account: str | None = None) -> Graph:
    """Convert a `terraform show -json` plan into a BYaML v0.4 Graph."""
    raw = json.loads(Path(plan_path).read_text())
    resources = _parse_tf_plan(raw)

    nodes: list[Node] = []
    by_address: dict[str, Node] = {}
    for r in resources:
        tf_type = r.get("type", "")
        addr = r.get("address", tf_type or "unknown")
        byaml_type = _tf_type_to_byaml(tf_type)
        values = r.get("values", {}) or {}
        node = Node(
            id=addr,
            type=byaml_type,
            label=r.get("name"),
            attributes={
                "tf_type": tf_type,
                "mode": r.get("mode"),
                "region": values.get("region"),
            },
        )
        nodes.append(node)
        by_address[addr] = node

    # edges from depends_on / references
    edges: list[Edge] = []
    seen: set[tuple[str, str]] = set()
    for r in resources:
        src = r.get("address", "")
        for dep in r.get("depends_on", []) or []:
            key = (src, dep)
            if key in seen or dep not in by_address:
                continue
            seen.add(key)
            edges.append(Edge(from_=src, to=dep, type="depends_on"))

    return Graph(
        version="0.4",
        generated_from=GeneratedFrom(source="terraform", account=account, provider="aws"),
        nodes=nodes,
        edges=edges,
    )


def from_evaluation(
    findings: list[dict[str, Any]],
    cost_map: dict[str, float] | None = None,
    eval_id: str | None = None,
    account: str | None = None,
) -> Graph:
    """Build a Graph from a SOFE evaluation: findings (with resource info) + optional cost map."""
    cost_map = cost_map or {}
    nodes: list[Node] = []
    by_id: dict[str, Node] = {}
    policies_by_resource: dict[str, list[str]] = {}

    for f in findings:
        rid = f.get("resource_id") or f.get("resource") or f.get("id")
        rt = f.get("resource_type") or f.get("type")
        if not rid:
            continue
        severity = f.get("severity")
        policy = f.get("policy") or f.get("rule_id")
        if rid not in policies_by_resource:
            policies_by_resource[rid] = []
        if policy:
            policies_by_resource[rid].append(policy)
        if rid in by_id:
            continue
        node = Node(
            id=str(rid),
            type=rt,
            label=f.get("name"),
            findings=None,  # aggregated below
        )
        nodes.append(node)
        by_id[str(rid)] = node

    # Aggregate findings per node and attach cost
    for node in nodes:
        rf = [f for f in findings if (f.get("resource_id") or f.get("resource") or f.get("id")) == node.id]
        worst = None
        order = {"critical": 4, "high": 3, "medium": 2, "low": 1}
        if rf:
            worst = max((f.get("severity") for f in rf if f.get("severity")), key=lambda s: order.get(s, 0), default=None)
        node.findings = Findings(
            count=len(rf),
            worst=worst,
            policies=policies_by_resource.get(node.id, []),
        )
        monthly = cost_map.get(node.id)
        if monthly is not None:
            node.cost = Cost(monthly=monthly)

    # Optionally synthesize relationships from edge hints in findings
    edges: list[Edge] = []
    for f in findings:
        src = f.get("resource_id") or f.get("resource") or f.get("id")
        to = f.get("related_to") or f.get("target")
        rtype = f.get("rel_type") or f.get("relationship_type")
        if src and to and to in by_id and src in by_id:
            edges.append(Edge(from_=str(src), to=str(to), type=rtype or "depends_on"))

    return Graph(
        version="0.4",
        generated_from=GeneratedFrom(source="sofe", eval_id=eval_id, account=account),
        nodes=nodes,
        edges=edges,
    )
