"""Built-in deterministic EEE circuit & block diagram synthesizer, clarifier, and spatial patcher."""

from __future__ import annotations

import copy
import math
import re
from typing import Any

from .models import (
    ClarifyQuestion,
    ClarifyResponse,
    DiagramDocument,
    DiagramNode,
    DiagramWire,
    PinDef,
    SpatialMarker,
)


def default_pins_for_kind(kind: str, width: float = 120.0, height: float = 64.0) -> list[PinDef]:
    """Return canonical pin offsets relative to node center (x, y)."""
    two_pin_h = [
        PinDef(id="1", name="1", dx=-40, dy=0, direction="left"),
        PinDef(id="2", name="2", dx=40, dy=0, direction="right"),
    ]
    if kind in {"resistor", "capacitor", "capacitor_pol", "inductor", "diode", "zener", "led", "switch"}:
        return two_pin_h
    if kind in {"vsource_dc", "vsource_ac"}:
        return [
            PinDef(id="pos", name="+", dx=0, dy=-40, direction="up"),
            PinDef(id="neg", name="-", dx=0, dy=40, direction="down"),
        ]
    if kind == "gnd":
        return [PinDef(id="1", name="GND", dx=0, dy=-20, direction="up")]
    if kind == "vcc":
        return [PinDef(id="1", name="VCC", dx=0, dy=20, direction="down")]
    if kind == "mosfet_n":
        return [
            PinDef(id="G", name="G", dx=-40, dy=0, direction="left"),
            PinDef(id="D", name="D", dx=20, dy=-40, direction="up"),
            PinDef(id="S", name="S", dx=20, dy=40, direction="down"),
        ]
    if kind == "bjt_npn":
        return [
            PinDef(id="B", name="B", dx=-40, dy=0, direction="left"),
            PinDef(id="C", name="C", dx=20, dy=-40, direction="up"),
            PinDef(id="E", name="E", dx=20, dy=40, direction="down"),
        ]
    if kind == "opamp":
        return [
            PinDef(id="IN+", name="+", dx=-50, dy=-16, direction="left"),
            PinDef(id="IN-", name="-", dx=-50, dy=16, direction="left"),
            PinDef(id="OUT", name="OUT", dx=50, dy=0, direction="right"),
        ]
    if kind == "transformer":
        return [
            PinDef(id="P1", name="P1", dx=-40, dy=-20, direction="left"),
            PinDef(id="P2", name="P2", dx=-40, dy=20, direction="left"),
            PinDef(id="S1", name="S1", dx=40, dy=-20, direction="right"),
            PinDef(id="S2", name="S2", dx=40, dy=20, direction="right"),
        ]
    if kind in {"ic_mcu", "gate_driver"}:
        hw = max(width, 130.0) / 2
        hh = max(height, 96.0) / 2
        return [
            PinDef(id="L1", name="IN1", dx=-hw, dy=-20, direction="left"),
            PinDef(id="L2", name="IN2", dx=-hw, dy=20, direction="left"),
            PinDef(id="R1", name="OUT1", dx=hw, dy=-20, direction="right"),
            PinDef(id="R2", name="OUT2", dx=hw, dy=20, direction="right"),
            PinDef(id="VCC", name="VCC", dx=0, dy=-hh, direction="up"),
            PinDef(id="GND", name="GND", dx=0, dy=hh, direction="down"),
        ]
    if kind == "summing":
        return [
            PinDef(id="in", name="+", dx=-28, dy=0, direction="left"),
            PinDef(id="fb", name="-", dx=0, dy=28, direction="down"),
            PinDef(id="out", name="OUT", dx=28, dy=0, direction="right"),
        ]
    # Block diagram nodes
    hw = width / 2
    hh = height / 2
    return [
        PinDef(id="in", name="IN", dx=-hw, dy=0, direction="left"),
        PinDef(id="out", name="OUT", dx=hw, dy=0, direction="right"),
        PinDef(id="top", name="TOP", dx=0, dy=-hh, direction="up"),
        PinDef(id="bot", name="BOT", dx=0, dy=hh, direction="down"),
    ]


def ensure_node_pins(node: DiagramNode) -> DiagramNode:
    """Attach canonical pins if missing, preserving existing dimensions."""
    if not node.pins:
        if node.kind in {"ic_mcu", "gate_driver"}:
            node.width = max(node.width, 140.0)
            node.height = max(node.height, 100.0)
        elif node.kind == "summing":
            node.width = 56.0
            node.height = 56.0
        node.pins = default_pins_for_kind(node.kind, node.width, node.height)
    return node


