from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import Settings, get_settings
from app.db.repository import SqlAlchemyGatewayRepository
from app.db.session import create_db_engine, create_session_factory, init_db
from app.services.gateway_service import ValidationGatewayService


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    engine = create_db_engine(app_settings.database_url)
    session_factory = create_session_factory(engine)
    repo = SqlAlchemyGatewayRepository(session_factory)
    gateway = ValidationGatewayService(repository=repo, settings=app_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(engine)
        yield
        engine.dispose()

    app = FastAPI(
        title="Full Stack Validation Gateway",
        version="1.0.0",
        description="Ordered validation gateway, safety filter, quarantine, metrics, and traces for Incident Reports.",
        lifespan=lifespan,
    )
    app.state.settings = app_settings
    app.state.engine = engine
    app.state.gateway = gateway

    cors_origins = [
        origin.strip()
        for origin in app_settings.cors_origins.split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def correlation_id_middleware(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-ID") or f"corr-{uuid.uuid4().hex[:12]}"
        request.state.correlation_id = corr_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = corr_id
        return response

    @app.exception_handler(Exception)
    async def safe_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Never leak stack traces or sensitive details to the browser
        corr_id = getattr(request.state, "correlation_id", "unknown")
        return JSONResponse(
            status_code=500,
            content={
                "error_category": "internal_server_error",
                "safe_reason": "An unexpected server error occurred. Reference correlation_id for support.",
                "correlation_id": corr_id,
            },
        )

    app.include_router(router)

    # Serve built React SPA when STATIC_DIR is configured (e.g. inside the Docker image)
    if app_settings.static_dir:
        static_root = Path(app_settings.static_dir).resolve()
        index_html = static_root / "index.html"
        if static_root.is_dir() and index_html.is_file():
            assets_dir = static_root / "assets"
            if assets_dir.is_dir():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

            @app.get("/{full_path:path}", include_in_schema=False)
            async def serve_spa(full_path: str) -> FileResponse:
                if full_path == "api" or full_path.startswith("api/"):
                    raise HTTPException(status_code=404, detail="API endpoint not found")
                candidate = (static_root / full_path).resolve()
                if candidate.is_file() and candidate.is_relative_to(static_root):
                    return FileResponse(candidate)
                return FileResponse(index_html)

    return app


app = create_app()
