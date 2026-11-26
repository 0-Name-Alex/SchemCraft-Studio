"""Engineering utilities: BOM extraction, Netlist, ERC sanity checks, KiCad & Mermaid export."""

from __future__ import annotations

import csv
import io
import uuid
from typing import Any

from .models import DiagramDocument, DiagramNode


def _uid() -> str:
    return str(uuid.uuid4())


def extract_netlist(diagram: DiagramDocument) -> list[dict[str, Any]]:
    """Build union-find connected nets from diagram wires and node pins."""
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def find(x: tuple[str, str]) -> tuple[str, str]:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: tuple[str, str], b: tuple[str, str]) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    net_names: dict[tuple[str, str], str] = {}
    for w in diagram.wires:
        a = (w.from_node, w.from_pin)
        b = (w.to_node, w.to_pin)
        union(a, b)
        if w.net:
            net_names[find(a)] = w.net

    # Group pins by root
    groups: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for node in diagram.nodes:
        for pin in node.pins:
            ep = (node.id, pin.id)
            root = find(ep)
            groups.setdefault(root, []).append(ep)

    node_map = {n.id: n for n in diagram.nodes}
    nets: list[dict[str, Any]] = []
    idx = 1
    for root, members in groups.items():
        if len(members) < 2:
            continue
        # Prefer GND / VCC net names if connected to power symbols
        inferred_name = net_names.get(root, "")
        if not inferred_name:
            for nid, _ in members:
                nd = node_map.get(nid)
                if nd and nd.kind == "gnd":
                    inferred_name = "GND"
                    break
                if nd and nd.kind == "vcc":
                    inferred_name = nd.value or nd.label or "VCC"
                    break
        if not inferred_name:
            inferred_name = f"N{idx:03d}"
            idx += 1
        nets.append(
            {
                "net": inferred_name,
                "connections": [
                    f"{node_map[nid].label or nid}.{pid}" for nid, pid in members if nid in node_map
                ],
                "pin_count": len(members),
            }
        )
    return nets


def extract_bom(diagram: DiagramDocument) -> list[dict[str, Any]]:
    """Extract Bill of Materials from schematic nodes."""
    excluded = {"gnd", "vcc", "junction", "label"}
    bom: list[dict[str, Any]] = []
    for n in diagram.nodes:
        if n.kind in excluded:
            continue
        bom.append(
            {
                "designator": n.label or n.id,
                "kind": n.kind,
                "value": n.value or "-",
                "pins": len(n.pins),
                "position": f"({int(n.x)}, {int(n.y)})",
                "notes": str(n.meta.get("notes", "")),
            }
        )
    return bom


def bom_to_csv(diagram: DiagramDocument) -> str:
    """Serialize BOM as CSV string."""
    rows = extract_bom(diagram)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=["designator", "kind", "value", "pins", "position", "notes"]
    )
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def run_erc_checks(diagram: DiagramDocument) -> list[dict[str, Any]]:
    """Run Electrical Rules / Diagram Connectivity sanity checks."""
    issues: list[dict[str, Any]] = []
    if not diagram.nodes:
        issues.append(
            {
                "severity": "warning",
                "code": "EMPTY_DIAGRAM",
                "message": "Diagram has no components or blocks yet.",
                "node_ids": [],
            }
        )
        return issues

    connected_pins: set[tuple[str, str]] = set()
    for w in diagram.wires:
        connected_pins.add((w.from_node, w.from_pin))
        connected_pins.add((w.to_node, w.to_pin))

    # 1. Floating pins / disconnected nodes
    for n in diagram.nodes:
        if not n.pins:
            continue
        unconnected = [p.name or p.id for p in n.pins if (n.id, p.id) not in connected_pins]
        if len(unconnected) == len(n.pins):
            issues.append(
                {
                    "severity": "error",
                    "code": "DISCONNECTED_NODE",
                    "message": f"{n.label or n.id} ({n.kind}) is completely disconnected.",
                    "node_ids": [n.id],
                }
            )
        elif unconnected and diagram.mode == "circuit":
            issues.append(
                {
                    "severity": "warning",
                    "code": "FLOATING_PIN",
                    "message": f"{n.label or n.id} has unconnected pin(s): {', '.join(unconnected)}.",
                    "node_ids": [n.id],
                }
            )

    if diagram.mode == "circuit":
        kinds = {n.kind for n in diagram.nodes}
        if "gnd" not in kinds:
            issues.append(
                {
                    "severity": "warning",
                    "code": "MISSING_GND",
                    "message": "Circuit schematic has no Ground (GND) reference symbol.",
                    "node_ids": [],
                }
            )
        # Check for short-circuited 2-pin passive or voltage source
        for w in diagram.wires:
            if w.from_node == w.to_node:
                issues.append(
                    {
                        "severity": "error",
                        "code": "SELF_SHORT",
                        "message": f"Self-loop wire detected on {w.from_node} ({w.from_pin} -> {w.to_pin}).",
                        "node_ids": [w.from_node],
                    }
                )
        # Check MOSFET gate without series resistor / driver check (advisory)
        node_map = {n.id: n for n in diagram.nodes}
        for n in diagram.nodes:
            if n.kind in {"mosfet_n", "bjt_npn"} and not n.value:
                issues.append(
                    {
                        "severity": "info",
                        "code": "MISSING_PART_VALUE",
                        "message": f"Transistor {n.label or n.id} has no part number/value specified.",
                        "node_ids": [n.id],
                    }
                )
            if n.kind == "resistor" and not n.value:
                issues.append(
                    {
                        "severity": "info",
                        "code": "MISSING_VALUE",
                        "message": f"Resistor {n.label or n.id} has no resistance value.",
                        "node_ids": [n.id],
                    }
                )
        # Check duplicate designators
        seen_labels: dict[str, str] = {}
        for n in diagram.nodes:
            lbl = (n.label or "").strip()
            if not lbl or n.kind in {"gnd", "vcc"}:
                continue
            if lbl in seen_labels:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "DUPLICATE_DESIGNATOR",
                        "message": f"Duplicate designator '{lbl}' on {seen_labels[lbl]} and {n.id}.",
                        "node_ids": [seen_labels[lbl], n.id],
                    }
                )
            else:
                seen_labels[lbl] = n.id

    return issues


