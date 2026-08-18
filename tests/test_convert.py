"""Converter tests (ByaML-002): from_terraform, from_evaluation."""

import json

import pytest

from byaml import validate
from byaml.convert import from_evaluation, from_terraform


def test_from_terraform_basic(tmp_path):
    plan = {
        "planned_values": {
            "root_module": {
                "resources": [
                    {
                        "address": "aws_lambda_function.payments",
                        "type": "aws_lambda_function",
                        "name": "payments",
                        "values": {"runtime": "python3.11", "region": "us-east-1"},
                        "depends_on": ["aws_dynamodb_table.orders"],
                    },
                    {
                        "address": "aws_dynamodb_table.orders",
                        "type": "aws_dynamodb_table",
                        "name": "orders",
                        "values": {"region": "us-east-1"},
                    },
                ]
            }
        }
    }
    p = tmp_path / "tfplan.json"
    p.write_text(json.dumps(plan))

    g = from_terraform(str(p), account="279624932954")
    types = {n.type for n in g.nodes}
    assert types == {"aws.lambda", "aws.dynamodb"}
    assert len(g.edges) == 1
    assert g.edges[0].from_ == "aws_lambda_function.payments"
    assert g.edges[0].to == "aws_dynamodb_table.orders"
    assert g.edges[0].type == "depends_on"
    ok, _ = validate(g)
    assert ok


def test_from_terraform_unknown_type_prefix():
    plan = {
        "planned_values": {
            "root_module": {
                "resources": [{"address": "google_storage_bucket.x", "type": "google_storage_bucket", "name": "x"}]
            }
        }
    }
    p = json.dumps(plan)
    # write via tmp
    import tempfile, os

    fd, path = tempfile.mkstemp(suffix=".json")
    os.write(fd, p.encode())
    os.close(fd)
    try:
        g = from_terraform(path)
        assert g.nodes[0].type == "terraform.google_storage_bucket"
    finally:
        os.remove(path)


def test_from_evaluation_aggregates_findings():
    findings = [
        {"resource_id": "db", "resource_type": "aws.dynamodb", "severity": "high", "policy": "encryption"},
        {"resource_id": "db", "resource_type": "aws.dynamodb", "severity": "medium", "policy": "no-unused"},
        {"resource_id": "fn", "resource_type": "aws.lambda", "severity": "low", "policy": "tags", "related_to": "db"},
    ]
    g = from_evaluation(findings, cost_map={"db": 41.7}, eval_id="e1")
    db = next(n for n in g.nodes if n.id == "db")
    assert db.findings.count == 2
    assert db.findings.worst == "high"
    assert db.cost.monthly == 41.7
    assert len(g.edges) == 1
    ok, _ = validate(g)
    assert ok
