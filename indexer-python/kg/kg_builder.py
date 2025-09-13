import json
import csv
import os
from pathlib import Path
from typing import Dict, Any, List, Iterable

# KG Builder for Windchill API index (JSONL)
# Generates:
#  - kg_out/nodes.csv, kg_out/relationships.csv (Neo4j-ready)
#  - kg_out/knowledge_graph.json (nodes + edges JSON)
#  - kg_out/kg_schema.json (JSON schema for nodes/edges)
# Default runs in WTPart-focused subset mode for faster validation. Pass --scope full for the full corpus.

ROOT = Path(__file__).resolve().parents[2]  # project root (winAgent)
INPUT_JSONL = ROOT / "windchill_api_index.jsonl"
OUT_DIR = ROOT / "kg_out"

NODE_LABEL_PACKAGE = "Package"
NODE_LABEL_CLASS = "Class"
NODE_LABEL_METHOD = "Method"

EDGE_PKG_CONTAINS = "PACKAGE_CONTAINS"
EDGE_DECLARES_METHOD = "DECLARES_METHOD"
EDGE_RETURNS = "RETURNS"
EDGE_PARAM_OF_TYPE = "PARAM_OF_TYPE"


def read_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def ensure_out_dir():
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def node_id_for_package(pkg: str) -> str:
    return f"pkg:{pkg}"


def node_id_for_class(pkg: str, cls: str) -> str:
    return f"class:{pkg}.{cls}"


def node_id_for_method(rec_id: str) -> str:
    return f"method:{rec_id}"


def add_node(nodes: Dict[str, Dict[str, Any]], node_id: str, label: str, **props):
    if node_id not in nodes:
        nodes[node_id] = {
            "id": node_id,
            "label": label,
            **props,
        }


def add_edge(edges: List[Dict[str, Any]], start_id: str, end_id: str, rel_type: str, **props):
    edges.append({
        "start": start_id,
        "end": end_id,
        "type": rel_type,
        "props": props or {},
    })


def type_mentions_wtpart(type_str: str) -> bool:
    t = (type_str or "").lower()
    return "wt.part.wtpart" in t or t == "wtpart"


def build_graph(scope: str = "subset", verbose: bool = False, progress_interval: int = 0, status_file: Path = None) -> Dict[str, Any]:
    import time
    from datetime import datetime

    def write_status(processed: int, nodes_count: int, edges_count: int, finished: bool = False):
        if not status_file:
            return
        status = {
            "pid": os.getpid(),
            "scope": scope,
            "started_at": started_at,
            "elapsed_sec": round(time.time() - t0, 3),
            "processed_records": processed,
            "nodes": nodes_count,
            "edges": edges_count,
            "finished": finished,
            "out_dir": str(OUT_DIR),
            "input": str(INPUT_JSONL),
        }
        try:
            with open(status_file, "w", encoding="utf-8") as sf:
                json.dump(status, sf, ensure_ascii=False)
        except Exception:
            # best effort only
            pass

    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []

    include_all = scope == "full"

    # progress tracking
    t0 = time.time()
    started_at = datetime.now().isoformat()
    processed = 0
    # initial status
    write_status(0, 0, 0, finished=False)

    for rec in read_jsonl(INPUT_JSONL):
        processed += 1
        pkg = rec.get("package", "")
        cls = rec.get("class", "")
        meth = rec.get("method", "")
        rec_id = rec.get("id")
        signature = rec.get("signature", "")
        return_type = rec.get("return_type", "")
        params = rec.get("params", []) or []

        # Inclusion rules
        include = False
        if include_all:
            include = True
        else:
            if cls == "WTPart":
                include = True
            elif (meth == "createPart"):
                # Include createPart methods, but prefer ones that relate to WTPart via returns/params
                if type_mentions_wtpart(return_type) or any(type_mentions_wtpart(p.get("type", "")) for p in params):
                    include = True
                else:
                    # still include owning class/method so we can show example get_method("createPart") breadth
                    include = True

        if not include or not rec_id:
            # emit progress periodically even when skipping
            if progress_interval and processed % progress_interval == 0:
                write_status(processed, len(nodes), len(edges), finished=False)
                if verbose:
                    print(f"[progress] processed={processed} nodes={len(nodes)} edges={len(edges)} (skipping record)", flush=True)
            continue

        # Package node
        if pkg:
            pkg_id = node_id_for_package(pkg)
            add_node(nodes, pkg_id, NODE_LABEL_PACKAGE, name=pkg, qualifiedName=pkg, package=pkg, kind=NODE_LABEL_PACKAGE)
        else:
            pkg_id = None

        # Class node
        if pkg and cls:
            class_qn = f"{pkg}.{cls}"
        else:
            class_qn = cls or ""
        if cls:
            class_id = node_id_for_class(pkg or "", cls)
            add_node(
                nodes,
                class_id,
                NODE_LABEL_CLASS,
                name=cls,
                qualifiedName=class_qn,
                package=pkg,
                kind=NODE_LABEL_CLASS,
                extras={
                    "superclass": rec.get("superclass"),
                    "interfaces": rec.get("interfaces", []),
                },
            )
        else:
            class_id = None

        # Method node
        method_id = node_id_for_method(rec_id)
        add_node(
            nodes,
            method_id,
            NODE_LABEL_METHOD,
            name=meth,
            qualifiedName=signature or meth,
            package=pkg,
            kind=NODE_LABEL_METHOD,
            extras={
                "return_type": return_type,
                "params": params,
                "exceptions": rec.get("exceptions", []),
                "source_path": rec.get("source_path"),
                "doc_summary": rec.get("doc_summary"),
            },
        )

        # Edges
        if pkg_id and class_id:
            add_edge(edges, pkg_id, class_id, EDGE_PKG_CONTAINS)
        if class_id:
            add_edge(edges, class_id, method_id, EDGE_DECLARES_METHOD)

        # RETURNS edge to WTPart class if applicable (subset)
        if include_all:
            # try to link return type to a class node if present
            if return_type:
                rt = return_type.split()[-1]
                simple = rt.split(".")[-1]
                # conservative: only link if target node exists
                target_id = None
                for nid, n in nodes.items():
                    if n["label"] == NODE_LABEL_CLASS and (n.get("name") == simple or n.get("qualifiedName") == rt):
                        target_id = nid
                        break
                if target_id:
                    add_edge(edges, method_id, target_id, EDGE_RETURNS)
        else:
            if type_mentions_wtpart(return_type):
                wtpart_id = node_id_for_class("wt.part", "WTPart")
                add_node(nodes, wtpart_id, NODE_LABEL_CLASS, name="WTPart", qualifiedName="wt.part.WTPart", package="wt.part", kind=NODE_LABEL_CLASS)
                add_edge(edges, method_id, wtpart_id, EDGE_RETURNS)

        # PARAM_OF_TYPE edges for WTPart (subset) / for full try to resolve broadly
        if include_all:
            for p in params:
                t = p.get("type", "")
                if not t:
                    continue
                rt = t.split()[-1]
                simple = rt.split(".")[-1]
                target_id = None
                for nid, n in nodes.items():
                    if n["label"] == NODE_LABEL_CLASS and (n.get("name") == simple or n.get("qualifiedName") == rt):
                        target_id = nid
                        break
                if target_id:
                    add_edge(edges, method_id, target_id, EDGE_PARAM_OF_TYPE, param=p.get("name"))
        else:
            for p in params:
                t = p.get("type", "")
                if type_mentions_wtpart(t):
                    wtpart_id = node_id_for_class("wt.part", "WTPart")
                    add_node(nodes, wtpart_id, NODE_LABEL_CLASS, name="WTPart", qualifiedName="wt.part.WTPart", package="wt.part", kind=NODE_LABEL_CLASS)
                    add_edge(edges, method_id, wtpart_id, EDGE_PARAM_OF_TYPE, param=p.get("name"))

        # periodic progress emit
        if progress_interval and processed % progress_interval == 0:
            write_status(processed, len(nodes), len(edges), finished=False)
            if verbose:
                print(f"[progress] processed={processed} nodes={len(nodes)} edges={len(edges)}", flush=True)

    # final status before returning
    write_status(processed, len(nodes), len(edges), finished=True)
    if verbose:
        dur = round(time.time() - t0, 2)
        print(f"[progress] DONE in {dur}s: processed={processed} nodes={len(nodes)} edges={len(edges)}", flush=True)

    return {"nodes": list(nodes.values()), "edges": edges}


