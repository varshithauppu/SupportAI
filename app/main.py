from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database.db import SessionLocal, engine, init_db
from app.api.routes import install_exception_handlers, router
from app.services.auth_service import bootstrap_admin, validate_production_auth_config
from app.services.bootstrap_service import ensure_demo_data


def seed_demo_data() -> None:
    db = SessionLocal()
    try:
        ensure_demo_data(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        validate_production_auth_config(settings)
        init_db()
        if settings.should_seed_demo_data:
            seed_demo_data()
        db = SessionLocal()
        try:
            bootstrap_admin(db, settings)
        finally:
            db.close()
        yield
    finally:
        engine.dispose()


app = FastAPI(title=settings.app_name, version="1.0", lifespan=lifespan)
install_exception_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)

