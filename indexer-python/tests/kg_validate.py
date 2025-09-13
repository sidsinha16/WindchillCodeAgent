"""
Validate KG relationships (RETURNS, PARAM_OF_TYPE) against nodes metadata.

Usage examples:
  # From repo root (winAgent):
  python indexer-python/tests/kg_validate.py

  # From indexer-python folder (pass kg_out path explicitly):
  python tests/kg_validate.py "..\\kg_out"

This script checks:
- RETURNS: method return_type equals target class FQCN
- PARAM_OF_TYPE: method param "argX" type equals target class FQCN
- Existence of referenced node IDs
- Optional: flags methods with return_type "void" that still have RETURNS edges
"""

import csv
import json
import os
import sys
from collections import defaultdict
from typing import Dict, Tuple, List


def _maybe_skip_header_row(row0: List[str]) -> bool:
    """Return True if the first row looks like a header we should skip."""
    if not row0:
        return True
    first = (row0[0] or "").strip()
    # Typical node IDs start with class: or method:
    if first.startswith("class:") or first.startswith("method:"):
        return False
    return True


def load_nodes(kg_out_dir: str) -> Tuple[Dict[str, dict], Dict[str, dict]]:
    nodes_path = os.path.join(kg_out_dir, "nodes.csv")
    classes: Dict[str, dict] = {}   # id -> {"fqcn": str, "name": str, "package": str}
    methods: Dict[str, dict] = {}   # id -> {"return_type": str, "params": [...], "signature": str, "package": str}

    with open(nodes_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        first_row = next(reader, None)
        if first_row is None:
            return classes, methods
        # Skip header if present
        if _maybe_skip_header_row(first_row):
            pass
        else:
            # First row is data
            row = first_row
            node_id = row[0]
            label = row[1] if len(row) > 1 else ""
            name = row[2] if len(row) > 2 else ""
            sig_or_fqcn = row[3] if len(row) > 3 else ""
            pkg = row[4] if len(row) > 4 else ""
            extras_raw = row[6] if len(row) > 6 else "{}"
            try:
                extras = json.loads(extras_raw) if extras_raw else {}
            except Exception:
                extras = {}
            if node_id.startswith("class:") or label == "Class":
                classes[node_id] = {"fqcn": sig_or_fqcn, "name": name, "package": pkg}
            elif node_id.startswith("method:") or label == "Method":
                methods[node_id] = {
                    "return_type": extras.get("return_type"),
                    "params": extras.get("params", []),
                    "signature": sig_or_fqcn,
                    "package": pkg,
                }
        # Continue with remaining rows
        for row in reader:
            if not row:
                continue
            node_id = row[0]
            label = row[1] if len(row) > 1 else ""
            name = row[2] if len(row) > 2 else ""
            sig_or_fqcn = row[3] if len(row) > 3 else ""
            pkg = row[4] if len(row) > 4 else ""
            extras_raw = row[6] if len(row) > 6 else "{}"
            try:
                extras = json.loads(extras_raw) if extras_raw else {}
            except Exception:
                extras = {}
            if node_id.startswith("class:") or label == "Class":
                classes[node_id] = {"fqcn": sig_or_fqcn, "name": name, "package": pkg}
            elif node_id.startswith("method:") or label == "Method":
                methods[node_id] = {
                    "return_type": extras.get("return_type"),
                    "params": extras.get("params", []),
                    "signature": sig_or_fqcn,
                    "package": pkg,
                }
    return classes, methods


essential_rel_headers = (":START_ID", ":END_ID", ":TYPE", "props:STRING")


def validate_relationships(kg_out_dir: str, classes: Dict[str, dict], methods: Dict[str, dict], max_examples: int = 20):
    rels_path = os.path.join(kg_out_dir, "relationships.csv")
    issues: List[str] = []
    counts = defaultdict(int)
    returns_by_method: Dict[str, List[str]] = defaultdict(list)

    with open(rels_path, newline="", encoding="utf-8") as f:
        # relationships.csv is known to have headers like ":START_ID,:END_ID,:TYPE,props:STRING"
        reader = csv.DictReader(f)
        # Fallback if headers are missing or altered
        if not reader.fieldnames or any(h not in reader.fieldnames for h in essential_rel_headers):
            f.seek(0)
            reader = csv.reader(f)
            header = next(reader, None)
            for row in reader:
                if not row:
                    continue
                start_id, end_id, rtype = row[0], row[1], row[2]
                props_raw = row[3] if len(row) > 3 else "{}"
                try:
                    props = json.loads(props_raw)
                except Exception:
                    props = {}
                _process_edge(start_id, end_id, rtype, props, classes, methods, counts, issues, returns_by_method, max_examples)
        else:
            for row in reader:
                start_id = row.get(":START_ID")
                end_id = row.get(":END_ID")
                rtype = row.get(":TYPE")
                props_raw = row.get("props:STRING") or "{}"
                try:
                    props = json.loads(props_raw)
                except Exception:
                    props = {}
                _process_edge(start_id, end_id, rtype, props, classes, methods, counts, issues, returns_by_method, max_examples)

    # Optional: void-return methods should not have RETURNS
    for mid, meta in methods.items():
        if (meta.get("return_type") == "void") and returns_by_method.get(mid):
            counts["RETURNS_present_for_void"] += 1
            if len(issues) < max_examples:
                issues.append(f"RETURNS present for void method {mid}")

    return counts, issues


def _process_edge(start_id: str, end_id: str, rtype: str, props: dict,
                  classes: Dict[str, dict], methods: Dict[str, dict], counts: dict,
                  issues: List[str], returns_by_method: Dict[str, List[str]],
                  max_examples: int):
    if rtype == "RETURNS":
        counts["RETURNS_total"] += 1
        returns_by_method[start_id].append(end_id)
        if start_id not in methods:
            counts["RETURNS_missing_method"] += 1
            if len(issues) < max_examples:
                issues.append(f"RETURNS: missing method node {start_id}")
            return
        if end_id not in classes:
            counts["RETURNS_missing_class"] += 1
            if len(issues) < max_examples:
                issues.append(f"RETURNS: missing class node {end_id}")
            return
        method_meta = methods[start_id]
        class_meta = classes[end_id]
        m_ret = method_meta.get("return_type")
        c_fqcn = class_meta.get("fqcn")
        if not m_ret:
            counts["RETURNS_missing_return_type_in_method"] += 1
            if len(issues) < max_examples:
                issues.append(f"RETURNS: method {start_id} has no return_type but has RETURNS → {end_id}")
        elif m_ret != c_fqcn:
            counts["RETURNS_mismatch"] += 1
            if len(issues) < max_examples:
                issues.append(f"RETURNS mismatch: method {start_id} return_type={m_ret} vs class FQCN={c_fqcn}")

    elif rtype == "PARAM_OF_TYPE":
        counts["PARAM_total"] += 1
        param_name = props.get("param")
        if start_id not in methods:
            counts["PARAM_missing_method"] += 1
            if len(issues) < max_examples:
                issues.append(f"PARAM_OF_TYPE: missing method node {start_id}")
            return
        if end_id not in classes:
            counts["PARAM_missing_class"] += 1
            if len(issues) < max_examples:
                issues.append(f"PARAM_OF_TYPE: missing class node {end_id}")
            return
        if not param_name:
            counts["PARAM_missing_param_name"] += 1
            if len(issues) < max_examples:
                issues.append(f"PARAM_OF_TYPE: missing param name in edge props for {start_id} → {end_id}")
            return
        method_meta = methods[start_id]
        class_meta = classes[end_id]
        c_fqcn = class_meta.get("fqcn")
        params = method_meta.get("params", []) or []
        found = False
        for p in params:
            if p.get("name") == param_name:
                found = True
                if p.get("type") != c_fqcn:
                    counts["PARAM_mismatch"] += 1
                    if len(issues) < max_examples:
                        issues.append(
                            f"PARAM_OF_TYPE mismatch: {start_id}.{param_name} type={p.get('type')} vs class FQCN={c_fqcn}"
                        )
                break
        if not found:
            counts["PARAM_param_not_found"] += 1
            if len(issues) < max_examples:
                issues.append(f"PARAM_OF_TYPE: param '{param_name}' not found in method {start_id} params")


def main():
    kg_out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "kg_out")
    if not os.path.isdir(kg_out_dir):
        print(f"KG output directory not found: {kg_out_dir}")
        sys.exit(1)

    nodes_path = os.path.join(kg_out_dir, "nodes.csv")
    rels_path = os.path.join(kg_out_dir, "relationships.csv")
    print(f"Loading nodes from: {nodes_path}")
    print(f"Loading relationships from: {rels_path}")

    classes, methods = load_nodes(kg_out_dir)
    print(f"Loaded {len(classes)} classes, {len(methods)} methods")

    counts, issues = validate_relationships(kg_out_dir, classes, methods, max_examples=20)

    print("\nSummary:")
    for k in sorted(counts.keys()):
        print(f"  {k}: {counts[k]}")
    print(f"\nTotal issues (showing up to 20): {len(issues)}")
    for i, msg in enumerate(issues, 1):
        print(f"  {i}. {msg}")

    if not issues:
        print("\nOK: No issues found for RETURNS and PARAM_OF_TYPE checks.")


if __name__ == "__main__":
    main()