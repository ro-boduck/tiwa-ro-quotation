from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.auth import ensure_default_users
from app.config import ASSETS_MEDIA_DIR
from app.database import SessionLocal, init_db
from app.models import MasterItem
from app.routers import auth, catalog, exports, knowledge, pricing, projects, settings
from app.services.catalog_seeder import seed_all_tiwa_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        ensure_default_users(db)
        if db.query(MasterItem).count() == 0:
            seed_all_tiwa_data(db)
    yield


app = FastAPI(
    title="TiWA Custom RO Quotation & BoM Automation API",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Only non-confidential product catalog thumbnails are served via /media;
# /uploads and exports require authenticated API access.
app.mount("/media", StaticFiles(directory=str(ASSETS_MEDIA_DIR)), name="media")

app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(projects.router)
app.include_router(pricing.router)
app.include_router(exports.router)
app.include_router(settings.router)
app.include_router(knowledge.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "tiwa-ro-quotation-automation"}
