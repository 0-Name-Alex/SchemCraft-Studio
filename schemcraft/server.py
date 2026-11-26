"""FastAPI server for SchemCraft Studio."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .ai_providers import (
    clarify_prompt,
    edit_marked_region,
    generate_from_prompt,
    list_ollama_models,
)
from .engineering import (
    bom_to_csv,
    export_kicad_sch,
    export_mermaid,
    extract_bom,
    extract_netlist,
    run_erc_checks,
)
from .export_service import convert_image_data_url, render_diagram_matplotlib
from .models import (
    ClarifyRequest,
    DiagramDocument,
    EditRegionRequest,
    ExportRequest,
    GenerateRequest,
    ProviderSettings,
    SavedProject,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
SECRETS_PATH = BASE_DIR / ".schemcraft_secrets.json"
PROJECTS_DIR = BASE_DIR / "workspace_projects"


def _load_settings() -> ProviderSettings:
    if SECRETS_PATH.exists():
        try:
            return ProviderSettings(**json.loads(SECRETS_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return ProviderSettings()


def _save_settings(settings: ProviderSettings) -> None:
    SECRETS_PATH.write_text(settings.model_dump_json(indent=2), encoding="utf-8")


def create_app() -> FastAPI:
    app = FastAPI(title="SchemCraft Studio", version="1.0.0")
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        settings = _load_settings()
        ollama_models = await list_ollama_models(settings)
        return {
            "status": "ok",
            "app": "SchemCraft Studio",
            "ollama_models": ollama_models,
            "has_gemini": bool(settings.gemini_api_key.strip()),
            "has_openai": bool(settings.openai_api_key.strip()),
        }

    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        s = _load_settings().model_dump()
        # Mask keys for display while letting client know if set
        return {
            **s,
            "gemini_api_key_set": bool(s["gemini_api_key"]),
            "openai_api_key_set": bool(s["openai_api_key"]),
            "gemini_api_key": "",
            "openai_api_key": "",
        }

    @app.post("/api/settings")
    async def update_settings(payload: ProviderSettings) -> dict[str, Any]:
        current = _load_settings()
        merged = payload.model_copy()
        if not merged.gemini_api_key.strip():
            merged.gemini_api_key = current.gemini_api_key
        if not merged.openai_api_key.strip():
            merged.openai_api_key = current.openai_api_key
        _save_settings(merged)
        return {"ok": True}

    @app.post("/api/clarify")
    async def api_clarify(req: ClarifyRequest):
        settings = _load_settings()
        return await clarify_prompt(req.prompt, req.mode, req.provider, settings)

    @app.post("/api/generate")
    async def api_generate(req: GenerateRequest):
        settings = _load_settings()
        return await generate_from_prompt(
            req.prompt, req.mode, req.provider, req.answers, settings, req.aspect_ratio
        )

    @app.post("/api/edit-region")
    async def api_edit_region(req: EditRegionRequest):
        settings = _load_settings()
        try:
            return await edit_marked_region(
                req.instruction,
                req.mode,
                req.provider,
                settings,
                req.diagram,
                req.markers,
                req.image_data_url,
                req.mask_data_url,
                req.snapshot_data_url,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/analyze")
    async def api_analyze(diagram: DiagramDocument) -> dict[str, Any]:
        return {
            "bom": extract_bom(diagram),
            "nets": extract_netlist(diagram),
            "erc": run_erc_checks(diagram),
        }

    @app.post("/api/export")
    async def api_export(req: ExportRequest):
        if req.format == "svg":
            if not req.svg_markup:
                raise HTTPException(status_code=400, detail="Missing svg_markup.")
            return Response(
                content=req.svg_markup,
                media_type="image/svg+xml",
                headers={"Content-Disposition": 'attachment; filename="schemcraft-diagram.svg"'},
            )
        if req.format == "json":
            if not req.diagram:
                raise HTTPException(status_code=400, detail="Missing diagram.")
            return Response(
                content=req.diagram.model_dump_json(indent=2),
                media_type="application/json",
                headers={"Content-Disposition": 'attachment; filename="diagram.schemcraft.json"'},
            )
        if req.format == "bom_csv":
            if not req.diagram:
                raise HTTPException(status_code=400, detail="Missing diagram.")
            return Response(
                content=bom_to_csv(req.diagram),
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="bom.csv"'},
            )
        if req.format == "mermaid":
            if not req.diagram:
                raise HTTPException(status_code=400, detail="Missing diagram.")
            return Response(
                content=export_mermaid(req.diagram),
                media_type="text/plain",
                headers={"Content-Disposition": 'attachment; filename="diagram.mmd"'},
            )
        if req.format == "kicad_sch":
            if not req.diagram:
                raise HTTPException(status_code=400, detail="Missing diagram.")
            return Response(
                content=export_kicad_sch(req.diagram),
                media_type="text/plain",
                headers={"Content-Disposition": 'attachment; filename="schematic.kicad_sch"'},
            )
        if req.format in ("png", "pdf"):
            if req.image_data_url and not req.diagram:
                raw = convert_image_data_url(req.image_data_url, req.format)
            elif req.diagram:
                raw = render_diagram_matplotlib(req.diagram, req.format, dpi=req.dpi, theme=req.theme)
            else:
                raise HTTPException(status_code=400, detail="Nothing to export.")
            mime = "image/png" if req.format == "png" else "application/pdf"
            return Response(
                content=raw,
                media_type=mime,
                headers={"Content-Disposition": f'attachment; filename="schemcraft-export.{req.format}"'},
            )
        raise HTTPException(status_code=400, detail="Unsupported format.")

    @app.get("/api/projects")
    async def list_projects() -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for f in sorted(PROJECTS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                items.append(
                    {
                        "id": data.get("id", f.stem),
                        "name": data.get("name", f.stem),
                        "mode": data.get("mode", "circuit"),
                        "updated_at": data.get("updated_at", ""),
                    }
                )
            except Exception:
                continue
        return items

    @app.post("/api/projects")
    async def save_project(proj: SavedProject) -> dict[str, Any]:
        safe_id = "".join(c for c in proj.id if c.isalnum() or c in ("-", "_")) or "project"
        proj.id = safe_id
        proj.updated_at = datetime.now(timezone.utc).isoformat()
        path = PROJECTS_DIR / f"{safe_id}.json"
        path.write_text(proj.model_dump_json(indent=2), encoding="utf-8")
        return {"ok": True, "id": safe_id, "updated_at": proj.updated_at}

    @app.get("/api/projects/{project_id}")
    async def load_project(project_id: str) -> SavedProject:
        safe_id = "".join(c for c in project_id if c.isalnum() or c in ("-", "_"))
        path = PROJECTS_DIR / f"{safe_id}.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Project not found.")
        return SavedProject(**json.loads(path.read_text(encoding="utf-8")))

    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
