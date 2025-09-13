#!/usr/bin/env python3
"""
Lightweight watcher for the Knowledge Graph build status.

- Reads kg_out/build_status.json periodically
- Prints progress summary
- Prints timestamps and sizes for key output files in kg_out

Usage:
  python kg/status_watcher.py               # follow mode (until Ctrl-C or finished)
  python kg/status_watcher.py --once        # print once and exit
  python kg/status_watcher.py --interval 2  # set polling interval seconds
  python kg/status_watcher.py --status-file C:/path/to/build_status.json
  python kg/status_watcher.py --kg-dir C:/path/to/kg_out
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

HERE = Path(__file__).resolve()
# project root (winAgent)
ROOT = HERE.parents[2]
DEFAULT_KG_DIR = ROOT / "kg_out"
DEFAULT_STATUS_FILE = DEFAULT_KG_DIR / "build_status.json"

OUTPUT_FILES = [
    "nodes.csv",
    "relationships.csv",
    "knowledge_graph.json",
    "kg_schema.json",
    "build_status.json",
]


def fmt_ts(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "-"


def stat_file(path: Path) -> Tuple[str, str]:
    try:
        st = path.stat()
        return fmt_ts(st.st_mtime), f"{st.st_size:,} bytes"
    except FileNotFoundError:
        return "missing", "-"
    except Exception:
        return "error", "-"


def read_status(path: Path) -> Optional[Dict[str, Any]]:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        # transient write, try again next tick
        return None
    except Exception:
        return None


def render_progress(status: Dict[str, Any]) -> str:
    # Minimal, robust rendering
    pid = status.get("pid")
    scope = status.get("scope")
    started_at = status.get("started_at")
    elapsed = status.get("elapsed_sec")
    processed = status.get("processed_records")
    nodes = status.get("nodes")
    edges = status.get("edges")
    finished = status.get("finished")
    out_dir = status.get("out_dir")

    parts = []
    parts.append(f"scope={scope} pid={pid} finished={finished}")
    parts.append(f"started_at={started_at} elapsed={elapsed}s")
    parts.append(f"processed={processed:,} nodes={nodes:,} edges={edges:,}")
    parts.append(f"kg_out={out_dir}")
    return " | ".join(parts)


def print_summary(status_file: Path, kg_dir: Path):
    status = read_status(status_file)
    print("=== KG Build Status ===")
    if status is None:
        print(f"status: not available ({status_file})")
    else:
        print(render_progress(status))

    print("\n=== Output Files ===")
    for name in OUTPUT_FILES:
        p = kg_dir / name
        mtime, size = stat_file(p)
        print(f"- {name}: mtime={mtime} size={size}")



def main():
    ap = argparse.ArgumentParser(description="Watch KG build status and outputs")
    ap.add_argument("--status-file", dest="status_file", default=str(DEFAULT_STATUS_FILE), help="Path to build_status.json")
    ap.add_argument("--kg-dir", dest="kg_dir", default=str(DEFAULT_KG_DIR), help="Path to kg_out directory")
    ap.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds")
    ap.add_argument("--once", action="store_true", help="Print once and exit")
    args = ap.parse_args()

    status_file = Path(args.status_file)
    kg_dir = Path(args.kg_dir)

    if args.once:
        print_summary(status_file, kg_dir)
        return 0

    last_line = None
    try:
        while True:
            # Clear line only if we want compact mode in future; for now, just print new sections
            print_summary(status_file, kg_dir)
            print()
            status = read_status(status_file)
            if status and status.get("finished"):
                # One final check of files and then exit
                return 0
            time.sleep(max(0.2, args.interval))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())