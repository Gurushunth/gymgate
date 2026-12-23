import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import db
from .config import get_settings
from .routers import admin, billing, dev, edge, live, members, programs, public

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gymgate")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    db.configure()
    if s.is_sqlite:
        await db.create_all_for_sqlite()
    scheduler = None
    if s.enable_scheduler:
        from .jobs import build_scheduler

        scheduler = build_scheduler()
        scheduler.start()
        log.info("scheduler started")
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    await db.get_engine().dispose()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="GymGate API",
        version="0.1.0",
        description="Camera attendance, memberships, alerts and WhatsApp reminders for small gyms.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    prefix = "/api/v1"
    for r in (members.router, billing.router, live.router, programs.router, admin.router, edge.router, public.router):
        app.include_router(r, prefix=prefix)
    if s.is_dev:
        app.include_router(dev.router, prefix=prefix)

    @app.get("/health", tags=["meta"])
    async def health():
        async with db.get_engine().connect() as conn:
            await conn.execute(text("select 1"))
        return {"ok": True, "env": s.app_env}

    return app


app = create_app()
