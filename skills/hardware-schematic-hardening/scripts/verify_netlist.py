#!/usr/bin/env python3
"""Universal schematic netlist verifier (pure Python stdlib, zero EDA dependency).

Auto-detects and verifies both:
  1. KiCad S-expression netlists (.net)
  2. JLCEDA Pro / EasyEDA Pro JSON netlists (from `eda.sch_Netlist.getNetlist('JLCEDA')`,
     supporting either raw netlist JSON or a CLI output JSON containing `value.netlist`)

Usage:
    python verify_netlist.py path/to/board.net
    python verify_netlist.py path/to/lceda_netlist.json --refs C1,C4,D2,R8 --show-nets
    python verify_netlist.py path/to/board.net --net-filter "5V|12V|BUCK|I2C" --strict
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def parse_kicad_components(text: str) -> list[dict[str, str]]:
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


def parse_kicad_nets(text: str) -> list[tuple[str, list[str]]]:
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


def unwrap_lceda_json(obj: Any) -> dict[str, Any]:
    """Accept raw JLCEDA netlist dict or CLI envelope {'ok': True, 'value': {'netlist': '...'}}."""
    if isinstance(obj, dict) and "components" in obj:
        return obj
    if isinstance(obj, dict) and "value" in obj:
        val = obj["value"]
        if isinstance(val, str) and val.strip().startswith("{"):
            return unwrap_lceda_json(json.loads(val))
        if isinstance(val, dict):
            if "components" in val:
                return val
            nl = val.get("netlist")
            if isinstance(nl, str) and nl.strip().startswith("{"):
                return unwrap_lceda_json(json.loads(nl))
            if isinstance(nl, dict) and "components" in nl:
                return nl
    raise ValueError("JSON file does not contain a JLCEDA netlist 'components' structure")


def parse_lceda_json(text: str) -> tuple[list[dict[str, str]], list[tuple[str, list[str]]]]:
    data = unwrap_lceda_json(json.loads(text))
    comps_raw = data.get("components", {})
    comp_iter = comps_raw.values() if isinstance(comps_raw, dict) else comps_raw

    comps: list[dict[str, str]] = []
    net_map: dict[str, list[str]] = {}

    for item in comp_iter:
        if not isinstance(item, dict):
            continue
        props = item.get("props") or {}
        ref = str(props.get("Designator") or item.get("designator") or "").strip()
        if not ref:
            continue
        raw_name = str(props.get("Name") or "")
        if raw_name.startswith("={"):
            raw_name = ""
        val = str(
            props.get("Value")
            or raw_name
            or props.get("Manufacturer Part")
            or item.get("name")
            or ""
        )
        fp = str(
            props.get("FootprintName")
            or props.get("Supplier Footprint")
            or props.get("Footprint")
            or ""
        )
        lcsc = str(props.get("Supplier Part") or props.get("LCSC") or "")
        mpn = str(props.get("Manufacturer Part") or props.get("MPN") or "")
        add_bom = props.get("Add into BOM")
        is_dnp = str(add_bom).strip().lower() in ("no", "false", "0")

        comps.append(
            {
                "ref": ref,
                "value": val,
                "footprint": fp,
                "lcsc": lcsc,
                "mpn": mpn,
                "dnp": "DNP" if is_dnp else "",
            }
        )

        pins_map = item.get("pinInfoMap") or item.get("pins") or {}
        if isinstance(pins_map, dict):
            for pkey, pval in pins_map.items():
                if isinstance(pval, dict):
                    pnum = str(pval.get("pinNumber") or pval.get("num") or pkey)
                    pname = str(pval.get("pinName") or pval.get("name") or "")
                    net = str(pval.get("net") or "").strip()
                else:
                    pnum = str(pkey)
                    pname = ""
                    net = str(pval or "").strip()
                if not net:
                    continue
                label = f"{ref}.{pnum}({pname})" if pname and pname != pnum else f"{ref}.{pnum}"
                net_map.setdefault(net, []).append(label)

    nets = sorted((nm, sorted(nds)) for nm, nds in net_map.items())
    return comps, nets


def parse_netlist_auto(text: str) -> tuple[str, list[dict[str, str]], list[tuple[str, list[str]]]]:
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith("{"):
        comps, nets = parse_lceda_json(stripped)
        return "JLCEDA-JSON", comps, nets
    comps = parse_kicad_components(text)
    nets = parse_kicad_nets(text)
    return "KiCad-SExpr", comps, nets


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Verify KiCad (.net) or JLCEDA Pro (JSON) schematic netlist."
    )
    ap.add_argument("netlist", type=Path, help="Path to exported .net or JLCEDA JSON file")
    ap.add_argument(
        "--refs", default="", help="Comma-separated refdes subset to highlight (empty = show all)"
    )
    ap.add_argument("--show-nets", action="store_true", help="Print all connected non-NC nets")
    ap.add_argument(
        "--net-filter", default="", help="Regex to filter displayed nets (implies --show-nets)"
    )
    ap.add_argument("--include-nc", action="store_true", help="Include unconnected-* nets")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any named net has <2 pins (in addition to missing --refs)",
    )
    args = ap.parse_args()

    if not args.netlist.is_file():
        print(f"ERROR: netlist not found: {args.netlist}", file=sys.stderr)
        return 2

    text = args.netlist.read_text(encoding="utf-8-sig", errors="replace")
    try:
        fmt, comps, nets = parse_netlist_auto(text)
    except Exception as exc:
        print(f"ERROR: failed to parse netlist ({exc})", file=sys.stderr)
        return 2

    print(
        f"Netlist: {args.netlist.name} | Format: {fmt} | Components: {len(comps)} | Total nets: {len(nets)}"
    )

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

    if missing_refs:
        return 1
    if args.strict and single_pin_nets:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
