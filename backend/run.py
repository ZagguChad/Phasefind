"""
run.py — Uvicorn Server Launcher
================================

Starts the FastAPI backend application on the configured host/port.
"""

from __future__ import annotations

import argparse
import uvicorn
from app.config import get_settings

if __name__ == "__main__":
    settings = get_settings()

    parser = argparse.ArgumentParser(description="Start POMpil FastAPI Backend.")
    parser.add_argument("--host", type=str, default=settings.host, help="Bind address")
    parser.add_argument("--port", type=int, default=settings.port, help="Bind port")
    parser.add_argument("--reload", action="store_true", default=settings.debug, help="Auto-reload on code change")
    
    args = parser.parse_args()

    print(f"Starting POMpil server at http://{args.host}:{args.port}")
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload
    )
