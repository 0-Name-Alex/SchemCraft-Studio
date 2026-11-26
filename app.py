"""Entry point for SchemCraft Studio."""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser

import uvicorn

from schemcraft.server import create_app


def _open_browser_later(url: str) -> None:
    time.sleep(1.0)
    webbrowser.open(url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch SchemCraft Studio.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if not args.no_browser:
        threading.Thread(target=_open_browser_later, args=(url,), daemon=True).start()

    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
