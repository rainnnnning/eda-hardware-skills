#!/usr/bin/env python3
"""JLCEDA Pro (.eprj3 folder) offline schematic readability & PCB orthogonal routing auditor.

Pure Python 3 stdlib (zero external dependencies) — inspects sch/**/*.esch2 and pcb/**/*.epcb2.

Checks:
  1. Schematic (.esch2):
     - Stub-only netlist shell anti-pattern (all wires touching only 1 pin with zero direct links)
     - Overlapping visible net labels (distance below threshold)
     - Orphan 0-segment wires
  2. PCB (.epcb2):
     - Reference GND inner layer tracks (must be 0 on Layer 15 by default)
     - Orthogonal routing directions (default: Layer 1 Top = H, Layer 2 Bottom = V)
     - Micro-stub tracks (< 0.15 mm) and non-45/90 odd angles

Usage:
    python audit_lceda_project.py path/to/eprj3_project_dir
    python audit_lceda_project.py path/to/eprj3_project_dir --ortho-exclude BUCK_SW,BUCK_BOOT,GND,+12V,+5V --strict
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from pathlib import Path

MIL_TO_MM = 1.0 / 39.37007874


def parse_lceda_file(path: Path) -> list[dict]:
    docs: list[dict] = []
    cur: dict | None = None
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            parts = line.split("||", 1)
            if len(parts) != 2:
                continue
            try:
                head = json.loads(parts[0])
                p_str = parts[1].rstrip("|")
                payload = json.loads(p_str) if p_str else {}
            except json.JSONDecodeError:
                continue
            if head.get("type") == "DOCHEAD":
                cur = {"head": payload, "records": []}
                docs.append(cur)
            elif cur is not None:
                cur["records"].append((head, payload))
    return docs


def audit_schematic(esch_path: Path, label_min_dist: float, max_stub_ratio: float) -> list[str]:
    docs = parse_lceda_file(esch_path)
    symbols: dict[str, dict] = {}
    sheet = None
    for d in docs:
        dt = d["head"].get("docType")
        if dt == "SYMBOL":
            part = next((p for h, p in d["records"] if h.get("type") == "PART"), {})
            pins: dict[str, dict] = {}
            pattrs: dict[str, dict] = collections.defaultdict(dict)
            for h, p in d["records"]:
                if h.get("type") == "PIN":
                    pins[h["id"]] = p
                elif h.get("type") == "ATTR" and p.get("parentId"):
                    pattrs[p["parentId"]][p.get("key", "")] = p.get("value")
            plist = [
                (
                    pattrs.get(pid, {}).get("Pin Number", ""),
                    pdata.get("x", 0.0),
                    pdata.get("y", 0.0),
                )
                for pid, pdata in pins.items()
            ]
            title = part.get("title", "")
            if title:
                symbols[title] = {"pins": plist}
            if d["head"].get("uuid"):
                symbols[d["head"]["uuid"]] = {"pins": plist}
        elif dt == "SCH_PAGE":
            sheet = d

    if not sheet:
        return [f"SCH {esch_path.name}: missing SCH_PAGE document"]

    comps: dict[str, dict] = {}
    attrs_by_parent: dict[str, list[dict]] = collections.defaultdict(list)
    wires: dict[str, dict] = {}
    lines_by_wire: dict[str, list[dict]] = collections.defaultdict(list)

    for h, p in sheet["records"]:
        t = h.get("type")
        if t == "COMPONENT" and p:
            comps[h["id"]] = p
        elif t == "ATTR" and p:
            attrs_by_parent[p.get("parentId", "")].append(p)
        elif t == "WIRE":
            wires[h["id"]] = p
        elif t == "LINE" and p and "startX" in p:
            lines_by_wire[p.get("lineGroup", "")].append(p)

    # Map pin world coordinates
    pin_pos: dict[tuple[float, float], list[tuple[str, str]]] = collections.defaultdict(list)
    rotations = collections.Counter()
    for cid, c in comps.items():
        rotations[c.get("rotation", 0)] += 1
        sym = symbols.get(c.get("partId", "")) or symbols.get(c.get("symbolUuid", ""))
        if not sym:
            continue
        cx, cy = c.get("x", 0.0), c.get("y", 0.0)
        rad = math.radians(c.get("rotation", 0.0))
        ca, sa = math.cos(rad), math.sin(rad)
        mirror = bool(c.get("isMirror") or c.get("mirror"))
        des = next((a.get("value", "?") for a in attrs_by_parent[cid] if a.get("key") == "Designator"), "?")
        for pnum, px, py in sym["pins"]:
            lx = -px if mirror else px
            wx = round(cx + lx * ca - py * sa, 1)
            wy = round(cy + lx * sa + py * ca, 1)
            pin_pos[(wx, wy)].append((des, pnum))

    active_wires = 0
    zero_seg_wires = 0
    single_pin_stubs = 0
    direct_multi_pin = 0
    for wid in wires:
        segs = lines_by_wire.get(wid, [])
        if not segs:
            zero_seg_wires += 1
            continue
        active_wires += 1
        touched = set()
        for s in segs:
            for pt in (
                (round(s["startX"], 1), round(s["startY"], 1)),
                (round(s["endX"], 1), round(s["endY"], 1)),
            ):
                for item in pin_pos.get(pt, ()):
                    touched.add(item)
        if len(touched) == 1 and len(segs) == 1:
            single_pin_stubs += 1
        elif len(touched) >= 2:
            direct_multi_pin += 1

    # Check overlapping visible net labels
    labels: list[tuple[float, float, str]] = []
    for wid in wires:
        for a in attrs_by_parent[wid]:
            if a.get("key") == "NET" and a.get("valueVisible") and a.get("x") is not None and a.get("y") is not None:
                labels.append((float(a["x"]), float(a["y"]), str(a.get("value", ""))))
    overlaps = 0
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            if math.hypot(labels[i][0] - labels[j][0], labels[i][1] - labels[j][1]) < label_min_dist:
                overlaps += 1

    stub_ratio = (single_pin_stubs / active_wires) if active_wires else 0.0
    print(f"=== JLCEDA SCHEMATIC AUDIT: {esch_path.name} ===")
    print(
        f"Components: {len(comps)} (rotations={dict(rotations)}) | "
        f"Wires: active={active_wires}, direct_multi_pin={direct_multi_pin}, "
        f"single_pin_stubs={single_pin_stubs} ({stub_ratio * 100:.1f}%), orphan_empty={zero_seg_wires}"
    )
    print(f"Visible net label overlaps (<{label_min_dist} mil): {overlaps}")

    issues: list[str] = []
    if active_wires >= 10 and direct_multi_pin == 0 and stub_ratio >= max_stub_ratio:
        issues.append(
            f"SCH {esch_path.name}: stub-only netlist shell detected "
            f"({single_pin_stubs}/{active_wires} single-pin stubs, 0 direct component-to-component wires)"
        )
    elif active_wires >= 10 and stub_ratio > max_stub_ratio:
        issues.append(
            f"SCH {esch_path.name}: excessive single-pin stub wires "
            f"({stub_ratio * 100:.1f}% > {max_stub_ratio * 100:.0f}%)"
        )
    if overlaps > 0:
        issues.append(f"SCH {esch_path.name}: {overlaps} overlapping net labels (<{label_min_dist} mil)")
    if zero_seg_wires > 0:
        issues.append(f"SCH {esch_path.name}: {zero_seg_wires} orphan 0-segment wire records")
    return issues


def audit_pcb(
    epcb_path: Path,
    gnd_layer_ids: set[int],
    top_dir: str,
    bot_dir: str,
    ortho_min_mm: float,
    tiny_mm: float,
    ortho_exempt: set[str],
) -> list[str]:
    docs = parse_lceda_file(epcb_path)
    pcb = next((d for d in docs if d["head"].get("docType") == "PCB"), None)
    if not pcb:
        return [f"PCB {epcb_path.name}: missing PCB document"]

    pref_dir = {1: top_dir, 2: bot_dir}
    layer_axis: dict[int, dict[str, float]] = collections.defaultdict(lambda: {"H": 0.0, "V": 0.0, "D": 0.0})
    layer_cnt = collections.Counter()
    gnd_tracks = collections.Counter()
    tiny: list[tuple[str, int, float]] = []
    odd_angles: list[tuple[str, int, float, float]] = []
    ortho_viol: list[tuple[str, int, str, float]] = []

    for h, p in pcb["records"]:
        if h.get("type") != "LINE" or "startX" not in p:
            continue
        lay = int(p.get("layerId", 0))
        net = str(p.get("netName", ""))
        dx = (float(p["endX"]) - float(p["startX"])) * MIL_TO_MM
        dy = (float(p["endY"]) - float(p["startY"])) * MIL_TO_MM
        L = math.hypot(dx, dy)
        if L < 1e-4:
            continue
        layer_cnt[lay] += 1
        if lay in gnd_layer_ids:
            gnd_tracks[lay] += 1
        ang = abs(math.degrees(math.atan2(dy, dx))) % 180.0
        if ang < 1.0 or abs(ang - 180.0) < 1.0:
            axis = "H"
        elif abs(ang - 90.0) < 1.0:
            axis = "V"
        else:
            axis = "D"
        layer_axis[lay][axis] += L
        if L < tiny_mm:
            tiny.append((net, lay, round(L, 3)))
        if L > 0.05 and not any(abs(ang - t) < 1.0 for t in (0.0, 45.0, 90.0, 135.0, 180.0)):
            odd_angles.append((net, lay, round(ang, 1), round(L, 2)))
        if lay in pref_dir and axis in ("H", "V") and axis != pref_dir[lay]:
            if L > ortho_min_mm and net not in ortho_exempt:
                ortho_viol.append((net, lay, axis, round(L, 2)))

    print(f"\n=== JLCEDA PCB AUDIT: {epcb_path.name} ===")
    print(f"Tracks by layerId: {dict(layer_cnt)}")
    for lay in sorted(layer_axis):
        al = layer_axis[lay]
        print(f"  Layer {lay:2d}: H={al['H']:.1f}mm | V={al['V']:.1f}mm | 45deg={al['D']:.1f}mm")
    print(
        f"Hygiene: tiny(<{tiny_mm}mm)={len(tiny)} | odd-angle={len(odd_angles)} | "
        f"tracks-on-GND-layer={sum(gnd_tracks.values())} | "
        f"ortho-viol(>{ortho_min_mm}mm, L1={top_dir}/L2={bot_dir})={len(ortho_viol)}"
    )
    if ortho_viol:
        for net, lay, axis, length in sorted(ortho_viol, key=lambda x: -x[3])[:10]:
            print(f"  ORTHO VIOL: net={net!r} layer={lay} dir={axis} len={length}mm")

    issues: list[str] = []
    if gnd_tracks:
        issues.append(f"PCB {epcb_path.name}: tracks on reference GND layer(s) {dict(gnd_tracks)}")
    if tiny:
        issues.append(f"PCB {epcb_path.name}: {len(tiny)} micro-stub tracks (<{tiny_mm}mm)")
    if odd_angles:
        issues.append(f"PCB {epcb_path.name}: {len(odd_angles)} non-45/90 odd-angle tracks")
    if ortho_viol:
        issues.append(
            f"PCB {epcb_path.name}: {len(ortho_viol)} orthogonal routing violations "
            f"(expected L1={top_dir}, L2={bot_dir}, threshold>{ortho_min_mm}mm)"
        )
    return issues


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit JLCEDA Pro (.eprj3 folder) schematic readability & PCB orthogonal routing.")
    ap.add_argument("project_dir", type=Path, help="Path to JLCEDA Pro project folder containing sch/ and pcb/")
    ap.add_argument("--gnd-layer-ids", default="15", help="Comma-separated inner GND layer IDs (default: 15 = Inner1)")
    ap.add_argument("--top-dir", choices=("H", "V"), default="H", help="Preferred routing axis on Layer 1 Top (default: H)")
    ap.add_argument("--bot-dir", choices=("H", "V"), default="V", help="Preferred routing axis on Layer 2 Bottom (default: V)")
    ap.add_argument("--ortho-min-mm", type=float, default=3.0, help="Threshold (mm) for flagging cross-axis runs")
    ap.add_argument("--ortho-exclude", default="", help="Comma-separated exempt net names (e.g. Buck SW/power)")
    ap.add_argument("--tiny-mm", type=float, default=0.15, help="Threshold (mm) for micro-stub tracks")
    ap.add_argument("--label-min-dist", type=float, default=20.0, help="Min spacing (mil) between visible schematic net labels")
    ap.add_argument("--max-stub-ratio", type=float, default=0.75, help="Max allowed ratio of 1-pin stub wires in schematic")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 if any schematic or PCB issue is found")
    args = ap.parse_args()

    if not args.project_dir.exists():
        print(f"ERROR: path not found: {args.project_dir}", file=sys.stderr)
        return 2

    esch_files = sorted(args.project_dir.rglob("*.esch2"))
    epcb_files = sorted(args.project_dir.rglob("*.epcb2"))
    if not esch_files and not epcb_files:
        print(f"ERROR: no .esch2 or .epcb2 files found under {args.project_dir}", file=sys.stderr)
        return 2

    gnd_ids = {int(x.strip()) for x in args.gnd_layer_ids.split(",") if x.strip()}
    exempt = {x.strip() for x in args.ortho_exclude.split(",") if x.strip()}

    all_issues: list[str] = []
    for ef in esch_files:
        all_issues.extend(audit_schematic(ef, args.label_min_dist, args.max_stub_ratio))
    for pf in epcb_files:
        all_issues.extend(
            audit_pcb(pf, gnd_ids, args.top_dir, args.bot_dir, args.ortho_min_mm, args.tiny_mm, exempt)
        )

    print("\n=== SUMMARY ===")
    if all_issues:
        for msg in all_issues:
            print(f"  FAIL: {msg}")
        return 1 if args.strict else 0
    print("  PASS: 0 schematic readability / PCB orthogonal / GND-plane issues.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
