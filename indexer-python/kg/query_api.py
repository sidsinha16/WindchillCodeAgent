import json
from pathlib import Path
from typing import Dict, Any, List

ROOT = Path(__file__).resolve().parents[2]
KG_JSON = ROOT / "kg_out" / "knowledge_graph.json"

class KGQuery:
    def __init__(self, kg_path: Path = KG_JSON):
        with kg_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self.nodes = data.get("nodes", [])
        self.edges = data.get("edges", [])
        self._index()

    def _index(self):
        self.by_id: Dict[str, Dict[str, Any]] = {n["id"]: n for n in self.nodes}
        self.methods: List[Dict[str, Any]] = [n for n in self.nodes if n.get("label") == "Method"]
        self.classes: List[Dict[str, Any]] = [n for n in self.nodes if n.get("label") == "Class"]
        self.packages: List[Dict[str, Any]] = [n for n in self.nodes if n.get("label") == "Package"]
        # adjacency by start node
        self.out_edges: Dict[str, List[Dict[str, Any]]] = {}
        for e in self.edges:
            self.out_edges.setdefault(e["start"], []).append(e)

    # Public API
    def get_class(self, name: str) -> List[Dict[str, Any]]:
        name_low = name.lower()
        return [c for c in self.classes if c.get("name", "").lower() == name_low or c.get("qualifiedName", "").lower().endswith("." + name_low)]

    def get_method(self, name: str) -> List[Dict[str, Any]]:
        name_low = name.lower()
        return [m for m in self.methods if m.get("name", "").lower() == name_low]

    def compare_classes(self, c1: str, c2: str) -> Dict[str, Any]:
        cls1 = self.get_class(c1)
        cls2 = self.get_class(c2)
        return {
            "c1": cls1,
            "c2": cls2,
            "same_package": bool(cls1 and cls2 and cls1[0].get("package") == cls2[0].get("package")),
        }

    def trace_call(self, method_name: str) -> Dict[str, Any]:
        # trace: Package -> Class -> Method
        meths = self.get_method(method_name)
        traces = []
        for m in meths:
            # find its declaring class via incoming DECLARES_METHOD edge
            class_nodes = []
            for cid, node in self.by_id.items():
                if node.get("label") == "Class":
                    for e in self.out_edges.get(cid, []):
                        if e.get("type") == "DECLARES_METHOD" and e.get("end") == m["id"]:
                            class_nodes.append(node)
            # package via PACKAGE_CONTAINS from package to class
            pkg_nodes = []
            for c in class_nodes:
                for e in self.out_edges.get("pkg:" + (c.get("package") or ""), []):
                    if e.get("type") == "PACKAGE_CONTAINS" and e.get("end") == c["id"]:
                        pkg_nodes.append(self.by_id.get("pkg:" + (c.get("package") or "")))
            traces.append({
                "method": m,
                "class": class_nodes,
                "package": pkg_nodes,
            })
        return {"traces": traces}


if __name__ == "__main__":
    q = KGQuery()
    print("Example get_class('WTPart'):")
    print(json.dumps(q.get_class("WTPart"), indent=2))
    print("\nExample get_method('createPart'):")
    print(json.dumps(q.get_method("createPart"), indent=2))
    print("\nExample trace_call('createPart'):")
    print(json.dumps(q.trace_call("createPart"), indent=2))