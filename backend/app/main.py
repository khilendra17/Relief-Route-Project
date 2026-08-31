"""
RELIEF-ROUTE -- FastAPI Application Entry Point

Registers:
    - Health endpoint (Phase 0)
    - Hazard zones CRUD (/hazards)
    - Convoy dispatch + status (/convoys)
    - WebSocket live feed (/ws/live)
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import APP_TITLE, APP_VERSION, APP_DESCRIPTION
from app.database import engine, get_db, Base
from app.models import (  # noqa: F401 — import so Base.metadata picks up all tables
    Road,
    HazardZone,
    Location,
    Convoy,
    FieldReport,
    RouteEvent,
)
from app.routers import hazards, convoys, ws


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables on startup (dev convenience — use Alembic in production)."""
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("DB not available at startup: %s", exc)
    yield


app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
    lifespan=lifespan,
)

# -- CORS (allow frontend dev server) -----------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",   # Alternate dev port
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- Register routers ---------------------------------------------------------
app.include_router(hazards.router)
app.include_router(convoys.router)
app.include_router(ws.router)


# -- Health --------------------------------------------------------------------


@app.get("/health", tags=["ops"])
def health_check(db: Session = Depends(get_db)):
    """
    Returns service health + basic DB / PostGIS status.

    200 -> everything is up
    503 -> DB unreachable (caught exception)
    """
    try:
        # Verify raw connectivity
        db.execute(text("SELECT 1"))

        # Verify PostGIS extension is available
        result = db.execute(text("SELECT PostGIS_Version()"))
        postgis_version = result.scalar()

        return {
            "status": "healthy",
            "service": APP_TITLE,
            "version": APP_VERSION,
            "database": "connected",
            "postgis_version": postgis_version,
        }
    except Exception as exc:
        return {
            "status": "unhealthy",
            "service": APP_TITLE,
            "version": APP_VERSION,
            "database": "unreachable",
            "error": str(exc),
        }
