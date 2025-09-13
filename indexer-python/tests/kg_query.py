#!/usr/bin/env python3
"""
kg_query.py

Given a class name (e.g., "WTDocument" or a fully-qualified name like "com.ptc.wt.doc.WTDocument"),
print key details from the generated KG:
- Fully-qualified class name
- Package (derived from FQCN)
- Declared methods (name, return type, params, exceptions)
- Other relationships if present (EXTENDS, IMPLEMENTS), if available in relationships.csv

Usage:
  python tests/kg_query.py WTDocument
  python tests/kg_query.py com.ptc.wt.doc.WTDocument
  python tests/kg_query.py --limit 1 WTDoc

By default searches in ../kg_out relative to this script.
Use --kg-path to point elsewhere.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from typing import Dict, List, Tuple, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KG_DIR = os.path.abspath(os.path.join(HERE, os.pardir, os.pardir, "kg_out"))

Node = Dict[str, str]


def load_nodes(nodes_csv: str) -> Tuple[Dict[str, Node], Dict[str, str], Dict[str, List[str]]]:
    by_id: Dict[str, Node] = {}
    fqcn_to_id: Dict[str, str] = {}
    shortname_to_ids: Dict[str, List[str]] = defaultdict(list)
    with open(nodes_csv, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            # Handle Neo4j-like headers: id:ID, extras:STRING
            nid = (
                row.get("id")
                or row.get("id:ID")
                or row.get("node_id")
                or row.get("ID")
            )
            if not nid:
                # Try fallback if first column had no header
                nid = row.get(None, [None])[0]
            if not nid:
                continue
            label = row.get("label") or row.get("kind") or ""
            name = row.get("name", "")
            qualified_name = row.get("qualifiedName") or row.get("qualified_name") or ""
            pkg = row.get("package") or ""
            extras_raw = row.get("extras") or row.get("extras:STRING") or row.get("properties") or row.get("meta")
            extras = {}
            if extras_raw:
                try:
                    extras = json.loads(extras_raw)
                except Exception:
                    # sometimes extras column can contain single quotes or be partially malformed
                    try:
                        extras = json.loads(extras_raw.replace("'", '"'))
                    except Exception:
                        extras = {"raw": extras_raw}

            node: Node = {
                "id": nid,
                "label": label,
                "name": name,
                "qualifiedName": qualified_name,
                "package": pkg,
                "extras": json.dumps(extras, ensure_ascii=False),  # store string, parse as needed
            }
            by_id[nid] = node

            # Map FQCN -> node id for Class nodes
            if (label or "").lower() == "class" and qualified_name:
                fqcn_to_id[qualified_name] = nid
                short = qualified_name.split(".")[-1]
                if "$" in short:
                    short = short.split("$")[0]
                shortname_to_ids[short].append(nid)
            else:
                # Fallback: if qualified_name looks fqcn for non-class nodes, capture short name to help discovery
                if qualified_name and "." in qualified_name:
                    short = qualified_name.split(".")[-1].split("$")[0]
                    shortname_to_ids[short].append(nid)
    return by_id, fqcn_to_id, shortname_to_ids


def load_relationships(rels_csv: str) -> List[Dict[str, str]]:
    rels: List[Dict[str, str]] = []
    with open(rels_csv, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            # Normalize field names to internal keys
            start_id = (
                row.get("start_id")
                or row.get(":START_ID")
                or row.get("from")
                or row.get("source")
                or row.get("src")
            )
            end_id = (
                row.get("end_id")
                or row.get(":END_ID")
                or row.get("to")
                or row.get("target")
                or row.get("dst")
            )
            rtype = row.get("type") or row.get(":TYPE") or row.get("label") or row.get("edge_type")
            props_raw = row.get("props") or row.get("props:STRING") or row.get("properties") or row.get("meta")
            props = {}
            if props_raw:
                try:
                    props = json.loads(props_raw)
                except Exception:
                    try:
                        props = json.loads(props_raw.replace("'", '"'))
                    except Exception:
                        props = {"raw": props_raw}
            if start_id and end_id and rtype:
                rels.append({
                    "start_id": start_id,
                    "end_id": end_id,
                    "type": rtype,
                    "props": json.dumps(props, ensure_ascii=False),
                })
    return rels


def parse_extras(extras_str: Optional[str]) -> Dict:
    if not extras_str:
        return {}
    try:
        return json.loads(extras_str)
    except Exception:
        try:
            return json.loads(extras_str.replace("'", '"'))
        except Exception:
            return {"raw": extras_str}


def find_class_ids(query: str, by_id: Dict[str, Node], fqcn_to_id: Dict[str, str], shortname_to_ids: Dict[str, List[str]], limit: int = 5) -> List[str]:
    q = query.strip()
    # 1) exact FQCN
    if "." in q and q in fqcn_to_id:
        return [fqcn_to_id[q]]

    # 2) case-insensitive exact short name
    for short, ids in shortname_to_ids.items():
        if short.lower() == q.lower():
            # Prefer Class nodes first
            class_ids = [i for i in ids if (by_id.get(i, {}).get("label", "").lower() == "class")]
            others = [i for i in ids if i not in class_ids]
            ordered = class_ids + others
            return ordered[:limit]

    # 3) case-insensitive contains in qualifiedName or name for Class nodes
    matches: List[Tuple[str, float]] = []  # (id, score)
    ql = q.lower()
    for nid, node in by_id.items():
        if (node.get("label") or "").lower() != "class":
            continue
        fqcn = node.get("qualifiedName") or ""
        simple = node.get("name") or ""
        hay = (fqcn or simple).lower()
        if ql in hay:
            # simple score: shorter distance preferred
            score = len(hay) - hay.find(ql)
            matches.append((nid, score))
    matches.sort(key=lambda x: x[1])
    return [nid for nid, _ in matches[:limit]]


def summarize_class(class_id: str, by_id: Dict[str, Node], rels: List[Dict[str, str]]) -> Dict:
    node = by_id[class_id]
    extras = parse_extras(node.get("extras"))
    fqcn = node.get("qualifiedName") or re.sub(r"^(class:)", "", node.get("name", ""))
    package = node.get("package") or (".".join(fqcn.split(".")[:-1]) if fqcn and "." in fqcn else None)

    declared_methods: List[Dict] = []
    supers: List[str] = []
    interfaces: List[str] = []

    # Collect relationships out of this class
    for r in rels:
        if r["start_id"] != class_id:
            continue
        rtype = r["type"]
        end = by_id.get(r["end_id"])  # may be None
        if rtype == "DECLARES_METHOD":
            if end and (end.get("label", "").lower() == "method"):
                mex = parse_extras(end.get("extras"))
                mname = end.get("name", "")
                declared_methods.append({
                    "name": mname,
                    "return_type": mex.get("return_type"),
                    "params": mex.get("params", []),
                    "exceptions": mex.get("exceptions", []),
                    "doc": mex.get("doc_summary") or mex.get("doc") or "",
                    "source": mex.get("source_path") or mex.get("source") or "",
                })
        elif rtype in ("EXTENDS", "IMPLEMENTS"):
            if end:
                efqcn = end.get("qualifiedName")
                if rtype == "EXTENDS" and efqcn:
                    supers.append(efqcn)
                elif rtype == "IMPLEMENTS" and efqcn:
                    interfaces.append(efqcn)

    # sort methods by simple name then param count
    def method_key(m: Dict) -> Tuple[str, int]:
        n = m.get("name", "")
        # strip prefix like "method:Class_m_12345" -> take after 'method:' (not needed for nodes-based)
        n = re.sub(r"^method:", "", n)
        base = n.split("_")[0]
        return base, len(m.get("params", []))

    declared_methods.sort(key=method_key)

    return {
        "fqcn": fqcn,
        "package": package,
        "superclass": supers[0] if supers else None,
        "interfaces": interfaces,
        "methods": declared_methods,
    }


def print_summary(summary: Dict, max_methods: int = 25) -> None:
    print(f"Class: {summary.get('fqcn')}")
    if summary.get("package"):
        print(f"Package: {summary['package']}")
    if summary.get("superclass"):
        print(f"Extends: {summary['superclass']}")
    if summary.get("interfaces"):
        print("Implements:")
        for i in summary["interfaces"]:
            print(f"  - {i}")

    methods = summary.get("methods", [])
    if not methods:
        print("No declared methods found.")
        return

    print(f"\nDeclared methods (showing up to {max_methods}):")
    for i, m in enumerate(methods[:max_methods], 1):
        # try to format params nicely
        params = m.get("params") or []
        if isinstance(params, list):
            pstrs = []
            for p in params:
                if isinstance(p, dict):
                    pstrs.append(f"{p.get('type','?')} {p.get('name','arg')}")
                else:
                    pstrs.append(str(p))
            sig = ", ".join(pstrs)
        else:
            sig = str(params)
        rtype = m.get("return_type") or "void"
        display_name = re.sub(r"^method:", "", m.get("name", ""))
        print(f"  {i}. {rtype} {display_name}({sig})")
        if m.get("exceptions"):
            print(f"     throws: {', '.join(m['exceptions'])}")
        if m.get("source"):
            print(f"     src: {m['source']}")
        if m.get("doc"):
            # print only first line of doc
            doc_line = str(m["doc"]).splitlines()[0].strip()
            if doc_line:
                print(f"     doc: {doc_line}")


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Query KG for class details by name")
    p.add_argument("query", help="Class name or FQCN to search (e.g., WTDocument or com.ptc.wt.doc.WTDocument)")
    p.add_argument("--kg-path", default=DEFAULT_KG_DIR, help="Path to kg_out directory (default: %(default)s)")
    p.add_argument("--limit", type=int, default=3, help="Max number of class matches to show")
    p.add_argument("--max-methods", type=int, default=25, help="Max methods to display per class")
    args = p.parse_args(argv)

    kg_dir = os.path.abspath(args.kg_path)
    nodes_csv = os.path.join(kg_dir, "nodes.csv")
    rels_csv = os.path.join(kg_dir, "relationships.csv")

    if not os.path.isfile(nodes_csv) or not os.path.isfile(rels_csv):
        print(f"Could not find KG files at: {kg_dir}")
        print(f"Expected: nodes.csv and relationships.csv")
        return 2

    by_id, fqcn_to_id, shortname_to_ids = load_nodes(nodes_csv)
    rels = load_relationships(rels_csv)

    def build_method_decl_map(rels: List[Dict[str, str]]) -> Dict[str, str]:
        # method_id -> declaring_class_id
        m2c: Dict[str, str] = {}
        for r in rels:
            if r.get("type") == "DECLARES_METHOD":
                m2c[r.get("end_id")] = r.get("start_id")
        return m2c
    
    def find_methods_by_token(query: str, by_id: Dict[str, Node], rels: List[Dict[str, str]], limit: int = 50) -> List[Dict]:
        ql = query.lower()
        m2c = build_method_decl_map(rels)
        results: List[Tuple[Dict, int]] = []
        for nid, node in by_id.items():
            label = (node.get("label") or "").lower()
            name = node.get("name", "")
            if not (label == "method" or name.startswith("method:")):
                continue
            mex = parse_extras(node.get("extras"))
            rtype = str(mex.get("return_type") or "").lower()
            params = mex.get("params") or []
            param_types = []
            if isinstance(params, list):
                for p in params:
                    if isinstance(p, dict):
                        t = str(p.get("type") or "")
                        if t:
                            param_types.append(t)
                    else:
                        param_types.append(str(p))
            hay_name = name.lower()
            hay_params = " ".join(param_types).lower()
            match = (ql in hay_name) or (ql in rtype) or (ql in hay_params)
            if match:
                # score: prioritize exact name hit, then return/param hits
                score = 0
                if ql in hay_name:
                    score -= 10
                if ql in rtype:
                    score -= 5
                if ql in hay_params:
                    score -= 3
                results.append(({
                    "id": nid,
                    "name": name,
                    "return_type": mex.get("return_type") or "void",
                    "params": mex.get("params", []),
                    "exceptions": mex.get("exceptions", []),
                    "doc": mex.get("doc_summary") or mex.get("doc") or "",
                    "source": mex.get("source_path") or mex.get("source") or "",
                    "decl_class_id": m2c.get(nid),
                }, score))
        results.sort(key=lambda x: x[1])
        return [r for r, _ in results[:limit]]
    
    def print_method_hits(methods: List[Dict], by_id: Dict[str, Node], max_methods: int = 25) -> None:
        if not methods:
            print("No related methods found.")
            return
        print(f"Related methods (showing up to {max_methods}):")
        for i, m in enumerate(methods[:max_methods], 1):
            params = m.get("params") or []
            if isinstance(params, list):
                pstrs = []
                for p in params:
                    if isinstance(p, dict):
                        pstrs.append(f"{p.get('type','?')} {p.get('name','arg')}")
                    else:
                        pstrs.append(str(p))
                sig = ", ".join(pstrs)
            else:
                sig = str(params)
            rtype = m.get("return_type") or "void"
            display_name = re.sub(r"^method:", "", m.get("name", ""))
            # declaring class fqcn if available
            dcls = None
            dcls_node = by_id.get(m.get("decl_class_id")) if m.get("decl_class_id") else None
            if dcls_node:
                dcls = dcls_node.get("qualifiedName") or re.sub(r"^class:", "", dcls_node.get("name", ""))
            else:
                # fallback: textual class id like "class:com.foo.Bar"
                dkey = m.get("decl_class_id")
                if isinstance(dkey, str) and dkey.startswith("class:"):
                    dcls = dkey.split(":", 1)[1]
            if dcls:
                print(f"  {i}. {rtype} {display_name}({sig})  [in {dcls}]")
            else:
                print(f"  {i}. {rtype} {display_name}({sig})")
            if m.get("exceptions"):
                print(f"     throws: {', '.join(m['exceptions'])}")
            if m.get("source"):
                print(f"     src: {m['source']}")
            if m.get("doc"):
                doc_line = str(m["doc"]).splitlines()[0].strip()
                if doc_line:
                    print(f"     doc: {doc_line}")

    # ---- Relationship-driven helpers ----
    def _parse_node_key(key: str) -> Tuple[str, str]:
        # returns (kind, value) e.g., ("class", "com.foo.Bar") or ("method", "Foo_bar_123")
        if not isinstance(key, str):
            return ("", "")
        if ":" in key:
            kind, val = key.split(":", 1)
            return (kind, val)
        return ("", key)

    def find_class_ids_from_relationships(query: str, rels: List[Dict[str, str]], limit: int = 5) -> List[str]:
        ql = query.lower()
        seen = []
        got = set()
        for r in rels:
            for endpoint in (r.get("start_id"), r.get("end_id")):
                kind, val = _parse_node_key(endpoint)
                if kind == "class" and ql in val.lower():
                    if endpoint not in got:
                        got.add(endpoint)
                        seen.append(endpoint)
                        if len(seen) >= limit:
                            return seen
        return seen

    def _build_sig_from_rels(method_key: str, rels: List[Dict[str, str]]) -> Tuple[str, List[Dict[str, str]]]:
        # returns (return_type_fqcn or "void", params list of dicts {type,name})
        rtype = "void"
        params: List[Dict[str, str]] = []
        # temp map param name -> type for ordering
        pmap: Dict[str, str] = {}
        for r in rels:
            if r.get("start_id") != method_key:
                continue
            rtype_name = r.get("type")
            if rtype_name == "RETURNS":
                ek = r.get("end_id") or ""
                k, v = _parse_node_key(ek)
                if k == "class" and v:
                    rtype = v
            elif rtype_name == "PARAM_OF_TYPE":
                ek = r.get("end_id") or ""
                k, v = _parse_node_key(ek)
                if k == "class" and v:
                    props = parse_extras(r.get("props"))
                    pname = props.get("param") or "arg?"
                    pmap[pname] = v
        # order params by arg index if possible
        def pkey(n: str) -> Tuple[int, str]:
            m = re.match(r"arg(\d+)", n)
            return (int(m.group(1)) if m else 1_000_000, n)
        for pname in sorted(pmap.keys(), key=pkey):
            params.append({"type": pmap[pname], "name": pname})
        return rtype, params

    def summarize_class_from_rels(class_key: str, rels: List[Dict[str, str]]) -> Dict:
        # derive fqcn from key like "class:com.foo.Bar"
        _, fqcn = _parse_node_key(class_key)
        package = ".".join(fqcn.split(".")[:-1]) if "." in fqcn else None
        declared_methods: List[Dict] = []
        supers: List[str] = []
        interfaces: List[str] = []
        for r in rels:
            if r.get("start_id") != class_key:
                continue
            rtype = r.get("type")
            if rtype == "DECLARES_METHOD":
                mkey = r.get("end_id")
                rtype_s, params = _build_sig_from_rels(mkey, rels)
                declared_methods.append({
                    "name": mkey,
                    "return_type": rtype_s,
                    "params": params,
                    "exceptions": [],
                    "doc": "",
                    "source": "",
                })
            elif rtype in ("EXTENDS", "IMPLEMENTS"):
                _, target = _parse_node_key(r.get("end_id"))
                if rtype == "EXTENDS" and target:
                    supers.append(target)
                elif rtype == "IMPLEMENTS" and target:
                    interfaces.append(target)
        # sort methods similar to nodes-based summary
        def method_key(m: Dict) -> Tuple[str, int]:
            n = re.sub(r"^method:", "", m.get("name", ""))
            base = n.split("_")[0]
            return base, len(m.get("params", []))
        declared_methods.sort(key=method_key)
        return {
            "fqcn": fqcn,
            "package": package,
            "superclass": supers[0] if supers else None,
            "interfaces": interfaces,
            "methods": declared_methods,
        }

    def find_methods_by_token_in_rels(query: str, rels: List[Dict[str, str]], limit: int = 50) -> List[Dict]:
        ql = query.lower()
        # collect all method keys that include the token
        mkeys = set()
        for r in rels:
            for endpoint in (r.get("start_id"), r.get("end_id")):
                k, v = _parse_node_key(endpoint)
                if k == "method" and ql in v.lower():
                    mkeys.add(endpoint)
        # map method -> declaring class via DECLARES_METHOD
        decl_map: Dict[str, str] = {}
        for r in rels:
            if r.get("type") == "DECLARES_METHOD":
                decl_map[r.get("end_id")] = r.get("start_id")
        results: List[Tuple[Dict, int]] = []
        for mk in mkeys:
            rtype_s, params = _build_sig_from_rels(mk, rels)
            # simple scoring: shorter name wins
            score = len(mk)
            results.append(({
                "id": mk,
                "name": mk,
                "return_type": rtype_s,
                "params": params,
                "exceptions": [],
                "doc": "",
                "source": "",
                "decl_class_id": decl_map.get(mk),
            }, score))
        results.sort(key=lambda x: x[1])
        return [r for r, _ in results[:limit]]

    class_ids = find_class_ids(args.query, by_id, fqcn_to_id, shortname_to_ids, limit=args.limit)
    if not class_ids:
        # Try relationship-driven class discovery
        class_keys = find_class_ids_from_relationships(args.query, rels, limit=args.limit)
        if class_keys:
            for idx, ck in enumerate(class_keys, 1):
                summary = summarize_class_from_rels(ck, rels)
                if len(class_keys) > 1:
                    print("=" * 80)
                    print(f"Match {idx} of {len(class_keys)}")
                    print("=" * 80)
                print_summary(summary, max_methods=args.max_methods)
                if idx < len(class_keys):
                    print("\n")
            return 0

        print(f"No exact class found for: {args.query}")
        print("Searching for related methods...")
        hits = find_methods_by_token(args.query, by_id, rels, limit=args.max_methods)
        if not hits:
            # Fallback to relationships-driven method search
            hits = find_methods_by_token_in_rels(args.query, rels, limit=args.max_methods)
        print_method_hits(hits, by_id, max_methods=args.max_methods)
        return 1

    for idx, cid in enumerate(class_ids, 1):
        summary = summarize_class(cid, by_id, rels)
        if len(class_ids) > 1:
            print("=" * 80)
            print(f"Match {idx} of {len(class_ids)}")
            print("=" * 80)
        print_summary(summary, max_methods=args.max_methods)
        if idx < len(class_ids):
            print("\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())