"""Unified AI provider adapters: Gemini, OpenAI-compatible, Ollama, and Offline fallback."""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

import httpx
from PIL import Image, ImageDraw

from .models import (
    BackendProvider,
    ClarifyQuestion,
    ClarifyResponse,
    DiagramDocument,
    DiagramMode,
    DiagramNode,
    DiagramWire,
    GenerationResponse,
    ProviderSettings,
    SpatialMarker,
)
from .offline_engine import (
    clarify_offline,
    edit_region_offline,
    ensure_node_pins,
    generate_offline,
)

SUPPORTED_KINDS = (
    "Circuit kinds: resistor, capacitor, capacitor_pol, inductor, diode, zener, led, "
    "mosfet_n, bjt_npn, opamp, vsource_dc, vsource_ac, gnd, vcc, switch, transformer, ic_mcu, gate_driver. "
    "Block kinds: block_process, block_io, block_decision, summing, gain, sensor, plant, mux."
)

DIAGRAM_JSON_RULES = f"""
Return ONLY valid JSON (no markdown fences) matching this exact schema:
{{
  "mode": "circuit" | "block",
  "title": "Short descriptive title",
  "subtitle": "Short technical subtitle",
  "standard": "IEEE" | "IEC",
  "width": 1200,
  "height": 760,
  "nodes": [
    {{
      "id": "unique_short_id",
      "kind": "<supported kind>",
      "label": "R1 / Block Name",
      "value": "10kΩ / Transfer Func / Specs",
      "x": 140,
      "y": 240,
      "rotation": 0,
      "width": 140,
      "height": 68
    }}
  ],
  "wires": [
    {{
      "id": "W1",
      "from_node": "node_id",
      "from_pin": "pin_id",
      "to_node": "node_id",
      "to_pin": "pin_id",
      "label": "optional signal label",
      "net": "optional net name",
      "style": "solid" | "dashed" | "bus"
    }}
  ]
}}
{SUPPORTED_KINDS}
Pin IDs by kind:
- resistor/capacitor/capacitor_pol/inductor/diode/zener/led/switch: "1", "2"
- vsource_dc/vsource_ac: "pos", "neg"
- gnd: "1" | vcc: "1"
- mosfet_n: "G", "D", "S" | bjt_npn: "B", "C", "E"
- opamp: "IN+", "IN-", "OUT"
- transformer: "P1", "P2", "S1", "S2"
- ic_mcu/gate_driver: "L1", "L2", "R1", "R2", "VCC", "GND"
- summing: "in", "fb", "out"
- block_process/block_io/block_decision/gain/sensor/plant/mux: "in", "out", "top", "bot"
Place nodes neatly on a 20px grid between x=100..1080 and y=100..640 with ample spacing (>=140px).
"""


def _extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def _normalize_diagram(data: dict[str, Any], expected_mode: str) -> DiagramDocument:
    mode = data.get("mode", expected_mode)
    if mode not in ("circuit", "block"):
        mode = "circuit" if expected_mode == "circuit" else "block"
    nodes: list[DiagramNode] = []
    for idx, raw_n in enumerate(data.get("nodes", [])):
        nd = DiagramNode(
            id=str(raw_n.get("id") or f"N{idx+1}"),
            kind=str(raw_n.get("kind") or ("resistor" if mode == "circuit" else "block_process")),
            label=str(raw_n.get("label") or ""),
            value=str(raw_n.get("value") or ""),
            x=float(raw_n.get("x", 160 + idx * 140)),
            y=float(raw_n.get("y", 240)),
            rotation=int(raw_n.get("rotation", 0)),
            width=float(raw_n.get("width", 140 if mode == "block" else 120)),
            height=float(raw_n.get("height", 68 if mode == "block" else 64)),
            meta=raw_n.get("meta") if isinstance(raw_n.get("meta"), dict) else {},
        )
        nodes.append(ensure_node_pins(nd))

    valid_ids = {n.id: {p.id for p in n.pins} for n in nodes}
    wires: list[DiagramWire] = []
    for idx, raw_w in enumerate(data.get("wires", [])):
        fn = str(raw_w.get("from_node", ""))
        tn = str(raw_w.get("to_node", ""))
        if fn not in valid_ids or tn not in valid_ids:
            continue
        fp = str(raw_w.get("from_pin", ""))
        tp = str(raw_w.get("to_pin", ""))
        if fp not in valid_ids[fn] and valid_ids[fn]:
            fp = next(iter(valid_ids[fn]))
        if tp not in valid_ids[tn] and valid_ids[tn]:
            tp = next(iter(valid_ids[tn]))
        style = raw_w.get("style", "solid")
        if style not in ("solid", "dashed", "bus"):
            style = "solid"
        wires.append(
            DiagramWire(
                id=str(raw_w.get("id") or f"W{idx+1}"),
                from_node=fn,
                from_pin=fp,
                to_node=tn,
                to_pin=tp,
                label=str(raw_w.get("label", "")),
                net=str(raw_w.get("net", "")),
                style=style,
            )
        )

    std = data.get("standard", "IEEE")
    if std not in ("IEEE", "IEC"):
        std = "IEEE"
    return DiagramDocument(
        mode=mode,  # type: ignore[arg-type]
        title=str(data.get("title", "AI Generated Diagram")),
        subtitle=str(data.get("subtitle", "")),
        standard=std,  # type: ignore[arg-type]
        width=float(data.get("width", 1200)),
        height=float(data.get("height", 760)),
        nodes=nodes,
        wires=wires,
    )


