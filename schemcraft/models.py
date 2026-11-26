"""Pydantic data models for SchemCraft Studio."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


DiagramMode = Literal["circuit", "block", "image"]
ThemeMode = Literal["blueprint", "light", "ieee"]
BackendProvider = Literal["auto", "offline", "gemini", "openai", "ollama"]


class PinDef(BaseModel):
    id: str
    name: str
    dx: float
    dy: float
    direction: Literal["left", "right", "up", "down", "passive"] = "passive"


class DiagramNode(BaseModel):
    id: str
    kind: str  # e.g. resistor, capacitor, mosfet_n, opamp, block_process, summing, etc.
    label: str = ""
    value: str = ""
    x: float
    y: float
    rotation: int = 0
    width: float = 120.0
    height: float = 64.0
    pins: list[PinDef] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class DiagramWire(BaseModel):
    id: str
    from_node: str
    from_pin: str
    to_node: str
    to_pin: str
    label: str = ""
    net: str = ""
    style: Literal["solid", "dashed", "bus"] = "solid"
    waypoints: list[list[float]] = Field(default_factory=list)


class DiagramDocument(BaseModel):
    mode: Literal["circuit", "block"] = "circuit"
    title: str = "Untitled Diagram"
    subtitle: str = ""
    standard: Literal["IEEE", "IEC"] = "IEEE"
    width: float = 1200.0
    height: float = 760.0
    nodes: list[DiagramNode] = Field(default_factory=list)
    wires: list[DiagramWire] = Field(default_factory=list)
    annotations: list[dict[str, Any]] = Field(default_factory=list)


class SpatialMarker(BaseModel):
    kind: Literal["point", "box", "lasso"] = "box"
    id: str = "M1"
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    points: list[list[float]] = Field(default_factory=list)
    target_node_ids: list[str] = Field(default_factory=list)
    target_wire_ids: list[str] = Field(default_factory=list)
    note: str = ""


class ClarifyQuestion(BaseModel):
    id: str
    question: str
    options: list[str] = Field(default_factory=list)
    default: str = ""
    allow_custom: bool = True


class ClarifyRequest(BaseModel):
    prompt: str
    mode: DiagramMode = "circuit"
    provider: BackendProvider = "auto"
    existing_diagram: DiagramDocument | None = None


class ClarifyResponse(BaseModel):
    needs_clarification: bool
    questions: list[ClarifyQuestion] = Field(default_factory=list)
    summary: str = ""
    provider_used: str = "offline"


class GenerateRequest(BaseModel):
    prompt: str
    mode: DiagramMode = "circuit"
    provider: BackendProvider = "auto"
    answers: dict[str, str] = Field(default_factory=dict)
    theme: ThemeMode = "blueprint"
    aspect_ratio: str = "16:9"


class EditRegionRequest(BaseModel):
    instruction: str
    mode: DiagramMode = "circuit"
    provider: BackendProvider = "auto"
    diagram: DiagramDocument | None = None
    markers: list[SpatialMarker] = Field(default_factory=list)
    image_data_url: str | None = None
    mask_data_url: str | None = None
    snapshot_data_url: str | None = None


class GenerationResponse(BaseModel):
    mode: DiagramMode
    provider_used: str
    message: str
    diagram: DiagramDocument | None = None
    image_data_url: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ProviderSettings(BaseModel):
    gemini_api_key: str = ""
    gemini_text_model: str = "gemini-2.5-flash"
    gemini_image_model: str = "gemini-2.5-flash-image"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_text_model: str = "gpt-4o-mini"
    openai_image_model: str = "gpt-image-1"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    default_provider: BackendProvider = "auto"


class ExportRequest(BaseModel):
    format: Literal["svg", "png", "pdf", "kicad_sch", "mermaid", "bom_csv", "json"]
    diagram: DiagramDocument | None = None
    svg_markup: str | None = None
    image_data_url: str | None = None
    dpi: int = 300
    theme: ThemeMode = "ieee"


class SavedProject(BaseModel):
    id: str
    name: str
    mode: DiagramMode
    updated_at: str
    diagram: DiagramDocument | None = None
    image_data_url: str | None = None
    history: list[dict[str, Any]] = Field(default_factory=list)
