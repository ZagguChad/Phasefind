"""
main.py — FastAPI Application Entry Point
==========================================

Sets up uvicorn server, handles CORS, aggregates all module routers, and
initialises SQLite tables + vector stores on startup.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.websocket_manager import get_websocket_manager
from app.db.database import create_tables, dispose_engine
from app.db.vector_store import get_vector_store
from app.modules.memory.router import router as memory_router
from app.modules.profile.router import router as profile_router
from app.modules.browser.router import router as browser_router
from app.modules.planner.router import router as planner_router
from app.modules.safety.router import router as safety_router
from app.modules.files.router import router as files_router
from app.modules.knowledge.router import router as knowledge_router

# Configure logging
settings = get_settings()
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("pompil.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle event manager for FastAPI (replaces startup/shutdown events)."""
    logger.info("Starting POMpil Backend App...")
    
    # 1. Ensure required data directories exist
    settings.ensure_directories()
    
    # 2. Create database tables idempotently
    await create_tables()
    
    # 3. Instantiate ChromaDB Collections (warns up embeddings model)
    get_vector_store()
    
    yield
    
    # Clean shutdown
    logger.info("Shutting down POMpil Backend...")
    await dispose_engine()
    
    # Close browser if active
    from app.modules.browser.controller import get_browser_controller
    browser_ctrl = get_browser_controller()
    if browser_ctrl.is_alive():
        await browser_ctrl.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="POMpil local-first AI Personal Agent Backend",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(profile_router, prefix="/api/v1/profile", tags=["Profile"])
app.include_router(memory_router, prefix="/api/v1/memory", tags=["Memory"])
app.include_router(browser_router, prefix="/api/v1/browser", tags=["Browser"])
app.include_router(planner_router, prefix="/api/v1/planner", tags=["Planner"])
app.include_router(safety_router, prefix="/api/v1/safety", tags=["Safety"])
app.include_router(files_router, prefix="/api/v1/files", tags=["Files"])
app.include_router(knowledge_router, prefix="/api/v1/knowledge", tags=["Knowledge"])


@app.get("/health")
async def health_check():
    """Verify backend and local services are responsive."""
    from app.core.llm_client import get_llm_client
    llm = get_llm_client()
    ollama_ok = await llm.healthcheck()
    return {
        "status": "healthy",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "services": {
            "ollama": "running" if ollama_ok else "offline"
        }
    }


# WebSocket endpoint for real-time log streaming and progress updates
websocket_manager = get_websocket_manager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Expose a bi-directional websocket for client notifications."""
    await websocket_manager.connect(websocket)
    try:
        while True:
            # Keep socket alive and check for client commands
            data = await websocket.receive_text()
            logger.debug("Received websocket payload: %s", data)
            # Echo back or handle client payload
            await websocket.send_text(f"ACK: {data}")
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket)
    except Exception as exc:
        logger.error("Websocket handler encountered an error: %s", exc)
        websocket_manager.disconnect(websocket)
