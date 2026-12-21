#!/usr/bin/env python3
"""KiCad 10 .kicad_pcb physical geometry, routing hygiene & silkscreen auditor.

Pure Python stdlib (zero pcbnew dependency) — works in any Python 3 environment.

Usage:
    python audit_pcb_geometry.py path/to/board.kicad_pcb
    python audit_pcb_geometry.py path/to/board.kicad_pcb --gnd-layers In1.Cu,GND --critical-nets /BUCK_SW,/BUCK_FB --ortho-check --strict
"""

from __future__ import annotations

import argparse
import collections
import math
import re
import sys
from pathlib import Path


def split_top_level(s: str) -> list[str]:
    items: list[str] = []
    i = 0
    n = len(s)
    while i < n and s[i] != "(":
        i += 1
    i += 1
    while i < n and not s[i].isspace():
        i += 1
    while i < n:
        while i < n and s[i].isspace():
            i += 1
        if i >= n or s[i] == ")":
            break
        if s[i] == "(":
            start = i
            depth = 0
            in_str = False
            esc = False
            while i < n:
                ch = s[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                else:
                    if ch == '"':
                        in_str = True
                    elif ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                i += 1
            items.append(s[start:i])
        else:
            while i < n and not s[i].isspace() and s[i] != ")":
                i += 1
    return items


def parse_net_map(items: list[str]) -> dict[str, str]:
    net_map: dict[str, str] = {}
    for it in items:
        m = re.match(r'\(net\s+(\d+)\s+"([^"]*)"\)', it)
        if m:
            net_map[m.group(1)] = m.group(2)
    return net_map


def resolve_net(raw: str, net_map: dict[str, str]) -> str:
    return net_map.get(raw, raw)


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit KiCad .kicad_pcb routing geometry and silkscreen layers.")
    ap.add_argument("pcb", type=Path, help="Path to .kicad_pcb file")
    ap.add_argument("--gnd-layers", default="In1.Cu,GND", help="Comma-separated reference GND layer names that must have 0 signal tracks")
    ap.add_argument("--critical-nets", default="", help="Comma-separated critical net names to audit explicitly")
    ap.add_argument("--tiny-mm", type=float, default=0.15, help="Threshold (mm) below which a segment is flagged as a micro-stub")
    ap.add_argument("--top-nets", type=int, default=15, help="Show top N longest nets")
    ap.add_argument("--ortho-check", action="store_true", help="Enforce orthogonal routing directions (default: F.Cu=H, B.Cu=V)")
    ap.add_argument("--top-dir", choices=("H", "V"), default="H", help="Preferred main routing axis on F.Cu (default: H)")
    ap.add_argument("--bot-dir", choices=("H", "V"), default="V", help="Preferred main routing axis on B.Cu (default: V)")
    ap.add_argument("--ortho-min-mm", type=float, default=3.0, help="Flag cross-axis segments longer than this threshold (mm)")
    ap.add_argument("--ortho-exclude", default="", help="Comma-separated net names exempt from orthogonal check (e.g. Buck SW/power)")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 if any hygiene/geometry/silkscreen violations are found")
    args = ap.parse_args()

    if not args.pcb.is_file():
        print(f"ERROR: PCB file not found: {args.pcb}", file=sys.stderr)
        return 2

    text = args.pcb.read_text(encoding="utf-8", errors="replace")
    items = split_top_level(text)
    net_map = parse_net_map(items)

    segs: list[tuple[float, float, float, float, float, str, str]] = []
    vias: list[tuple[float, float, float, float, str]] = []
    zones: list[str] = []
    fps: list[str] = []

    for it in items:
        head_m = re.match(r"\((\S+)", it)
        head = head_m.group(1) if head_m else ""
        if head == "segment":
            st = re.search(r"\(start\s+([\d.-]+)\s+([\d.-]+)\)", it)
            en = re.search(r"\(end\s+([\d.-]+)\s+([\d.-]+)\)", it)
            wd = re.search(r"\(width\s+([\d.-]+)\)", it)
            ly = re.search(r'\(layer\s+"([^"]+)"\)', it)
            nt = re.search(r'\(net\s+"?([^"\s)]+)"?\)', it)
            if st and en and wd and ly:
                net_name = resolve_net(nt.group(1), net_map) if nt else ""
                segs.append((
                    float(st.group(1)), float(st.group(2)),
                    float(en.group(1)), float(en.group(2)),
                    float(wd.group(1)), ly.group(1), net_name,
                ))
        elif head == "via":
            at = re.search(r"\(at\s+([\d.-]+)\s+([\d.-]+)\)", it)
            sz = re.search(r"\(size\s+([\d.-]+)\)", it)
            dr = re.search(r"\(drill\s+([\d.-]+)\)", it)
            nt = re.search(r'\(net\s+"?([^"\s)]+)"?\)', it)
            if at and sz and dr:
                net_name = resolve_net(nt.group(1), net_map) if nt else ""
                vias.append((
                    float(at.group(1)), float(at.group(2)),
                    float(sz.group(1)), float(dr.group(1)), net_name,
                ))
        elif head == "zone":
            zones.append(it)
        elif head == "footprint":
            fps.append(it)

    # Reference designator layer check (KiCad 8/9/10 property "Reference")
    ref_layers: collections.Counter[str] = collections.Counter()
    ref_on_fab: list[str] = []
    ref_hidden = 0
    for fp in fps:
        pm = re.search(r'\(property\s+"Reference"\s+"([^"]*)"(.*?)\n\t\t\)', fp, re.S)
        if not pm:
            pm = re.search(r'\(fp_text\s+reference\s+"?([^"\s)]+)"?(.*?)\n\t\t\)', fp, re.S)
        if pm:
            ref_val, body = pm.group(1), pm.group(2)
            lm = re.search(r'\(layer\s+"([^"]+)"\)', body)
            lay = lm.group(1) if lm else "unknown"
            ref_layers[lay] += 1
            if "Fab" in lay:
                ref_on_fab.append(ref_val)
            if "(hide yes)" in body or re.search(r"\bhide\b", body):
                ref_hidden += 1

    # Segment geometry analysis
    by_layer: collections.Counter[str] = collections.Counter()
    by_net: dict[str, list[tuple[str, float, float, float, float, float, float]]] = collections.defaultdict(list)
    layer_axis_len: dict[str, dict[str, float]] = collections.defaultdict(lambda: {"H": 0.0, "V": 0.0, "D": 0.0})
    tiny: list[tuple[str, str, float, float, float]] = []
    non45: list[tuple[str, str, float, float, float, float]] = []
    ortho_exempt = {x.strip() for x in args.ortho_exclude.split(",") if x.strip()}
    ortho_viol: list[tuple[str, str, str, float, float, float]] = []
    pref_dir = {"F.Cu": args.top_dir, "B.Cu": args.bot_dir}

    for x1, y1, x2, y2, w, lay, nn in segs:
        L = math.hypot(x2 - x1, y2 - y1)
        ang = round((math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0), 1)
        by_layer[lay] += 1
        by_net[nn].append((lay, w, L, x1, y1, x2, y2))
        if abs(ang) < 1.0 or abs(ang - 180.0) < 1.0:
            axis = "H"
        elif abs(ang - 90.0) < 1.0:
            axis = "V"
        else:
            axis = "D"
        layer_axis_len[lay][axis] += L
        if args.ortho_check and lay in pref_dir and axis in ("H", "V") and axis != pref_dir[lay]:
            if L > args.ortho_min_mm and nn not in ortho_exempt:
                ortho_viol.append((nn, lay, axis, round(L, 2), round(x1, 1), round(y1, 1)))
        if L < args.tiny_mm:
            tiny.append((nn, lay, round(L, 3), round(x1, 1), round(y1, 1)))
        if L > 0.05 and not any(abs(ang - t) < 0.8 for t in (0.0, 45.0, 90.0, 135.0, 180.0)):
            non45.append((nn, lay, ang, round(L, 2), round(x1, 1), round(y1, 1)))

    c90: list[tuple[str, str, float, float]] = []
    cacute: list[tuple[str, str, float, float, float]] = []
    for nn, slist in by_net.items():
        pts: dict[tuple[str, float, float], list[tuple[float, float]]] = collections.defaultdict(list)
        for lay, w, L, x1, y1, x2, y2 in slist:
            if L < 1e-4:
                continue
            pts[(lay, round(x1, 3), round(y1, 3))].append((x2 - x1, y2 - y1))
            pts[(lay, round(x2, 3), round(y2, 3))].append((x1 - x2, y1 - y2))
        for (lay, px, py), vecs in pts.items():
            if len(vecs) == 2:
                v1, v2 = vecs
                denom = math.hypot(*v1) * math.hypot(*v2)
                if denom < 1e-9:
                    continue
                d = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / denom))
                a = math.degrees(math.acos(d))
                if abs(a - 90.0) < 2.0:
                    c90.append((nn, lay, round(px, 1), round(py, 1)))
                elif a < 88.0:
                    cacute.append((nn, lay, round(a, 1), round(px, 1), round(py, 1)))

    gnd_layers = {x.strip() for x in args.gnd_layers.split(",") if x.strip()}
    gnd_plane_tracks = {lay: cnt for lay, cnt in by_layer.items() if lay in gnd_layers and cnt > 0}
    v_by_net = collections.Counter(v[4] for v in vias)
    v_specs = collections.Counter((v[2], v[3]) for v in vias)

    print(f"=== PCB GEOMETRY & HYGIENE AUDIT: {args.pcb.name} ===")
    print(f"Footprints: {len(fps)} | Segments: {len(segs)} | Vias: {len(vias)} | Zones: {len(zones)}")
    print(f"Segments by layer: {dict(by_layer)}")
    for lay in sorted(layer_axis_len):
        al = layer_axis_len[lay]
        print(f"  Axis lengths [{lay}]: H={al['H']:.1f}mm | V={al['V']:.1f}mm | 45deg={al['D']:.1f}mm")
    print(f"Reference layers: {dict(ref_layers)} (hidden={ref_hidden})")
    print(f"Via specs (size, drill mm): {dict(sorted(v_specs.items()))}")
    ortho_summary = f" | ortho-viol(>{args.ortho_min_mm}mm)={len(ortho_viol)}" if args.ortho_check else ""
    print(
        f"Hygiene: tiny(<{args.tiny_mm}mm)={len(tiny)} | non-45/90={len(non45)} "
        f"| 90-deg={len(c90)} | acute(<88deg)={len(cacute)} "
        f"| ref-on-Fab={len(ref_on_fab)} | tracks-on-GND-plane={sum(gnd_plane_tracks.values())}{ortho_summary}"
    )

    if gnd_plane_tracks:
        print(f"  FAIL: tracks found on reference GND plane(s): {gnd_plane_tracks}")
    if ortho_viol:
        print(f"  FAIL: {len(ortho_viol)} orthogonal direction violations (expected F.Cu={args.top_dir}, B.Cu={args.bot_dir}):")
        for ov in sorted(ortho_viol, key=lambda x: -x[3])[:12]:
            print(f"    net={ov[0]!r} layer={ov[1]} dir={ov[2]} len={ov[3]}mm at ({ov[4]}, {ov[5]})")
    if ref_on_fab:
        print(f"  WARN/FAIL: {len(ref_on_fab)} Reference designators on Fab layer (sample: {ref_on_fab[:10]})")
    if non45:
        print(f"  Non-45/90 sample: {non45[:8]}")
    if c90:
        print(f"  90-deg corner sample: {c90[:8]}")
    if cacute:
        print(f"  Acute acid-trap sample: {cacute[:8]}")

    # Critical nets explicit check
    crit = [x.strip() for x in args.critical_nets.split(",") if x.strip()]
    if crit:
        print("\n--- Critical Nets ---")
        for cn in crit:
            slist = by_net.get(cn, [])
            tot_l = sum(x[2] for x in slist)
            lays = sorted(set(x[0] for x in slist))
            ws = sorted(set(x[1] for x in slist))
            print(f"  {cn:24s}: len={tot_l:6.1f}mm segs={len(slist):3d} vias={v_by_net.get(cn,0):2d} widths={ws} layers={lays}")

    # Top longest nets
    net_stats = []
    for nn, slist in by_net.items():
        tot_l = sum(x[2] for x in slist)
        lays = sorted(set(x[0] for x in slist))
        ws = sorted(set(x[1] for x in slist))
        net_stats.append((tot_l, nn, len(slist), v_by_net.get(nn, 0), ws, lays))
    net_stats.sort(reverse=True)
    print(f"\n--- Top {min(args.top_nets, len(net_stats))} Longest Routed Nets ---")
    for tot_l, nn, sc, vc, ws, lays in net_stats[: args.top_nets]:
        print(f"  {nn:24s}: len={tot_l:6.1f}mm segs={sc:3d} vias={vc:2d} widths={ws} layers={lays}")

    # Zone summary
    print(f"\n--- Zones ({len(zones)}) ---")
    for idx, z in enumerate(zones):
        zn = re.search(r'\(net_name\s+"([^"]*)"\)', z) or re.search(r'\(net\s+"([^"]*)"\)', z)
        znet = resolve_net(zn.group(1), net_map) if zn else ""
        zl = re.search(r'\(layers?\s+([^)]+)\)', z)
        zc = re.search(r"\(clearance\s+([\d.-]+)\)", z)
        ko = "(keepout" in z
        print(
            f"  Zone {idx:2d}: net={znet:14s} keepout={str(ko):5s} "
            f"clr={zc.group(1) if zc else '-':5s} layers={zl.group(1).strip() if zl else '-'}"
        )

    has_issues = bool(tiny or non45 or c90 or cacute or ref_on_fab or gnd_plane_tracks or ortho_viol)
    return 1 if (args.strict and has_issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