def _decode_data_url(data_url: str) -> tuple[str, bytes]:
    header, b64 = data_url.split(",", 1)
    mime = "image/png"
    if ":" in header and ";" in header:
        mime = header.split(":", 1)[1].split(";", 1)[0]
    return mime, base64.b64decode(b64)


def _encode_data_url(raw_bytes: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"


def _generate_offline_raster_placeholder(
    prompt: str, aspect_ratio: str = "16:9", base_data_url: str | None = None, instruction: str = ""
) -> str:
    """Create a clean engineering blueprint placeholder/annotated image when no image API is configured."""
    size_map = {"16:9": (1280, 720), "4:3": (1024, 768), "1:1": (900, 900)}
    w, h = size_map.get(aspect_ratio.split()[0], (1280, 720))
    if base_data_url:
        _, raw = _decode_data_url(base_data_url)
        img = Image.open(io.BytesIO(raw)).convert("RGBA")
    else:
        img = Image.new("RGBA", (w, h), (15, 23, 42, 255))
        draw = ImageDraw.Draw(img)
        for gx in range(0, w, 40):
            draw.line([(gx, 0), (gx, h)], fill=(30, 41, 59, 255), width=1)
        for gy in range(0, h, 40):
            draw.line([(0, gy), (w, gy)], fill=(30, 41, 59, 255), width=1)
        draw.rectangle([36, 36, w - 36, h - 36], outline=(56, 189, 248, 255), width=3)
        draw.text((64, 64), "SCHEMCRAFT IMAGE CANVAS (LOCAL PREVIEW)", fill=(56, 189, 248, 255))
        draw.text((64, 110), f"Prompt: {prompt[:96]}", fill=(226, 232, 240, 255))
        draw.text(
            (64, 150),
            "Configure Gemini or OpenAI API key in Settings for photorealistic AI raster generation & inpainting.",
            fill=(148, 163, 184, 255),
        )
    if instruction:
        draw = ImageDraw.Draw(img)
        draw.rectangle([48, img.height - 86, img.width - 48, img.height - 36], fill=(15, 23, 42, 220), outline=(245, 158, 11, 255), width=2)
        draw.text((64, img.height - 68), f"Marked Edit Applied (Preview): {instruction[:90]}", fill=(253, 224, 71, 255))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return _encode_data_url(buf.getvalue(), "image/png")


async def _ollama_available(base_url: str) -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get(f"{base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                return [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
    except Exception:
        pass
    return []


async def list_ollama_models(settings: ProviderSettings) -> list[str]:
    return await _ollama_available(settings.ollama_base_url)


async def _call_gemini_text(
    settings: ProviderSettings,
    prompt_text: str,
    image_data_url: str | None = None,
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_text_model}:generateContent?key={settings.gemini_api_key}"
    )
    parts: list[dict[str, Any]] = [{"text": prompt_text}]
    if image_data_url:
        mime, raw = _decode_data_url(image_data_url)
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(raw).decode("ascii")}})
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def _call_gemini_image(
    settings: ProviderSettings,
    prompt_text: str,
    base_image_url: str | None = None,
    mask_image_url: str | None = None,
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_image_model}:generateContent?key={settings.gemini_api_key}"
    )
    parts: list[dict[str, Any]] = [{"text": prompt_text}]
    if base_image_url:
        mime, raw = _decode_data_url(base_image_url)
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(raw).decode("ascii")}})
    if mask_image_url:
        mime, raw = _decode_data_url(mask_image_url)
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(raw).decode("ascii")}})
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
        for part in data["candidates"][0]["content"]["parts"]:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return f"data:{mime};base64,{inline['data']}"
        raise RuntimeError("Gemini image model did not return an image payload.")


