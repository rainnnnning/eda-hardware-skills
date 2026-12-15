#!/usr/bin/env python3
"""KiCad 10 ERC / DRC JSON report aggregator (pure Python stdlib).

Usage:
    python summarize_erc_drc.py path/to/drc_report.json
    python summarize_erc_drc.py path/to/erc_report.json --strict
    python summarize_erc_drc.py path/to/drc_report.json --origin 100,100 --max-items 25
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path


def summarize_erc(data: dict, max_items: int) -> int:
    violations: list[tuple[str, dict]] = []
    for sh in data.get("sheets", []):
        spath = sh.get("path", "/")
        for v in sh.get("violations", []):
            violations.append((spath, v))

    counts = collections.Counter((v.get("severity", "?"), v.get("type", "?")) for _, v in violations)
    print(f"=== ERC SUMMARY ({data.get('source', '?')}, KiCad {data.get('kicad_version', '?')}) ===")
    print(f"Total violations: {len(violations)}")
    if counts:
        print("By (severity, type):", dict(counts.most_common()))
        for spath, v in violations[:max_items]:
            desc = v.get("description", "")
            items = " | ".join(it.get("description", "") for it in v.get("items", [])[:2])
            print(f"  [{v.get('severity','?'):7s}] {v.get('type','?'):24s} ({spath}): {desc} :: {items}")
    return len(violations)


def summarize_drc(data: dict, max_items: int, ox: float, oy: float) -> int:
    violations = data.get("violations", [])
    unconn = data.get("unconnected_items", [])
    parity = data.get("schematic_parity", [])

    counts = collections.Counter((v.get("severity", "?"), v.get("type", "?")) for v in violations)
    err_count = sum(1 for v in violations if v.get("severity") == "error")
    warn_count = sum(1 for v in violations if v.get("severity") == "warning")

    print(f"=== DRC SUMMARY ({data.get('source', '?')}, KiCad {data.get('kicad_version', '?')}) ===")
    print(
        f"Violations: {len(violations)} (errors={err_count}, warnings={warn_count}) "
        f"| Unconnected: {len(unconn)} | Schematic Parity: {len(parity)}"
    )
    if counts:
        print("By (severity, type):", dict(counts.most_common()))

    # Show errors first, then warnings
    ordered = sorted(violations, key=lambda v: (0 if v.get("severity") == "error" else 1, v.get("type", "")))
    if ordered:
        print(f"\n--- Violations (showing {min(max_items, len(ordered))} of {len(ordered)}) ---")
        for v in ordered[:max_items]:
            its = v.get("items", [])
            it0 = its[0].get("description", "") if its else ""
            it1 = its[1].get("description", "") if len(its) > 1 else ""
            p0 = its[0].get("pos", {}) if its else {}
            px = p0.get("x", 0.0) - ox
            py = p0.get("y", 0.0) - oy
            pair = f"{it0} <-> {it1}" if it1 else it0
            print(f"  [{v.get('severity','?'):7s}] {v.get('type','?'):22s} @({px:6.1f},{py:6.1f}): {pair} | {v.get('description','')}")

    if unconn:
        print(f"\n--- Unconnected ({len(unconn)}) ---")
        for u in unconn[:max_items]:
            its = [it.get("description", "") for it in u.get("items", [])]
            print(f"  UNCONNECTED: {u.get('description','')} -> {its}")

    if parity:
        p_counts = collections.Counter(p.get("description", "") for p in parity)
        print(f"\n--- Schematic Parity ({len(parity)}, grouped) ---")
        for desc, cnt in p_counts.most_common(max_items):
            print(f"  {cnt:4d}x {desc}")

    return len(violations) + len(unconn) + len(parity)


def main() -> int:
    ap = argparse.ArgumentParser(description="Summarize KiCad 10 ERC/DRC JSON reports.")
    ap.add_argument("report", type=Path, help="Path to erc_report.json or drc_report.json")
    ap.add_argument("--max-items", type=int, default=30, help="Max items printed per section")
    ap.add_argument("--origin", default="0,0", help="Optional board origin X,Y in mm to subtract from coordinates (e.g. 100,100)")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 if any violations/unconnected/parity issues exist")
    args = ap.parse_args()

    if not args.report.is_file():
        print(f"ERROR: report not found: {args.report}", file=sys.stderr)
        return 2

    ox, oy = (float(x) for x in args.origin.split(","))
    data = json.loads(args.report.read_text(encoding="utf-8", errors="replace"))

    if "sheets" in data and "violations" not in data:
        total = summarize_erc(data, args.max_items)
    else:
        total = summarize_drc(data, args.max_items, ox, oy)

    return 1 if (args.strict and total > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
