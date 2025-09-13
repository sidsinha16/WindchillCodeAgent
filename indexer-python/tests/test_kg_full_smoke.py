import csv
import json
from pathlib import Path
import sys
import pytest

# Paths to top-level kg_out
TEST_FILE = Path(__file__).resolve()
ROOT = TEST_FILE.parents[2]
PY_SRC = ROOT / "indexer-python"
KG_DIR = ROOT / "kg_out"
NODES_P = KG_DIR / "nodes.csv"
RELS_P = KG_DIR / "relationships.csv"
KG_JSON_P = KG_DIR / "knowledge_graph.json"

if str(PY_SRC) not in sys.path:
    sys.path.insert(0, str(PY_SRC))


def load_nodes_rels():
    with NODES_P.open("r", encoding="utf-8") as f:
        nodes = list(csv.DictReader(f))
    with RELS_P.open("r", encoding="utf-8") as f:
        rels = list(csv.DictReader(f))
    return nodes, rels


def is_full_build(nodes):
    # Heuristic: full build should have far more nodes than the subset
    return len(nodes) >= 500


@pytest.mark.skipif(not KG_JSON_P.exists(), reason="KG JSON not found")
def test_full_graph_smoke_metrics():
    nodes, rels = load_nodes_rels()
    if not is_full_build(nodes):
        pytest.skip("Full build not detected; skip full-graph tests")
    assert len(nodes) > 1000, "Expected >1000 nodes for full graph"
    assert len(rels) > len(nodes), "Edges should exceed nodes in full graph"


@pytest.mark.skipif(not KG_JSON_P.exists(), reason="KG JSON not found")
def test_method_declarations_and_package_distribution():
    nodes, rels = load_nodes_rels()
    if not is_full_build(nodes):
        pytest.skip("Full build not detected; skip full-graph tests")

    by_id = {n["id:ID"]: n for n in nodes}
    # Unique packages
    packages = {n["id:ID"] for n in nodes if n.get("label") == "Package"}
    assert len(packages) >= 50, "Expected at least 50 packages in full graph"

    # Method declaration coverage
    methods = [n for n in nodes if n.get("label") == "Method"]
    declared = {e[":END_ID"] for e in rels if e.get(":TYPE") == "DECLARES_METHOD"}
    coverage = len([m for m in methods if m["id:ID"] in declared]) / max(1, len(methods))
    assert coverage > 0.95, f"Expected >95% methods declared by a class, got {coverage:.2%}"


@pytest.mark.skipif(not KG_JSON_P.exists(), reason="KG JSON not found")
def test_return_and_param_edges_point_to_classes():
    nodes, rels = load_nodes_rels()
    if not is_full_build(nodes):
        pytest.skip("Full build not detected; skip full-graph tests")

    by_id = {n["id:ID"]: n for n in nodes}

    returns_edges = [e for e in rels if e.get(":TYPE") == "RETURNS"]
    param_edges = [e for e in rels if e.get(":TYPE") == "PARAM_OF_TYPE"]

    # We expect some RETURNS and PARAM_OF_TYPE edges in full graph
    assert len(returns_edges) >= 10, "Expected at least 10 RETURNS edges in full graph"
    assert len(param_edges) >= 10, "Expected at least 10 PARAM_OF_TYPE edges in full graph"

    # All targets of these edge types should be Class nodes
    assert all(by_id.get(e[":END_ID"], {}).get("label") == "Class" for e in returns_edges), "RETURNS edges must end at Class nodes"
    assert all(by_id.get(e[":END_ID"], {}).get("label") == "Class" for e in param_edges), "PARAM_OF_TYPE edges must end at Class nodes"


@pytest.mark.skipif(not KG_JSON_P.exists(), reason="KG JSON not found")
def test_query_api_random_entities():
    nodes, rels = load_nodes_rels()
    if not is_full_build(nodes):
        pytest.skip("Full build not detected; skip full-graph tests")

    from kg.query_api import KGQuery
    q = KGQuery(kg_path=KG_JSON_P)

    # Pick a class and method from the KG and validate the API returns them by simple name
    classes = [n for n in nodes if n.get("label") == "Class" and n.get("name")]
    methods = [n for n in nodes if n.get("label") == "Method" and n.get("name")]

    assert classes and methods, "Full graph should contain classes and methods"

    sample_class = classes[0]
    sample_method = methods[0]

    cls_name = sample_class.get("name")
    meth_name = sample_method.get("name")

    # get_class by simple name
    cls_res = q.get_class(cls_name)
    assert cls_res, f"get_class({cls_name}) should return results"

    # get_method by simple name
    meth_res = q.get_method(meth_name)
    assert meth_res, f"get_method({meth_name}) should return results"