def clarify_offline(prompt: str, mode: str) -> ClarifyResponse:
    """Generate targeted engineering clarifying questions based on prompt & mode."""
    p = prompt.lower()
    questions: list[ClarifyQuestion] = []

    if mode == "circuit":
        if any(k in p for k in ("buck", "boost", "converter", "inverter", "power", "regulator", "charger")):
            if not re.search(r"\d+\s*v", p):
                questions.append(
                    ClarifyQuestion(
                        id="voltage_rails",
                        question="What are the input and output voltage levels?",
                        options=["24V -> 5V (3A)", "12V -> 5V", "48V -> 12V", "5V -> 3.3V"],
                        default="24V -> 5V (3A)",
                    )
                )
            if "sync" not in p and "diode" not in p:
                questions.append(
                    ClarifyQuestion(
                        id="rectification",
                        question="Which rectification / switching topology do you want?",
                        options=["Asynchronous (Schottky Diode)", "Synchronous (Dual MOSFET)", "With Gate Driver IC"],
                        default="Asynchronous (Schottky Diode)",
                    )
                )
        elif any(k in p for k in ("esp32", "arduino", "stm32", "8051", "mcu", "relay", "sensor", "motor")):
            if not any(b in p for b in ("esp32", "stm32", "8051", "arduino", "pico")):
                questions.append(
                    ClarifyQuestion(
                        id="mcu_target",
                        question="Which microcontroller target should be shown?",
                        options=["ESP32 DevKit V1", "STM32F4", "Arduino Uno", "8051 (AT89C51)"],
                        default="ESP32 DevKit V1",
                    )
                )
            questions.append(
                ClarifyQuestion(
                    id="protection",
                    question="Include protection & decoupling components (flyback diode, pull-ups, bypass caps)?",
                    options=["Yes, full engineering schematic", "Minimal functional schematic"],
                    default="Yes, full engineering schematic",
                )
            )
        elif any(k in p for k in ("opamp", "op-amp", "amplifier", "filter")):
            questions.append(
                ClarifyQuestion(
                    id="gain_spec",
                    question="What amplifier configuration or gain/cutoff target?",
                    options=["Inverting Gain = -10", "Non-Inverting Gain = +11", "Unity Buffer", "Active Low-Pass 1 kHz"],
                    default="Non-Inverting Gain = +11",
                )
            )
        else:
            questions.append(
                ClarifyQuestion(
                    id="detail_level",
                    question="How detailed should the schematic be?",
                    options=["Full component values + net labels", "Clean textbook topology", "High-level subsystem schematic"],
                    default="Full component values + net labels",
                )
            )

        questions.append(
            ClarifyQuestion(
                id="standard",
                question="Which symbol standard do you prefer?",
                options=["IEEE (ANSI zigzag resistors)", "IEC (rectangular resistors)"],
                default="IEEE (ANSI zigzag resistors)",
            )
        )
    elif mode == "block":
        if "open" not in p and "closed" not in p and "feedback" not in p:
            questions.append(
                ClarifyQuestion(
                    id="loop_type",
                    question="Should the block diagram include a closed-loop feedback path?",
                    options=["Closed-loop with sensor feedback", "Open-loop forward pipeline"],
                    default="Closed-loop with sensor feedback",
                )
            )
        questions.append(
            ClarifyQuestion(
                id="detail_depth",
                question="How granular should the blocks be?",
                options=["Detailed engineering (6-8 blocks)", "Compact paper figure (4-5 blocks)"],
                default="Detailed engineering (6-8 blocks)",
            )
        )
    else:
        questions.append(
            ClarifyQuestion(
                id="visual_style",
                question="What visual style do you want for the generated image?",
                options=[
                    "Clean Engineering Technical Illustration",
                    "Photorealistic PCB / Hardware Lab Render",
                    "Minimal White-Background Paper Figure",
                ],
                default="Clean Engineering Technical Illustration",
            )
        )
        questions.append(
            ClarifyQuestion(
                id="aspect_ratio",
                question="Preferred image framing?",
                options=["16:9 Widescreen", "4:3 Paper Column", "1:1 Square"],
                default="16:9 Widescreen",
            )
        )

    return ClarifyResponse(
        needs_clarification=len(questions) > 0,
        questions=questions,
        summary="Clarifying key parameters before generating.",
        provider_used="offline",
    )


def _node(
    nid: str,
    kind: str,
    label: str,
    value: str,
    x: float,
    y: float,
    rotation: int = 0,
    width: float = 120.0,
    height: float = 64.0,
    meta: dict[str, Any] | None = None,
) -> DiagramNode:
    nd = DiagramNode(
        id=nid,
        kind=kind,
        label=label,
        value=value,
        x=x,
        y=y,
        rotation=rotation,
        width=width,
        height=height,
        meta=meta or {},
    )
    return ensure_node_pins(nd)


def _wire(
    wid: str,
    fn: str,
    fp: str,
    tn: str,
    tp: str,
    net: str = "",
    label: str = "",
    style: str = "solid",
) -> DiagramWire:
    return DiagramWire(
        id=wid,
        from_node=fn,
        from_pin=fp,
        to_node=tn,
        to_pin=tp,
        net=net,
        label=label,
        style=style,  # type: ignore[arg-type]
    )