def export_mermaid(diagram: DiagramDocument) -> str:
    """Export block or circuit diagram as Mermaid flowchart."""
    lines = ["flowchart LR"]
    if diagram.title:
        lines.insert(0, f"%% {diagram.title}")
    node_map: dict[str, DiagramNode] = {n.id: n for n in diagram.nodes}
    for n in diagram.nodes:
        safe_id = n.id.replace("-", "_")
        text = f"{n.label}" + (f"\\n{n.value}" if n.value else "")
        text = text.replace('"', "'")
        if n.kind == "block_decision":
            lines.append(f'  {safe_id}{{"{text}"}}')
        elif n.kind == "summing":
            lines.append(f'  {safe_id}(("{text}"))')
        else:
            lines.append(f'  {safe_id}["{text}"]')

    for w in diagram.wires:
        src = w.from_node.replace("-", "_")
        dst = w.to_node.replace("-", "_")
        if src not in node_map and w.from_node not in node_map:
            continue
        arrow = "-.->" if w.style == "dashed" else ("==>" if w.style == "bus" else "-->")
        lbl = f"|{w.label or w.net}|" if (w.label or w.net) else ""
        lines.append(f"  {src} {arrow}{lbl} {dst}")
    return "\n".join(lines) + "\n"


def _kicad_lib_symbol(kind: str) -> str:
    mapping = {
        "resistor": "Device:R",
        "capacitor": "Device:C",
        "capacitor_pol": "Device:C_Polarized",
        "inductor": "Device:L",
        "diode": "Device:D",
        "zener": "Device:D_Zener",
        "led": "Device:LED",
        "mosfet_n": "Device:Q_NMOS_GDS",
        "bjt_npn": "Device:Q_NPN_BCE",
        "opamp": "Amplifier_Operational:LM358",
        "vsource_dc": "Simulation_SPICE:VDC",
        "gnd": "power:GND",
        "vcc": "power:VCC",
    }
    return mapping.get(kind, "Device:R")


def export_kicad_sch(diagram: DiagramDocument) -> str:
    """Generate a valid KiCad 10 S-expression schematic skeleton (.kicad_sch)."""
    scale = 0.254  # convert ~100px -> ~25.4mm (1 inch grid friendly)
    lines = [
        '(kicad_sch (version 20231120) (generator "SchemCraft-Studio") (generator_version "1.0")',
        f'  (uuid "{_uid()}")',
        '  (paper "A4")',
        f'  (title_block (title "{diagram.title.replace(chr(34), chr(39))}"))',
        "  (lib_symbols)",
    ]

    node_map = {n.id: n for n in diagram.nodes}
    for n in diagram.nodes:
        kx = round(40.0 + n.x * scale, 2)
        ky = round(30.0 + n.y * scale, 2)
        lib_id = _kicad_lib_symbol(n.kind)
        ref = (n.label or n.id).replace('"', "'")
        val = (n.value or n.kind).replace('"', "'")
        lines.extend(
            [
                f'  (symbol (lib_id "{lib_id}") (at {kx} {ky} {n.rotation}) (unit 1)',
                f'    (in_bom yes) (on_board yes) (dnp no)',
                f'    (uuid "{_uid()}")',
                f'    (property "Reference" "{ref}" (at {kx} {round(ky - 4, 2)} 0) (effects (font (size 1.27 1.27))))',
                f'    (property "Value" "{val}" (at {kx} {round(ky + 4, 2)} 0) (effects (font (size 1.27 1.27))))',
            ]
        )
        for p in n.pins:
            lines.append(f'    (pin "{p.id}" (uuid "{_uid()}"))')
        lines.append("  )")

    for w in diagram.wires:
        fn = node_map.get(w.from_node)
        tn = node_map.get(w.to_node)
        if not fn or not tn:
            continue
        fp = next((p for p in fn.pins if p.id == w.from_pin), None)
        tp = next((p for p in tn.pins if p.id == w.to_pin), None)
        x1 = round(40.0 + (fn.x + (fp.dx if fp else 0)) * scale, 2)
        y1 = round(30.0 + (fn.y + (fp.dy if fp else 0)) * scale, 2)
        x2 = round(40.0 + (tn.x + (tp.dx if tp else 0)) * scale, 2)
        y2 = round(30.0 + (tn.y + (tp.dy if tp else 0)) * scale, 2)
        mx = x2
        my = y1
        if x1 != x2 and y1 != y2:
            lines.append(
                f'  (wire (pts (xy {x1} {y1}) (xy {mx} {my})) (stroke (width 0) (type default)) (uuid "{_uid()}"))'
            )
            lines.append(
                f'  (wire (pts (xy {mx} {my}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{_uid()}"))'
            )
        else:
            lines.append(
                f'  (wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{_uid()}"))'
            )

    lines.append(")")
    return "\n".join(lines) + "\n"