def write_csv(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]):
    nodes_csv = OUT_DIR / "nodes.csv"
    rels_csv = OUT_DIR / "relationships.csv"

    with nodes_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id:ID", "label", "name", "qualifiedName", "package", "kind", "extras:STRING"])
        for n in nodes:
            extras = json.dumps(n.get("extras") or {})
            w.writerow([n.get("id"), n.get("label"), n.get("name"), n.get("qualifiedName"), n.get("package"), n.get("kind"), extras])

    with rels_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([":START_ID", ":END_ID", ":TYPE", "props:STRING"])
        for e in edges:
            props = json.dumps(e.get("props") or {})
            w.writerow([e.get("start"), e.get("end"), e.get("type"), props])


def write_json(graph: Dict[str, Any]):
    with (OUT_DIR / "knowledge_graph.json").open("w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False)


def write_schema():
    schema = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "Windchill KG",
        "type": "object",
        "properties": {
            "nodes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "label": {"type": "string", "enum": [NODE_LABEL_PACKAGE, NODE_LABEL_CLASS, NODE_LABEL_METHOD]},
                        "name": {"type": "string"},
                        "qualifiedName": {"type": "string"},
                        "package": {"type": "string"},
                        "kind": {"type": "string"},
                        "extras": {"type": "object"}
                    },
                    "required": ["id", "label", "name"]
                }
            },
            "edges": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "type": {"type": "string", "enum": [EDGE_PKG_CONTAINS, EDGE_DECLARES_METHOD, EDGE_RETURNS, EDGE_PARAM_OF_TYPE]},
                        "props": {"type": "object"}
                    },
                    "required": ["start", "end", "type"]
                }
            }
        },
        "required": ["nodes", "edges"]
    }
    with (OUT_DIR / "kg_schema.json").open("w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, indent=2)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Build Knowledge Graph from windchill_api_index.jsonl")
    parser.add_argument("--scope", choices=["subset", "full"], default="subset", help="subset = WTPart-focused; full = entire corpus")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose progress logging to stdout")
    parser.add_argument("--progress-interval", type=int, default=0, help="Emit progress every N records (0=disabled)")
    parser.add_argument("--status-file", type=str, default=str(OUT_DIR / "build_status.json"), help="Write build status JSON here for external trackers")
    args = parser.parse_args()

    if not INPUT_JSONL.exists():
        raise FileNotFoundError(f"Input JSONL not found: {INPUT_JSONL}")

    ensure_out_dir()
    graph = build_graph(scope=args.scope, verbose=args.verbose, progress_interval=args.progress_interval, status_file=Path(args.status_file) if args.status_file else None)
    write_csv(graph["nodes"], graph["edges"])
    write_json(graph)
    write_schema()
    print(f"KG built with {len(graph['nodes'])} nodes and {len(graph['edges'])} edges. Scope={args.scope}. Output dir: {OUT_DIR}")


if __name__ == "__main__":
    main()