def _build_buck_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    rails = answers.get("voltage_rails", "24V -> 5V (3A)")
    vin = "24V"
    vout = "5V"
    m = re.findall(r"(\d+(?:\.\d+)?)\s*V", rails, re.I)
    if len(m) >= 2:
        vin, vout = f"{m[0]}V", f"{m[1]}V"
    sync = "sync" in prompt.lower() or "Synchronous" in answers.get("rectification", "")
    with_drv = "Gate Driver" in answers.get("rectification", "") or "driver" in prompt.lower()

    nodes = [
        _node("V1", "vsource_dc", "V1", vin, 140, 340),
        _node("G1", "gnd", "GND", "", 140, 440),
        _node("C_IN", "capacitor_pol", "C1", "47uF / 50V", 260, 340, rotation=90),
        _node("G2", "gnd", "GND", "", 260, 440),
        _node("Q1", "mosfet_n", "Q1", "IRF540N" if not sync else "SiC HS", 420, 220, rotation=90),
        _node("L1", "inductor", "L1", "33uH", 620, 220),
        _node("C_OUT", "capacitor_pol", "C2", "220uF / 16V", 760, 340, rotation=90),
        _node("G4", "gnd", "GND", "", 760, 440),
        _node("R_LOAD", "resistor", "R_LOAD", f"Load ({vout})", 900, 340, rotation=90),
        _node("G5", "gnd", "GND", "", 900, 440),
    ]
    wires = [
        _wire("W1", "V1", "pos", "C_IN", "1", net="VIN"),
        _wire("W2", "V1", "neg", "G1", "1", net="GND"),
        _wire("W3", "C_IN", "2", "G2", "1", net="GND"),
        _wire("W4", "V1", "pos", "Q1", "D", net="VIN"),
        _wire("W5", "Q1", "S", "L1", "1", net="SW_NODE"),
        _wire("W6", "L1", "2", "C_OUT", "1", net="VOUT"),
        _wire("W7", "C_OUT", "2", "G4", "1", net="GND"),
        _wire("W8", "L1", "2", "R_LOAD", "1", net="VOUT"),
        _wire("W9", "R_LOAD", "2", "G5", "1", net="GND"),
    ]
    if sync:
        nodes.append(_node("Q2", "mosfet_n", "Q2", "LS Sync MOSFET", 520, 340))
        nodes.append(_node("G3", "gnd", "GND", "", 540, 440))
        wires.append(_wire("W10", "Q1", "S", "Q2", "D", net="SW_NODE"))
        wires.append(_wire("W11", "Q2", "S", "G3", "1", net="GND"))
    else:
        nodes.append(_node("D1", "diode", "D1", "SS34 Schottky", 520, 340, rotation=270))
        nodes.append(_node("G3", "gnd", "GND", "", 520, 440))
        wires.append(_wire("W10", "D1", "2", "Q1", "S", net="SW_NODE"))
        wires.append(_wire("W11", "D1", "1", "G3", "1", net="GND"))

    if with_drv or True:
        nodes.append(_node("U1", "gate_driver", "U1", "PWM Controller / Driver", 340, 110))
        nodes.append(_node("RG1", "resistor", "Rg", "10Ω", 420, 150))
        wires.append(_wire("W12", "U1", "R1", "RG1", "1", net="PWM_DRV"))
        wires.append(_wire("W13", "RG1", "2", "Q1", "G", net="GATE_HS"))

    return DiagramDocument(
        mode="circuit",
        title=f"{'Synchronous ' if sync else ''}Buck Converter ({vin} → {vout})",
        subtitle=f"{std} Standard • Switching DC-DC Step-Down Stage",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_boost_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    rails = answers.get("voltage_rails", "12V -> 24V")
    nodes = [
        _node("V1", "vsource_dc", "V1", "12V DC", 140, 340),
        _node("G1", "gnd", "GND", "", 140, 440),
        _node("L1", "inductor", "L1", "47uH", 300, 220),
        _node("Q1", "mosfet_n", "Q1", "IRLZ44N", 460, 340),
        _node("G2", "gnd", "GND", "", 480, 440),
        _node("RG", "resistor", "Rg", "10Ω", 340, 340),
        _node("U1", "gate_driver", "U1", "PWM Driver", 200, 130),
        _node("D1", "diode", "D1", "MBR20100", 600, 220),
        _node("C1", "capacitor_pol", "C1", "220uF / 50V", 740, 340, rotation=90),
        _node("G3", "gnd", "GND", "", 740, 440),
        _node("RL", "resistor", "R_LOAD", "Load", 880, 340, rotation=90),
        _node("G4", "gnd", "GND", "", 880, 440),
    ]
    wires = [
        _wire("W1", "V1", "pos", "L1", "1", net="VIN"),
        _wire("W2", "V1", "neg", "G1", "1", net="GND"),
        _wire("W3", "L1", "2", "Q1", "D", net="SW_NODE"),
        _wire("W4", "L1", "2", "D1", "1", net="SW_NODE"),
        _wire("W5", "Q1", "S", "G2", "1", net="GND"),
        _wire("W6", "U1", "R2", "RG", "1", net="PWM"),
        _wire("W7", "RG", "2", "Q1", "G", net="GATE"),
        _wire("W8", "D1", "2", "C1", "1", net="VOUT"),
        _wire("W9", "C1", "2", "G3", "1", net="GND"),
        _wire("W10", "D1", "2", "RL", "1", net="VOUT"),
        _wire("W11", "RL", "2", "G4", "1", net="GND"),
    ]
    return DiagramDocument(
        mode="circuit",
        title=f"Boost DC-DC Converter ({rails})",
        subtitle=f"{std} Standard • Step-Up Power Stage",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_opamp_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    spec = answers.get("gain_spec", "Non-Inverting Gain = +11")
    inv = "inverting" in spec.lower() and "non" not in spec.lower()
    if "inverting" in prompt.lower() and "non" not in prompt.lower():
        inv = True
    nodes = [
        _node("V1", "vsource_ac", "Vin", "1Vpp", 160, 340),
        _node("G1", "gnd", "GND", "", 160, 440),
        _node("R1", "resistor", "R1", "10kΩ", 320, 260 if inv else 360),
        _node("RF", "resistor", "Rf", "100kΩ", 520, 160),
        _node("U1", "opamp", "U1", "LM358", 520, 300),
        _node("G2", "gnd", "GND", "", 380, 400),
        _node("RL", "resistor", "RL", "10kΩ", 760, 360, rotation=90),
        _node("G3", "gnd", "GND", "", 760, 460),
    ]
    if inv:
        wires = [
            _wire("W1", "V1", "pos", "R1", "1", net="VIN"),
            _wire("W2", "V1", "neg", "G1", "1", net="GND"),
            _wire("W3", "R1", "2", "U1", "IN-", net="V_MINUS"),
            _wire("W4", "G2", "1", "U1", "IN+", net="GND"),
            _wire("W5", "U1", "IN-", "RF", "1", net="V_MINUS"),
            _wire("W6", "RF", "2", "U1", "OUT", net="VOUT"),
            _wire("W7", "U1", "OUT", "RL", "1", net="VOUT"),
            _wire("W8", "RL", "2", "G3", "1", net="GND"),
        ]
    else:
        wires = [
            _wire("W1", "V1", "pos", "U1", "IN+", net="VIN"),
            _wire("W2", "V1", "neg", "G1", "1", net="GND"),
            _wire("W3", "G2", "1", "R1", "1", net="GND"),
            _wire("W4", "R1", "2", "U1", "IN-", net="V_FB"),
            _wire("W5", "U1", "IN-", "RF", "1", net="V_FB"),
            _wire("W6", "RF", "2", "U1", "OUT", net="VOUT"),
            _wire("W7", "U1", "OUT", "RL", "1", net="VOUT"),
            _wire("W8", "RL", "2", "G3", "1", net="GND"),
        ]
    return DiagramDocument(
        mode="circuit",
        title=f"{'Inverting' if inv else 'Non-Inverting'} Op-Amp Amplifier",
        subtitle=f"{std} Standard • {spec}",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_mcu_driver_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    mcu = answers.get("mcu_target", "ESP32 DevKit V1")
    for name in ("ESP32", "STM32", "8051", "Arduino", "Pico"):
        if name.lower() in prompt.lower():
            mcu = name
            break
    nodes = [
        _node("VCC1", "vcc", "3V3/5V", "VCC", 280, 120),
        _node("U1", "ic_mcu", "U1", mcu, 280, 260),
        _node("G1", "gnd", "GND", "", 280, 400),
        _node("C_DEC", "capacitor", "C1", "100nF", 160, 260, rotation=90),
        _node("G0", "gnd", "GND", "", 160, 360),
        _node("R_G", "resistor", "R1", "220Ω", 460, 240),
        _node("R_PD", "resistor", "R2", "10kΩ", 560, 340, rotation=90),
        _node("G2", "gnd", "GND", "", 560, 440),
        _node("Q1", "mosfet_n", "Q1", "IRLZ44N", 660, 260),
        _node("G3", "gnd", "GND", "", 680, 400),
        _node("D_FLY", "diode", "D1", "1N4007 Flyback", 780, 160, rotation=270),
        _node("L_LOAD", "inductor", "L_LOAD", "Relay / Motor", 680, 160, rotation=90),
        _node("VCC2", "vcc", "12V", "+12V", 680, 80),
    ]
    wires = [
        _wire("W1", "VCC1", "1", "U1", "VCC", net="VCC"),
        _wire("W2", "U1", "GND", "G1", "1", net="GND"),
        _wire("W3", "VCC1", "1", "C_DEC", "1", net="VCC"),
        _wire("W4", "C_DEC", "2", "G0", "1", net="GND"),
        _wire("W5", "U1", "R1", "R_G", "1", net="GPIO_PWM"),
        _wire("W6", "R_G", "2", "Q1", "G", net="GATE"),
        _wire("W7", "R_G", "2", "R_PD", "1", net="GATE"),
        _wire("W8", "R_PD", "2", "G2", "1", net="GND"),
        _wire("W9", "Q1", "S", "G3", "1", net="GND"),
        _wire("W10", "VCC2", "1", "L_LOAD", "1", net="+12V"),
        _wire("W11", "L_LOAD", "2", "Q1", "D", net="DRAIN"),
        _wire("W12", "D_FLY", "1", "Q1", "D", net="DRAIN"),
        _wire("W13", "D_FLY", "2", "VCC2", "1", net="+12V"),
    ]
    return DiagramDocument(
        mode="circuit",
        title=f"{mcu} Low-Side MOSFET & Inductive Load Driver",
        subtitle=f"{std} Standard • With Gate Pull-Down & Flyback Protection",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_rc_filter_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    nodes = [
        _node("V1", "vsource_ac", "Vin", "AC Input", 180, 300),
        _node("G1", "gnd", "GND", "", 180, 420),
        _node("R1", "resistor", "R1", "1.6kΩ", 360, 220),
        _node("C1", "capacitor", "C1", "100nF", 520, 300, rotation=90),
        _node("G2", "gnd", "GND", "", 520, 420),
        _node("RL", "resistor", "R_OUT", "100kΩ", 680, 300, rotation=90),
        _node("G3", "gnd", "GND", "", 680, 420),
    ]
    wires = [
        _wire("W1", "V1", "pos", "R1", "1", net="VIN"),
        _wire("W2", "V1", "neg", "G1", "1", net="GND"),
        _wire("W3", "R1", "2", "C1", "1", net="VOUT"),
        _wire("W4", "C1", "2", "G2", "1", net="GND"),
        _wire("W5", "R1", "2", "RL", "1", net="VOUT"),
        _wire("W6", "RL", "2", "G3", "1", net="GND"),
    ]
    return DiagramDocument(
        mode="circuit",
        title="First-Order Low-Pass RC Filter (fc ≈ 1 kHz)",
        subtitle=f"{std} Standard • Passive Filter Network",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_generic_circuit(prompt: str, answers: dict[str, str], std: str) -> DiagramDocument:
    p = prompt.lower()
    detected: list[tuple[str, str, str]] = []
    checks = [
        ("resistor", "R", "10kΩ"),
        ("capacitor", "C", "100nF"),
        ("inductor", "L", "10uH"),
        ("diode", "D", "1N4148"),
        ("led", "LED", "Red 5mm"),
        ("mosfet", "Q", "IRFZ44N"),
        ("opamp", "U", "LM358"),
    ]
    for kw, prefix, val in checks:
        if kw in p:
            kind = "mosfet_n" if kw == "mosfet" else kw
            detected.append((kind, f"{prefix}{len(detected) + 1}", val))
    if not detected:
        detected = [
            ("resistor", "R1", "1kΩ"),
            ("led", "D1", "Green LED"),
            ("capacitor", "C1", "100nF"),
        ]

    nodes: list[DiagramNode] = [
        _node("V1", "vsource_dc", "V1", "5V DC", 140, 300),
        _node("G1", "gnd", "GND", "", 140, 420),
    ]
    wires: list[DiagramWire] = [_wire("W0", "V1", "neg", "G1", "1", net="GND")]
    prev_id, prev_pin = "V1", "pos"
    x = 320
    for idx, (kind, lbl, val) in enumerate(detected, start=1):
        nid = f"N{idx}"
        nodes.append(_node(nid, kind, lbl, val, x, 220))
        in_pin = "G" if kind == "mosfet_n" else ("IN+" if kind == "opamp" else "1")
        out_pin = "D" if kind == "mosfet_n" else ("OUT" if kind == "opamp" else "2")
        wires.append(_wire(f"W{idx}", prev_id, prev_pin, nid, in_pin, net=f"N{idx}"))
        prev_id, prev_pin = nid, out_pin
        x += 170

    nodes.append(_node("G_END", "gnd", "GND", "", x, 360))
    wires.append(_wire("W_END", prev_id, prev_pin, "G_END", "1", net="GND"))
    return DiagramDocument(
        mode="circuit",
        title=prompt.strip()[:60] or "Custom Circuit Schematic",
        subtitle=f"{std} Standard • Synthesized Offline Schematic",
        standard=std,  # type: ignore[arg-type]
        nodes=nodes,
        wires=wires,
    )


def _build_control_block(prompt: str, answers: dict[str, str]) -> DiagramDocument:
    p = prompt.lower()
    is_bess = any(k in p for k in ("bess", "grid", "frequency", "power system", "droop"))
    is_foc = any(k in p for k in ("foc", "motor", "pmsm", "clarke", "park", "svpwm"))
    closed = "Open-loop" not in answers.get("loop_type", "")

    if is_bess:
        nodes = [
            _node("B1", "block_io", "Ref Freq", "f_ref = 50.0 Hz", 110, 220, width=130, height=62),
            _node("SUM", "summing", "Σ", "+ / -", 250, 220, width=56, height=56),
            _node("B2", "block_process", "Droop & Virtual Inertia", "K_p·Δf + K_i·df/dt", 420, 220, width=165, height=74),
            _node("B3", "block_process", "BESS Inverter (REGCA1)", "P_bess, SoC Limiter", 640, 220, width=165, height=74),
            _node("B4", "plant", "14-Bus 220 kV Grid", "Swing & Load Dynamics", 860, 220, width=165, height=74),
            _node("B5", "block_io", "Grid Frequency", "f_grid (Hz)", 1050, 220, width=125, height=62),
            _node("FB", "sensor", "PMU / PLL Sensor", "Freq Measurement", 640, 380, width=160, height=64),
        ]
        wires = [
            _wire("W1", "B1", "out", "SUM", "in", label="f_ref"),
            _wire("W2", "SUM", "out", "B2", "in", label="Δf"),
            _wire("W3", "B2", "out", "B3", "in", label="P_cmd"),
            _wire("W4", "B3", "out", "B4", "in", label="ΔP_BESS"),
            _wire("W5", "B4", "out", "B5", "in", label="f_grid"),
            _wire("W6", "B4", "bot", "FB", "in", label="V_bus"),
            _wire("W7", "FB", "out", "SUM", "fb", label="f_meas", style="dashed"),
        ]
        title = "BESS Grid Frequency Regulation Control Loop"
    elif is_foc:
        nodes = [
            _node("B1", "block_io", "Speed Ref", "ω_ref", 100, 220, width=115, height=58),
            _node("SUM", "summing", "Σ", "+ / -", 220, 220, width=56, height=56),
            _node("B2", "block_process", "PI Controllers", "Speed + Id/Iq PI", 370, 220, width=145, height=68),
            _node("B3", "block_process", "Inv Park & SVPWM", "Vq,Vd → Duty", 560, 220, width=150, height=68),
            _node("B4", "plant", "3-Ph Inverter & PMSM", "V_abc → ω_m", 760, 220, width=160, height=70),
            _node("FB1", "sensor", "Clarke + Park", "I_abc → Id, Iq", 520, 380, width=150, height=62),
        ]
        wires = [
            _wire("W1", "B1", "out", "SUM", "in", label="ω*"),
            _wire("W2", "SUM", "out", "B2", "in", label="e_ω"),
            _wire("W3", "B2", "out", "B3", "in", label="Vd,Vq"),
            _wire("W4", "B3", "out", "B4", "in", label="PWM 6x", style="bus"),
            _wire("W5", "B4", "bot", "FB1", "in", label="Ia,Ib,θ"),
            _wire("W6", "FB1", "out", "SUM", "fb", label="ω, Iq", style="dashed"),
        ]
        title = "Field-Oriented Control (FOC) Block Diagram"
    else:
        nodes = [
            _node("B1", "block_io", "Reference r(t)", "Input Setpoint", 120, 220, width=130, height=60),
            _node("SUM", "summing", "Σ", "+ / -", 270, 220, width=56, height=56),
            _node("B2", "block_process", "Controller C(s)", "PID / Compensator", 440, 220, width=155, height=68),
            _node("B3", "gain", "Actuator / Driver", "Gain K", 630, 220, width=140, height=66),
            _node("B4", "plant", "Plant G(s)", "Physical System", 820, 220, width=150, height=68),
            _node("B5", "block_io", "Output y(t)", "Controlled Var", 1010, 220, width=130, height=60),
        ]
        wires = [
            _wire("W1", "B1", "out", "SUM", "in", label="r(t)"),
            _wire("W2", "SUM", "out", "B2", "in", label="e(t)"),
            _wire("W3", "B2", "out", "B3", "in", label="u(t)"),
            _wire("W4", "B3", "out", "B4", "in", label="u_act"),
            _wire("W5", "B4", "out", "B5", "in", label="y(t)"),
        ]
        if closed:
            nodes.append(_node("FB", "sensor", "Feedback Sensor H(s)", "Measurement", 630, 380, width=165, height=64))
            wires.append(_wire("W6", "B4", "bot", "FB", "in", label="y(t)"))
            wires.append(_wire("W7", "FB", "out", "SUM", "fb", label="y_m(t)", style="dashed"))
        title = prompt.strip()[:60] or "Closed-Loop Control Block Diagram"

    return DiagramDocument(
        mode="block",
        title=title,
        subtitle="IEEE Control & Signal Flow Architecture",
        standard="IEEE",
        nodes=nodes,
        wires=wires,
    )


def _build_pipeline_block(prompt: str, answers: dict[str, str]) -> DiagramDocument:
    # Split custom clauses if prompt looks like a custom pipeline
    raw_parts = [s.strip() for s in re.split(r"->|→|\bthen\b|,", prompt) if len(s.strip()) > 2]
    if len(raw_parts) >= 3 and len(raw_parts) <= 7:
        nodes = []
        wires = []
        x0 = 130
        step = min(210, max(165, int(940 / len(raw_parts))))
        for idx, part in enumerate(raw_parts):
            kind = "block_io" if idx in (0, len(raw_parts) - 1) else "block_process"
            nid = f"B{idx+1}"
            lbl = part[:28] + ("…" if len(part) > 28 else "")
            nodes.append(_node(nid, kind, lbl, f"Stage {idx+1}", x0 + idx * step, 240, width=148, height=68))
            if idx > 0:
                wires.append(_wire(f"W{idx}", f"B{idx}", "out", nid, "in"))
        if "Closed-loop" in answers.get("loop_type", ""):
            nodes.append(_node("FB", "sensor", "Feedback / Telemetry", "Monitor Loop", x0 + (len(raw_parts) * step) // 2 - 80, 400, width=165, height=62))
            wires.append(_wire("W_FB1", f"B{len(raw_parts)}", "bot", "FB", "in"))
            wires.append(_wire("W_FB2", "FB", "out", "B1", "bot", style="dashed"))
        return DiagramDocument(
            mode="block",
            title=prompt.strip()[:60],
            subtitle="System Pipeline Block Diagram",
            standard="IEEE",
            nodes=nodes,
            wires=wires,
        )

    nodes = [
        _node("B1", "sensor", "Sensing & Acquisition", "Hall / IMU / ADC", 140, 220, width=155, height=68),
        _node("B2", "block_process", "Signal Conditioning", "Anti-Alias + Gain", 340, 220, width=155, height=68),
        _node("B3", "block_process", "Edge MCU / Compute", "ESP32 / Python DSP", 540, 220, width=155, height=68),
        _node("B4", "block_decision", "Threshold / AI Check", "Anomaly?", 740, 220, width=140, height=76),
        _node("B5", "block_io", "Actuator & Telemetry", "MQTT / Alert / UI", 950, 220, width=155, height=68),
        _node("B6", "sensor", "Calibration & Logging", "Immutable Raw Data", 540, 380, width=170, height=64),
    ]
    wires = [
        _wire("W1", "B1", "out", "B2", "in", label="Analog"),
        _wire("W2", "B2", "out", "B3", "in", label="SPI/I2C", style="bus"),
        _wire("W3", "B3", "out", "B4", "in", label="Features"),
        _wire("W4", "B4", "out", "B5", "in", label="Trigger"),
        _wire("W5", "B3", "bot", "B6", "top", label="Log", style="dashed"),
    ]
    return DiagramDocument(
        mode="block",
        title=prompt.strip()[:60] or "Embedded & Edge AI Architecture",
        subtitle="System Architecture Block Diagram",
        standard="IEEE",
        nodes=nodes,
        wires=wires,
    )


def generate_offline(prompt: str, mode: str, answers: dict[str, str] | None = None) -> DiagramDocument:
    """Synthesize a clean structured circuit or block diagram offline."""
    ans = answers or {}
    p = prompt.lower()
    std = "IEC" if "IEC" in ans.get("standard", "") or "iec" in p else "IEEE"

    if mode == "circuit":
        if "boost" in p:
            return _build_boost_circuit(prompt, ans, std)
        if any(k in p for k in ("buck", "step-down", "converter", "dc-dc", "regulator")):
            return _build_buck_circuit(prompt, ans, std)
        if any(k in p for k in ("opamp", "op-amp", "amplifier", "inverting", "buffer")):
            return _build_opamp_circuit(prompt, ans, std)
        if any(k in p for k in ("esp32", "stm32", "arduino", "8051", "mcu", "relay", "mosfet driver", "motor")):
            return _build_mcu_driver_circuit(prompt, ans, std)
        if any(k in p for k in ("rc", "filter", "low pass", "low-pass", "high pass", "divider")):
            return _build_rc_filter_circuit(prompt, ans, std)
        return _build_generic_circuit(prompt, ans, std)

    # Block mode
    if any(k in p for k in ("pid", "control", "bess", "frequency", "foc", "motor", "feedback", "loop", "droop", "mppt")):
        return _build_control_block(prompt, ans)
    return _build_pipeline_block(prompt, ans)


def _find_targeted_nodes(doc: DiagramDocument, markers: list[SpatialMarker]) -> list[DiagramNode]:
    if not markers:
        return []
    target_ids: set[str] = set()
    for m in markers:
        target_ids.update(m.target_node_ids)
    if target_ids:
        return [n for n in doc.nodes if n.id in target_ids]

    matched: list[DiagramNode] = []
    for m in markers:
        if m.kind == "box":
            x1, x2 = min(m.x, m.x + m.width), max(m.x, m.x + m.width)
            y1, y2 = min(m.y, m.y + m.height), max(m.y, m.y + m.height)
            for n in doc.nodes:
                if x1 - 30 <= n.x <= x2 + 30 and y1 - 30 <= n.y <= y2 + 30:
                    matched.append(n)
        elif m.kind == "point":
            best = min(
                doc.nodes,
                key=lambda n: math.hypot(n.x - m.x, n.y - m.y),
                default=None,
            )
            if best and math.hypot(best.x - m.x, best.y - m.y) <= 130:
                matched.append(best)
    return matched


def edit_region_offline(
    diagram: DiagramDocument,
    instruction: str,
    markers: list[SpatialMarker],
) -> tuple[DiagramDocument, str]:
    """Apply deterministic surgical edits to marked nodes/points/areas."""
    doc = copy.deepcopy(diagram)
    inst = instruction.strip()
    low = inst.lower()
    targets = _find_targeted_nodes(doc, markers)
    anchor_x = markers[0].x + (markers[0].width / 2 if markers[0].kind == "box" else 0) if markers else 520.0
    anchor_y = markers[0].y + (markers[0].height / 2 if markers[0].kind == "box" else 0) if markers else 280.0

    changes: list[str] = []

    # 1. Delete targeted nodes
    if any(w in low for w in ("delete", "remove")) and targets and "add" not in low:
        rm_ids = {n.id for n in targets}
        doc.nodes = [n for n in doc.nodes if n.id not in rm_ids]
        doc.wires = [w for w in doc.wires if w.from_node not in rm_ids and w.to_node not in rm_ids]
        return doc, f"Removed {', '.join(sorted(rm_ids))} inside marked region."

    # 2. Rotate targeted nodes
    if "rotate" in low and targets:
        deg = 90
        m_deg = re.search(r"(\d+)", low)
        if m_deg:
            deg = int(m_deg.group(1))
        for n in targets:
            n.rotation = (n.rotation + deg) % 360
        return doc, f"Rotated {', '.join(n.label or n.id for n in targets)} by {deg}°."

    # 3. Replace kind if requested
    kind_aliases = {
        "mosfet": "mosfet_n",
        "bjt": "bjt_npn",
        "zener": "zener",
        "schottky": "diode",
        "diode": "diode",
        "led": "led",
        "resistor": "resistor",
        "capacitor": "capacitor",
        "inductor": "inductor",
        "opamp": "opamp",
        "op-amp": "opamp",
        "pid": "block_process",
        "summing": "summing",
        "sensor": "sensor",
        "decision": "block_decision",
    }
    if any(k in low for k in ("replace", "swap", "change to", "convert to", "make it")) and targets:
        new_kind = None
        for kw, mapped in kind_aliases.items():
            if kw in low:
                new_kind = mapped
                break
        if new_kind:
            for n in targets:
                n.kind = new_kind
                n.pins = []
                ensure_node_pins(n)
                changes.append(f"converted {n.label or n.id} -> {new_kind}")

    # 4. Split block into two blocks
    if "split" in low and targets and doc.mode == "block":
        tgt = targets[0]
        parts = re.split(r"\binto\b|\band\b|\+", inst, flags=re.I)
        names = [p.strip(" .") for p in parts[1:] if p.strip(" .")] if len(parts) > 1 else [f"{tgt.label} A", f"{tgt.label} B"]
        if len(names) < 2:
            names = [f"{tgt.label} Stage 1", f"{tgt.label} Stage 2"]
        new_id = f"{tgt.id}_B"
        tgt.label = names[0][:28]
        tgt.x -= 85
        new_node = _node(new_id, tgt.kind, names[1][:28], tgt.value, tgt.x + 180, tgt.y, width=tgt.width, height=tgt.height)
        doc.nodes.append(new_node)
        for w in doc.wires:
            if w.from_node == tgt.id:
                w.from_node = new_id
        doc.wires.append(_wire(f"W_{new_id}", tgt.id, "out", new_id, "in"))
        return doc, f"Split {tgt.id} into '{tgt.label}' -> '{new_node.label}'."

    # 5. Add new component/block near marked point
    if any(k in low for k in ("add ", "insert ", "place ")):
        add_kind = "resistor" if doc.mode == "circuit" else "block_process"
        add_val = ""
        add_lbl = "NEW"
        for kw, mapped in kind_aliases.items():
            if kw in low:
                add_kind = mapped
                break
        m_val = re.search(r"(\d+(?:\.\d+)?\s*(?:kΩ|MΩ|Ω|k|ohm|uF|µF|nF|pF|uH|mH|V|A|Hz))", inst, re.I)
        if m_val:
            add_val = m_val.group(1)
        if doc.mode == "circuit":
            prefix = {"resistor": "R", "capacitor": "C", "inductor": "L", "diode": "D", "zener": "DZ", "led": "LED", "mosfet_n": "Q"}.get(add_kind, "U")
            add_lbl = f"{prefix}{len(doc.nodes) + 1}"
            if not add_val and "flyback" in low:
                add_val = "1N4007 Flyback"
            elif not add_val and "decoupling" in low:
                add_val = "100nF"
        else:
            m_named = re.search(r"(?:add|insert)\s+(?:a\s+|an\s+)?(?:block\s+)?(.+)", inst, re.I)
            add_lbl = (m_named.group(1)[:26] if m_named else f"Block {len(doc.nodes) + 1}")
        nid = f"N_{len(doc.nodes) + 1}"
        nx = round((targets[0].x if targets else anchor_x) + 110, 1)
        ny = round((targets[0].y if targets else anchor_y) + 70, 1)
        new_nd = _node(nid, add_kind, add_lbl, add_val, nx, ny)
        doc.nodes.append(new_nd)
        if targets:
            src = targets[0]
            sp = src.pins[-1].id if src.pins else "out"
            dp = new_nd.pins[0].id if new_nd.pins else "in"
            doc.wires.append(_wire(f"W_{nid}", src.id, sp, new_nd.id, dp, net="PATCH"))
        return doc, f"Added {add_lbl} ({add_kind}) at marked area."

    # 6. Update value or label on targeted nodes
    m_to = re.search(r"(?:value|to|set|rename|label|make)\s+(?:to\s+|as\s+)?[\"']?([^\"',;]+)[\"']?", inst, re.I)
    if targets and (m_to or not changes):
        new_text = m_to.group(1).strip() if m_to else inst[:32]
        for n in targets:
            if any(w in low for w in ("rename", "label", "title", "name")):
                n.label = new_text
                changes.append(f"renamed {n.id} to '{new_text}'")
            else:
                n.value = new_text
                changes.append(f"updated {n.label or n.id} value to '{new_text}'")

    if not changes and not targets:
        # Place an annotation or new node right at the marked point
        nid = f"N_{len(doc.nodes) + 1}"
        kind = "resistor" if doc.mode == "circuit" else "block_process"
        new_nd = _node(nid, kind, inst[:24], "", round(anchor_x, 1), round(anchor_y, 1))
        doc.nodes.append(new_nd)
        changes.append(f"placed '{inst[:24]}' at marked point ({int(anchor_x)}, {int(anchor_y)})")

    return doc, "Applied edit: " + "; ".join(changes)
