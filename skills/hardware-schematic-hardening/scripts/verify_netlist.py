#!/usr/bin/env python3
"""KiCad S-expression netlist (.net) verifier (pure Python stdlib, zero pcbnew dependency).

Usage:
    python verify_netlist.py path/to/board.net
    python verify_netlist.py path/to/board.net --refs C1,C4,D2,R8 --show-nets
    python verify_netlist.py path/to/board.net --net-filter "5V|12V|BUCK|I2C"
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def parse_components(text: str) -> list[dict[str, str]]:
    comps: list[dict[str, str]] = []
    n = len(text)
    for m in re.finditer(r"\(comp(?=\s)", text):
        pos = m.start()
        depth = 0
        in_str = False
        esc = False
        i = pos
        while i < n:
            ch = text[i]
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
        block = text[pos:i]

        ref_m = re.search(r'\(ref\s+"([^"]+)"\)', block)
        val_m = re.search(r'\(value\s+"([^"]*)"\)', block)
        fp_m = re.search(r'\(footprint\s+"([^"]*)"\)', block)
        dnp = "(dnp)" in block or "(dnp yes)" in block
        lcsc_m = re.search(
            r'\((?:field|property)\s+\(name\s+"(?:LCSC|LCSC Part)"\)\s+(?:\(value\s+)?"([^"]*)"',
            block,
        )
        mpn_m = re.search(
            r'\((?:field|property)\s+\(name\s+"MPN"\)\s+(?:\(value\s+)?"([^"]*)"',
            block,
        )
        if ref_m:
            comps.append(
                {
                    "ref": ref_m.group(1),
                    "value": val_m.group(1) if val_m else "",
                    "footprint": fp_m.group(1) if fp_m else "",
                    "lcsc": lcsc_m.group(1) if lcsc_m else "",
                    "mpn": mpn_m.group(1) if mpn_m else "",
                    "dnp": "DNP" if dnp else "",
                }
            )
    return comps


def parse_nets(text: str) -> list[tuple[str, list[str]]]:
    nets: list[tuple[str, list[str]]] = []
    blocks = re.split(r'\(net\s+\(code\s+"?\d+"?\)', text)[1:]
    for nb in blocks:
        nm_m = re.search(r'\(name\s+"([^"]+)"\)', nb)
        if not nm_m:
            continue
        name = nm_m.group(1)
        nodes = re.findall(
            r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)(?:\s+\(pinfunction\s+"([^"]*)"\))?',
            nb,
        )
        fmt_nodes = [f"{r}.{p}({fn})" if fn else f"{r}.{p}" for r, p, fn in nodes]
        nets.append((name, fmt_nodes))
    return nets


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify KiCad S-expression netlist (.net).")
    ap.add_argument("netlist", type=Path, help="Path to exported .net file")
    ap.add_argument("--refs", default="", help="Comma-separated refdes subset to highlight (empty = show all)")
    ap.add_argument("--show-nets", action="store_true", help="Print all connected non-NC nets")
    ap.add_argument("--net-filter", default="", help="Regex to filter displayed nets (implies --show-nets)")
    ap.add_argument("--include-nc", action="store_true", help="Include unconnected-* nets")
    args = ap.parse_args()

    if not args.netlist.is_file():
        print(f"ERROR: netlist not found: {args.netlist}", file=sys.stderr)
        return 2

    text = args.netlist.read_text(encoding="utf-8", errors="replace")
    comps = parse_components(text)
    nets = parse_nets(text)

    print(f"Netlist: {args.netlist.name} | Components: {len(comps)} | Total nets: {len(nets)}")

    ref_filter = {r.strip() for r in args.refs.split(",") if r.strip()}
    missing_refs = sorted(ref_filter - {c["ref"] for c in comps}) if ref_filter else []
    shown_comps = [c for c in comps if not ref_filter or c["ref"] in ref_filter]

    print(f"\n--- Components ({len(shown_comps)} shown) ---")
    for c in sorted(shown_comps, key=lambda x: x["ref"]):
        extras = " ".join(x for x in (c["lcsc"], c["mpn"], c["dnp"]) if x)
        print(f"  {c['ref']:6s} | {c['value']:20s} | {c['footprint']:42s} | {extras}")

    if missing_refs:
        print(f"\nWARNING: requested refs not found in netlist: {', '.join(missing_refs)}")

    single_pin_nets = [
        (nm, nds)
        for nm, nds in nets
        if not nm.startswith("unconnected-") and len(nds) < 2
    ]
    if single_pin_nets:
        print(f"\nWARNING: {len(single_pin_nets)} named net(s) with <2 pins:")
        for nm, nds in single_pin_nets:
            print(f"  {nm}: {', '.join(nds)}")

    if args.show_nets or args.net_filter:
        pat = re.compile(args.net_filter, re.IGNORECASE) if args.net_filter else None
        filtered = [
            (nm, nds)
            for nm, nds in nets
            if (args.include_nc or not nm.startswith("unconnected-"))
            and (pat is None or pat.search(nm))
        ]
        print(f"\n--- Connected Nets ({len(filtered)} shown) ---")
        for nm, nds in sorted(filtered, key=lambda x: x[0]):
            print(f"  {nm:28s} ({len(nds):2d}): {', '.join(nds)}")

    return 1 if missing_refs else 0


if __name__ == "__main__":
    raise SystemExit(main())
