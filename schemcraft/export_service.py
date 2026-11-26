"""Publication-grade PNG (300 DPI), Vector PDF, and SVG export service."""

from __future__ import annotations

import base64
import io
import math
from typing import Literal

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Polygon
from PIL import Image

from .models import DiagramDocument, DiagramNode, ThemeMode


def _pin_abs(node: DiagramNode, pin_id: str) -> tuple[float, float]:
    pin = next((p for p in node.pins if p.id == pin_id), None)
    dx = pin.dx if pin else 0.0
    dy = pin.dy if pin else 0.0
    rad = math.radians(node.rotation)
    rx = dx * math.cos(rad) - dy * math.sin(rad)
    ry = dx * math.sin(rad) + dy * math.cos(rad)
    return node.x + rx, node.y + ry


def render_diagram_matplotlib(
    diagram: DiagramDocument,
    fmt: Literal["png", "pdf"],
    dpi: int = 300,
    theme: ThemeMode = "ieee",
) -> bytes:
    """Render DiagramDocument to high-DPI PNG or crisp vector PDF."""
    if theme == "blueprint":
        bg, fg, accent, box_fill = "#0B1220", "#E2E8F0", "#38BDF8", "#162238"
    elif theme == "light":
        bg, fg, accent, box_fill = "#F8FAFC", "#0F172A", "#0284C7", "#FFFFFF"
    else:  # ieee monochrome publication style
        bg, fg, accent, box_fill = "#FFFFFF", "#000000", "#000000", "#FFFFFF"

    fig_w = max(8.0, diagram.width / 110.0)
    fig_h = max(5.2, diagram.height / 110.0)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), facecolor=bg)
    ax.set_facecolor(bg)
    ax.set_xlim(0, diagram.width)
    ax.set_ylim(diagram.height, 0)  # SVG top-down coordinate system
    ax.axis("off")

    if diagram.title:
        ax.text(
            40,
            34,
            diagram.title,
            color=fg,
            fontsize=13,
            fontweight="bold",
            fontfamily="serif" if theme == "ieee" else "sans-serif",
        )
    if diagram.subtitle:
        ax.text(
            40,
            56,
            diagram.subtitle,
            color=accent if theme != "ieee" else "#333333",
            fontsize=9,
            fontfamily="serif" if theme == "ieee" else "sans-serif",
        )

    node_map = {n.id: n for n in diagram.nodes}

    # Draw orthogonal wires
    for w in diagram.wires:
        fn = node_map.get(w.from_node)
        tn = node_map.get(w.to_node)
        if not fn or not tn:
            continue
        x1, y1 = _pin_abs(fn, w.from_pin)
        x2, y2 = _pin_abs(tn, w.to_pin)
        mid_x = (x1 + x2) / 2
        ls = "--" if w.style == "dashed" else "-"
        lw = 2.4 if w.style == "bus" else 1.4
        xs = [x1, mid_x, mid_x, x2]
        ys = [y1, y1, y2, y2]
        ax.plot(xs, ys, color=fg, linestyle=ls, linewidth=lw, zorder=1)
        if diagram.mode == "block":
            # Arrowhead at destination
            dx = x2 - mid_x
            dy = y2 - y2
            if abs(dx) < 1e-3:
                dx = x2 - x1
                dy = y2 - y1
            ax.annotate(
                "",
                xy=(x2, y2),
                xytext=(mid_x if abs(x2 - mid_x) > 4 else x1, y2 if abs(x2 - mid_x) > 4 else y1),
                arrowprops=dict(arrowstyle="-|>", color=fg, lw=lw, shrinkA=0, shrinkB=0),
                zorder=2,
            )
        if w.label or w.net:
            ax.text(
                mid_x,
                (y1 + y2) / 2 - 8,
                w.label or w.net,
                color=accent,
                fontsize=7.5,
                ha="center",
                va="bottom",
                bbox=dict(boxstyle="round,pad=0.15", facecolor=bg, edgecolor="none", alpha=0.85),
            )

    # Draw nodes
    for n in diagram.nodes:
        if n.kind == "summing":
            circ = Circle((n.x, n.y), 26, facecolor=box_fill, edgecolor=fg, linewidth=1.6, zorder=3)
            ax.add_patch(circ)
            ax.text(n.x, n.y, "Σ", color=fg, fontsize=12, fontweight="bold", ha="center", va="center", zorder=4)
        elif n.kind == "block_decision":
            hw, hh = n.width / 2, n.height / 2
            poly = Polygon(
                [(n.x, n.y - hh), (n.x + hw, n.y), (n.x, n.y + hh), (n.x - hw, n.y)],
                closed=True,
                facecolor=box_fill,
                edgecolor=fg,
                linewidth=1.6,
                zorder=3,
            )
            ax.add_patch(poly)
            ax.text(n.x, n.y, n.label, color=fg, fontsize=8.5, fontweight="bold", ha="center", va="center", zorder=4)
        elif n.kind == "gnd":
            ax.plot([n.x, n.x], [n.y - 20, n.y], color=fg, lw=1.6, zorder=3)
            ax.plot([n.x - 16, n.x + 16], [n.y, n.y], color=fg, lw=1.8, zorder=3)
            ax.plot([n.x - 10, n.x + 10], [n.y + 6, n.y + 6], color=fg, lw=1.5, zorder=3)
            ax.plot([n.x - 4, n.x + 4], [n.y + 12, n.y + 12], color=fg, lw=1.2, zorder=3)
        elif n.kind == "vcc":
            ax.plot([n.x, n.x], [n.y + 20, n.y - 4], color=fg, lw=1.6, zorder=3)
            ax.plot([n.x - 12, n.x, n.x + 12], [n.y + 4, n.y - 8, n.y + 4], color=fg, lw=1.6, zorder=3)
            ax.text(n.x, n.y - 14, n.value or n.label or "VCC", color=fg, fontsize=8, fontweight="bold", ha="center")
        else:
            w = n.width if diagram.mode == "block" or n.kind in {"ic_mcu", "gate_driver"} else 80
            h = n.height if diagram.mode == "block" or n.kind in {"ic_mcu", "gate_driver"} else 44
            rect = FancyBboxPatch(
                (n.x - w / 2, n.y - h / 2),
                w,
                h,
                boxstyle="round,pad=0.2,rounding_size=6" if diagram.mode == "block" else "square,pad=0.1",
                facecolor=box_fill,
                edgecolor=accent if (theme != "ieee" and n.kind in {"ic_mcu", "gate_driver", "plant"}) else fg,
                linewidth=1.5,
                zorder=3,
            )
            ax.add_patch(rect)
            ax.text(n.x, n.y - (6 if n.value else 0), n.label or n.kind, color=fg, fontsize=8.5, fontweight="bold", ha="center", va="center", zorder=4)
            if n.value:
                ax.text(n.x, n.y + 11, n.value, color=accent if theme != "ieee" else "#222222", fontsize=7.5, ha="center", va="center", zorder=4)

    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi, bbox_inches="tight", facecolor=bg)
    plt.close(fig)
    return buf.getvalue()


def convert_image_data_url(image_data_url: str, fmt: Literal["png", "pdf"]) -> bytes:
    """Export a raster image data URL to PNG or PDF bytes."""
    _, raw = image_data_url.split(",", 1)
    img = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PDF" if fmt == "pdf" else "PNG")
    return buf.getvalue()
