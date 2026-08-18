"""CLI tests (ByaML-002)."""

import json

from byaml.cli import main


def test_cli_validate_ok(tmp_path):
    p = tmp_path / "graph.byaml"
    p.write_text(
        "version: '0.4'\nnodes:\n  - {id: api, type: aws.apigateway}\n  - {id: fn, type: aws.lambda}\nedges:\n  - {from: api, to: fn, type: invokes}\n"
    )
    assert main(["validate", str(p)]) == 0


def test_cli_validate_invalid(tmp_path):
    p = tmp_path / "bad.byaml"
    p.write_text("nodes: []\n")  # empty nodes -> schema violation (minItems 1 + missing version)
    assert main(["validate", str(p)]) == 1


def test_cli_convert_terraform(tmp_path):
    plan = tmp_path / "tfplan.json"
    plan.write_text(
        json.dumps(
            {
                "planned_values": {
                    "root_module": {
                        "resources": [
                            {"address": "aws_s3_bucket.x", "type": "aws_s3_bucket", "name": "x"}
                        ]
                    }
                }
            }
        )
    )
    out = tmp_path / "graph.byaml"
    assert main(["convert", "--terraform", str(plan), "-o", str(out)]) == 0
    assert out.exists()
