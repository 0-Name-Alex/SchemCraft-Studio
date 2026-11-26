# SchemCraft Studio — AI Agent Guide

## Summary
Local Python FastAPI + interactive HTML5 SVG/Canvas engineering studio (`D:\Projects\SchemCraft-Studio`) for generating and spatially editing **circuit schematics**, **control/system block diagrams**, and **raster images** with clarifying Q&A, point/box/lasso region marking, ERC/BOM analysis, and IEEE/KiCad/Mermaid exports.

## Architecture
- `app.py`: CLI entry point starting `uvicorn` and opening the local browser.
- `schemcraft/models.py`: Pydantic v2 schemas (`DiagramDocument`, `DiagramNode`, `DiagramWire`, `SpatialMarker`, `ProviderSettings`, `ExportRequest`).
- `schemcraft/offline_engine.py`: Zero-dependency deterministic EEE synthesizer (`generate_offline`), clarifier (`clarify_offline`), and spatial patcher (`edit_region_offline`).
- `schemcraft/ai_providers.py`: Async adapters for Google Gemini (`generativelanguage.googleapis.com`), OpenAI-compatible endpoints, and local Ollama (`/api/tags`, `/api/chat`), with `auto` fallback to `offline`.
- `schemcraft/engineering.py`: Union-find netlist extractor, BOM table/CSV exporter, ERC sanity checker, Mermaid (`.mmd`), and KiCad 10 S-expression (`.kicad_sch`) exporter.
- `schemcraft/export_service.py`: Matplotlib-backed 300-DPI PNG and vector PDF renderer + Pillow raster exporter.
- `static/`: Single-page Vanilla JS + SVG/Canvas UI (`symbols.js`, `canvas.js`, `app.js`, `studio.css`).

## Key Invariants
- Keep `.schemcraft_secrets.json` and `workspace_projects/` gitignored (never commit API keys).
- Pin IDs in `schemcraft/offline_engine.py` (`default_pins_for_kind`) must stay aligned with `static/js/symbols.js` (`defaultPins`) so wire routing and exports match the canvas.
- When `provider="auto"`, priority order is: `gemini` (if key set) -> `openai` (if key set) -> `ollama` (if reachable) -> `offline`.

## Commands
```powershell
# Run tests
py -3.14 -m unittest discover -s tests -v

# Run app locally
py -3.14 app.py --port 8765
```
