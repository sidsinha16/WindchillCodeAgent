import csv
import json
from pathlib import Path
from typing import Set
import sys

# Paths
# The KG exports are written at the repo root: winAgent/kg_out
TEST_FILE = Path(__file__).resolve()
ROOT = TEST_FILE.parents[2]  # .../winAgent
PY_SRC = ROOT / "indexer-python"
KG_DIR = ROOT / "kg_out"
NODES_P = KG_DIR / "nodes.csv"
RELS_P = KG_DIR / "relationships.csv"
KG_JSON_P = KG_DIR / "knowledge_graph.json"
SCHEMA_P = KG_DIR / "kg_schema.json"

# Ensure the python src directory is importable for kg.query_api
if str(PY_SRC) not in sys.path:
    sys.path.insert(0, str(PY_SRC))


def load_nodes_rels():
    with NODES_P.open("r", encoding="utf-8") as f:
        nodes = list(csv.DictReader(f))
    with RELS_P.open("r", encoding="utf-8") as f:
        rels = list(csv.DictReader(f))
    return nodes, rels


def test_csv_integrity_and_headers():
    nodes, rels = load_nodes_rels()
    assert len(nodes) > 0, "nodes.csv should not be empty"
    assert len(rels) > 0, "relationships.csv should not be empty"

    # Required headers
    node_headers = set(nodes[0].keys())
    rel_headers = set(rels[0].keys())
    for h in ["id:ID", "label", "name", "extras:STRING"]:
        assert h in node_headers, f"nodes.csv missing header: {h}"
    for h in [":START_ID", ":END_ID", ":TYPE"]:
        assert h in rel_headers, f"relationships.csv missing header: {h}"

    # Unique node IDs
    ids = [n["id:ID"] for n in nodes]
    assert len(ids) == len(set(ids)), "Duplicate node IDs found"

    # Relationship endpoints exist
    idset: Set[str] = set(ids)
    missing = [e for e in rels if e[":START_ID"] not in idset or e[":END_ID"] not in idset]
    assert not missing, f"Found {len(missing)} relationships with missing endpoints"

    # Types present and plausible
    types = {e[":TYPE"] for e in rels}
    assert "PACKAGE_CONTAINS" in types, "Expected PACKAGE_CONTAINS edges"
    assert "DECLARES_METHOD" in types, "Expected DECLARES_METHOD edges"


def test_wtpart_presence():
    nodes, _ = load_nodes_rels()
    by_id = {n["id:ID"]: n for n in nodes}
    assert "class:wt.part.WTPart" in by_id, "WTPart class node should exist"
    wt = by_id["class:wt.part.WTPart"]
    assert wt["label"] == "Class"
    assert wt["name"] == "WTPart"


def test_createpart_methods_and_returns_to_wtpart():
    nodes, rels = load_nodes_rels()
    create_methods = [n for n in nodes if n.get("label") == "Method" and n.get("name") == "createPart"]
    assert len(create_methods) > 0, "Expected at least one createPart method"
    meth_ids = {m["id:ID"] for m in create_methods}
    returns_edges = [e for e in rels if e[":TYPE"] == "RETURNS" and e[":START_ID"] in meth_ids]
    assert len(returns_edges) > 0, "createPart should have RETURNS edges"
    to_wtpart = [e for e in returns_edges if e[":END_ID"] == "class:wt.part.WTPart"]
    assert len(to_wtpart) >= 1, "Expected at least one createPart to return WTPart"


def test_kg_json_schema_validates():
    from jsonschema import validate
    kg = json.loads(KG_JSON_P.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_P.read_text(encoding="utf-8"))
    validate(instance=kg, schema=schema)


def test_query_api_core_calls():
    from kg.query_api import KGQuery
    q = KGQuery(kg_path=KG_JSON_P)
    # get_class
    classes = q.get_class("WTPart")
    assert classes, "get_class('WTPart') should return at least one class"
    assert any(c.get("name") == "WTPart" or (c.get("qualifiedName") or "").endswith("wt.part.WTPart") for c in classes)
    # get_method
    methods = q.get_method("createPart")
    assert methods, "get_method('createPart') should return methods"
    # trace_call
    traces = q.trace_call("createPart").get("traces", [])
    assert traces, "trace_call('createPart') should produce traces"
    assert any(t.get("class") for t in traces), "At least one trace should include a declaring class"