async def _call_openai_text(
    settings: ProviderSettings,
    prompt_text: str,
    image_data_url: str | None = None,
) -> str:
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
    content: Any = prompt_text
    if image_data_url:
        content = [
            {"type": "text", "text": prompt_text},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
    payload = {
        "model": settings.openai_text_model,
        "messages": [
            {"role": "system", "content": "You are an expert Electrical & Electronics Engineering diagram synthesis AI. Always output valid JSON."},
            {"role": "user", "content": content},
        ],
        "temperature": 0.25,
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


async def _call_openai_image(
    settings: ProviderSettings,
    prompt_text: str,
    base_image_url: str | None = None,
    mask_image_url: str | None = None,
) -> str:
    base = settings.openai_base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    async with httpx.AsyncClient(timeout=90.0) as client:
        if base_image_url:
            _, img_bytes = _decode_data_url(base_image_url)
            files: dict[str, Any] = {
                "image": ("image.png", img_bytes, "image/png"),
            }
            if mask_image_url:
                _, mask_bytes = _decode_data_url(mask_image_url)
                files["mask"] = ("mask.png", mask_bytes, "image/png")
            data = {"model": settings.openai_image_model, "prompt": prompt_text, "n": "1"}
            r = await client.post(f"{base}/images/edits", headers=headers, data=data, files=files)
        else:
            r = await client.post(
                f"{base}/images/generations",
                headers={**headers, "Content-Type": "application/json"},
                json={"model": settings.openai_image_model, "prompt": prompt_text, "n": 1, "size": "1024x1024"},
            )
        r.raise_for_status()
        item = r.json()["data"][0]
        if item.get("b64_json"):
            return f"data:image/png;base64,{item['b64_json']}"
        if item.get("url"):
            img_resp = await client.get(item["url"])
            img_resp.raise_for_status()
            return _encode_data_url(img_resp.content, "image/png")
        raise RuntimeError("OpenAI image endpoint did not return image data.")


async def _call_ollama_text(settings: ProviderSettings, prompt_text: str) -> str:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    models = await _ollama_available(settings.ollama_base_url)
    model = settings.ollama_model if settings.ollama_model in models else (models[0] if models else settings.ollama_model)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are an Electrical & Electronics Engineering diagram AI. Output strict JSON only."},
            {"role": "user", "content": prompt_text},
        ],
        "format": "json",
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        return r.json()["message"]["content"]


async def _resolve_text_provider(requested: BackendProvider, settings: ProviderSettings) -> str:
    if requested != "auto":
        return requested
    if settings.default_provider != "auto":
        return settings.default_provider
    if settings.gemini_api_key.strip():
        return "gemini"
    if settings.openai_api_key.strip():
        return "openai"
    if await _ollama_available(settings.ollama_base_url):
        return "ollama"
    return "offline"


async def clarify_prompt(
    prompt: str,
    mode: DiagramMode,
    requested: BackendProvider,
    settings: ProviderSettings,
) -> ClarifyResponse:
    provider = await _resolve_text_provider(requested, settings)
    if provider == "offline":
        return clarify_offline(prompt, mode)

    ask_prompt = (
        f"User wants to create a '{mode}' diagram/image for prompt: {prompt!r}.\n"
        "Ask 2-3 concise, high-value engineering clarifying questions (e.g. voltage rails, IC/MCU, topology, "
        "IEEE/IEC style, feedback loop, or visual style) with 3-4 quick-pick options each.\n"
        'Return JSON: {"needs_clarification": true, "summary": "...", "questions": '
        '[{"id": "q1", "question": "...", "options": ["..."], "default": "..."}]}'
    )
    try:
        if provider == "gemini":
            raw = await _call_gemini_text(settings, ask_prompt)
        elif provider == "openai":
            raw = await _call_openai_text(settings, ask_prompt)
        elif provider == "ollama":
            raw = await _call_ollama_text(settings, ask_prompt)
        else:
            return clarify_offline(prompt, mode)

        data = _extract_json(raw)
        qs = [ClarifyQuestion(**q) for q in data.get("questions", [])]
        return ClarifyResponse(
            needs_clarification=bool(data.get("needs_clarification", len(qs) > 0)),
            questions=qs,
            summary=str(data.get("summary", "Clarify specs before generation.")),
            provider_used=provider,
        )
    except Exception:
        resp = clarify_offline(prompt, mode)
        resp.summary += f" ({provider} unavailable, using offline engine)"
        return resp


async def generate_from_prompt(
    prompt: str,
    mode: DiagramMode,
    requested: BackendProvider,
    answers: dict[str, str],
    settings: ProviderSettings,
    aspect_ratio: str = "16:9",
) -> GenerationResponse:
    provider = await _resolve_text_provider(requested, settings)
    warnings: list[str] = []

    if mode == "image":
        style = answers.get("visual_style", "Clean Engineering Technical Illustration")
        full_prompt = f"{prompt}. Visual style: {style}. Crisp technical labels, clean layout."
        if provider == "gemini" and settings.gemini_api_key.strip():
            try:
                img_url = await _call_gemini_image(settings, full_prompt)
                return GenerationResponse(
                    mode="image",
                    provider_used="gemini",
                    message="Generated image via Gemini Image model.",
                    image_data_url=img_url,
                )
            except Exception as exc:
                warnings.append(f"Gemini image generation failed ({exc}); created local preview canvas.")
        elif provider == "openai" and settings.openai_api_key.strip():
            try:
                img_url = await _call_openai_image(settings, full_prompt)
                return GenerationResponse(
                    mode="image",
                    provider_used="openai",
                    message="Generated image via OpenAI Image model.",
                    image_data_url=img_url,
                )
            except Exception as exc:
                warnings.append(f"OpenAI image generation failed ({exc}); created local preview canvas.")
        else:
            warnings.append("No cloud image key active (Gemini/OpenAI). Generated local blueprint image canvas.")

        return GenerationResponse(
            mode="image",
            provider_used="offline",
            message="Created local image canvas (add Gemini or OpenAI API key in Settings for photorealistic rendering).",
            image_data_url=_generate_offline_raster_placeholder(prompt, aspect_ratio=aspect_ratio),
            warnings=warnings,
        )

    # Structured circuit or block diagram
    if provider in ("gemini", "openai", "ollama"):
        ans_str = json.dumps(answers, ensure_ascii=False)
        sys_prompt = (
            f"Create a clean, physically accurate {mode} diagram for: {prompt!r}.\n"
            f"Clarified user specifications: {ans_str}.\n"
            + DIAGRAM_JSON_RULES
        )
        try:
            if provider == "gemini":
                raw = await _call_gemini_text(settings, sys_prompt)
            elif provider == "openai":
                raw = await _call_openai_text(settings, sys_prompt)
            else:
                raw = await _call_ollama_text(settings, sys_prompt)
            doc = _normalize_diagram(_extract_json(raw), mode)
            if doc.nodes:
                return GenerationResponse(
                    mode=mode,
                    provider_used=provider,
                    message=f"Generated {mode} diagram '{doc.title}' using {provider}.",
                    diagram=doc,
                )
        except Exception as exc:
            warnings.append(f"{provider} generation fell back to Offline EEE Engine ({exc}).")

    doc = generate_offline(prompt, mode, answers)
    return GenerationResponse(
        mode=mode,
        provider_used="offline",
        message=f"Generated {mode} diagram '{doc.title}' using Offline EEE Engine.",
        diagram=doc,
        warnings=warnings,
    )


async def edit_marked_region(
    instruction: str,
    mode: DiagramMode,
    requested: BackendProvider,
    settings: ProviderSettings,
    diagram: DiagramDocument | None = None,
    markers: list[SpatialMarker] | None = None,
    image_data_url: str | None = None,
    mask_data_url: str | None = None,
    snapshot_data_url: str | None = None,
) -> GenerationResponse:
    provider = await _resolve_text_provider(requested, settings)
    mk_list = markers or []
    warnings: list[str] = []

    if mode == "image":
        if not image_data_url:
            raise ValueError("No base image loaded on canvas to edit.")
        marker_desc = "; ".join(
            f"{m.kind} at ({int(m.x)},{int(m.y)}) size ({int(m.width)}x{int(m.height)}) {m.note}"
            for m in mk_list
        )
        edit_prompt = (
            f"Edit ONLY the masked/marked region ({marker_desc or 'indicated area'}) of the provided image. "
            f"Instruction: {instruction}. Keep all unmarked regions completely unchanged."
        )
        if provider == "gemini" and settings.gemini_api_key.strip():
            try:
                out_img = await _call_gemini_image(settings, edit_prompt, image_data_url, mask_data_url)
                return GenerationResponse(
                    mode="image",
                    provider_used="gemini",
                    message=f"Edited marked region via Gemini: {instruction}",
                    image_data_url=out_img,
                )
            except Exception as exc:
                warnings.append(f"Gemini region edit failed ({exc}).")
        elif provider == "openai" and settings.openai_api_key.strip():
            try:
                out_img = await _call_openai_image(settings, edit_prompt, image_data_url, mask_data_url)
                return GenerationResponse(
                    mode="image",
                    provider_used="openai",
                    message=f"Edited marked region via OpenAI: {instruction}",
                    image_data_url=out_img,
                )
            except Exception as exc:
                warnings.append(f"OpenAI region edit failed ({exc}).")
        else:
            warnings.append("Configure Gemini or OpenAI key in Settings for AI raster inpainting.")

        return GenerationResponse(
            mode="image",
            provider_used="offline",
            message=f"Recorded local masked edit preview: {instruction}",
            image_data_url=_generate_offline_raster_placeholder(
                "", base_data_url=image_data_url, instruction=instruction
            ),
            warnings=warnings,
        )

    if diagram is None:
        raise ValueError("No active vector diagram to edit.")

    if provider in ("gemini", "openai", "ollama"):
        marker_summary = [m.model_dump() for m in mk_list]
        patch_prompt = (
            f"You are editing an existing {diagram.mode} diagram.\n"
            f"USER EDIT INSTRUCTION: {instruction!r}\n"
            f"SPATIAL MARKERS / SELECTED REGION ON CANVAS: {json.dumps(marker_summary)}\n"
            "Preserve all existing nodes and wires outside the marked region/target IDs unless a wire needs to reconnect cleanly.\n"
            f"CURRENT DIAGRAM JSON:\n{diagram.model_dump_json()}\n"
            + DIAGRAM_JSON_RULES
        )
        try:
            if provider == "gemini":
                raw = await _call_gemini_text(settings, patch_prompt, snapshot_data_url)
            elif provider == "openai":
                raw = await _call_openai_text(settings, patch_prompt, snapshot_data_url)
            else:
                raw = await _call_ollama_text(settings, patch_prompt)
            updated = _normalize_diagram(_extract_json(raw), diagram.mode)
            if updated.nodes:
                return GenerationResponse(
                    mode=diagram.mode,
                    provider_used=provider,
                    message=f"Updated marked region via {provider}: {instruction}",
                    diagram=updated,
                )
        except Exception as exc:
            warnings.append(f"{provider} region edit fell back to Offline EEE Engine ({exc}).")

    updated_doc, msg = edit_region_offline(diagram, instruction, mk_list)
    return GenerationResponse(
        mode=diagram.mode,
        provider_used="offline",
        message=msg,
        diagram=updated_doc,
        warnings=warnings,
    )
