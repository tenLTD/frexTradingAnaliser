import base64
import secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.logging import setup_logging
from app.database.session import Base, engine, SessionLocal
from app.api.system import router as system_router
from app.api.auth import router as auth_router
from app.api.data import router as data_router
from app.api.sources import router as sources_router
from app.api.analysis import router as analysis_router
from app.api.intel import router as intel_router
from app.api.trading import router as trading_router
from app.api.trading_metrics import router as trading_metrics_router
from app.api.backtest import router as backtest_router
from app.api.trading_monitor import router as trading_monitor_router
from app.api.ai import router as ai_router
from app.api.data_samples import router as data_samples_router
from app.api.mt5 import router as mt5_router

from app.services.data_sources import ensure_seed_data
from app.services.auto_loop import start_demo_loop, stop_demo_loop, start_live_loop, stop_live_loop
from app.services.ml_pipeline import start_self_train_loop, stop_self_train_loop
from app.services.economic_feed import start_economic_sync_loop, stop_economic_sync_loop
from app.services.system_state import get_robot_status

WEB_DIR = Path(__file__).resolve().parents[1] / "web"


def create_app() -> FastAPI:

    setup_logging()
    app = FastAPI(title=settings.app_name, debug=settings.debug)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def dashboard_auth(request: Request, call_next):
        user = settings.dashboard_username
        password = settings.dashboard_password
        if not user or not password:
            return await call_next(request)
        header = request.headers.get("authorization", "")
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[6:]).decode("utf-8")
                supplied_user, _, supplied_password = decoded.partition(":")
                if secrets.compare_digest(supplied_user, user) and secrets.compare_digest(supplied_password, password):
                    return await call_next(request)
            except Exception:
                pass
        return Response(
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="Personal AI Trading System"'},
            content="Authentication required",
        )

    @app.on_event("startup")
    def on_startup() -> None:

        # Phase 1/2 convenience: create tables if missing. Alembic is configured for migrations.
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_seed_data(db)
            if get_robot_status(db) == "Running":
                if (
                    settings.trading_mode == "live"
                    and settings.live_trading_enabled
                    and settings.automation_enabled
                    and settings.live_owner_approved
                ):
                    start_live_loop()
                else:
                    start_demo_loop()
        finally:
            db.close()
        start_economic_sync_loop()
        start_self_train_loop()

    @app.on_event("shutdown")
    def on_shutdown() -> None:
        stop_demo_loop()
        stop_live_loop()
        stop_economic_sync_loop()
        stop_self_train_loop()

    app.include_router(system_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(data_router, prefix="/api")
    app.include_router(sources_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(intel_router, prefix="/api")
    app.include_router(trading_router, prefix="/api")
    app.include_router(trading_metrics_router, prefix="/api")
    app.include_router(backtest_router, prefix="/api")
    app.include_router(trading_monitor_router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    app.include_router(data_samples_router, prefix="/api")
    app.include_router(mt5_router, prefix="/api")

    assets_dir = WEB_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    def web_index():
        index = WEB_DIR / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Dashboard not built")

    @app.get("/{full_path:path}", include_in_schema=False)
    def web_spa(full_path: str):
        if full_path.startswith(("api/", "docs", "openapi.json", "redoc")):
            raise HTTPException(status_code=404, detail="Not found")
        index = WEB_DIR / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Dashboard not built")
    return app



app = create_app()





