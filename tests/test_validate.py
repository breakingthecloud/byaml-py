"""Model roundtrip + validation tests (ByaML-002)."""

import pytest

from byaml import Graph, Node, Edge, load, validate
from byaml.convert import from_evaluation, from_terraform
from byaml.io import dumps, loads


@pytest.fixture
def minimal():
    return Graph(
        nodes=[
            Node(id="api", type="aws.apigateway", layer="edge"),
            Node(id="payments", type="aws.lambda", layer="compute"),
            Node(id="db", type="aws.dynamodb", layer="data"),
        ],
        edges=[
            Edge(from_="api", to="payments", type="invokes"),
            Edge(from_="payments", to="db", type="reads_writes"),
        ],
    )


def test_minimal_valid(minimal):
    ok, issues = validate(minimal)
    assert ok
    assert all(i.severity != "error" for i in issues)


def test_roundtrip(minimal):
    s = dumps(minimal)
    g2 = loads(s)
    ok, _ = validate(g2)
    assert ok
    assert len(g2.nodes) == 3
    assert len(g2.edges) == 2


def test_missing_version_invalid():
    data = {"nodes": [{"id": "x", "type": "aws.lambda"}]}
    ok, issues = validate(data)
    assert not ok
    assert any("version" in i.path or "version" in i.message for i in issues)


def test_unknown_type_warns():
    g = Graph(
        nodes=[Node(id="x", type="aws.not_a_real_service")],
        edges=[],
    )
    ok, issues = validate(g)
    # unknown type -> warning, not error (open catalog)
    assert ok
    assert any(i.severity == "warning" and "not in catalog" in i.message for i in issues)


def test_relationship_outside_matrix_warns():
    g = Graph(
        nodes=[
            Node(id="a", type="aws.lambda"),
            Node(id="b", type="aws.route53"),
        ],
        edges=[Edge(from_="a", to="b", type="invokes")],
    )
    ok, issues = validate(g)
    assert ok
    assert any(i.severity == "warning" and "not in matrix" in i.message for i in issues)
