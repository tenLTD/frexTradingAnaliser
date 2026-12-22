from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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

    @app.on_event("startup")
    def on_startup() -> None:
        # Phase 1/2 convenience: create tables if missing. Alembic is configured for migrations.
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_seed_data(db)
        finally:
            db.close()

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
    return app



app = create_app()





