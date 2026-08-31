"""
RELIEF-ROUTE Backend — Hazard Zones Router

Endpoints:
    POST /hazards   — Create a hazard zone from a polygon + type + severity
    GET  /hazards   — List active hazard zones
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Polygon

from app.database import get_db
from app.models import HazardZone, HazardType, HazardSource
from app.schemas import HazardCreate, HazardResponse

router = APIRouter(prefix="/hazards", tags=["hazards"])


def _polygon_coords_from_model(hz: HazardZone) -> list[list[float]]:
    """Extract polygon coordinates from a GeoAlchemy2 geometry column."""
    try:
        shape = to_shape(hz.geom)
        return [[c[0], c[1]] for c in shape.exterior.coords]
    except Exception:
        return []


@router.post(
    "",
    response_model=HazardResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a hazard zone",
)
def create_hazard(body: HazardCreate, db: Session = Depends(get_db)):
    """
    Create a new hazard zone from a polygon + hazard type + severity.

    The polygon is stored as a PostGIS Polygon geometry (SRID 4326).
    """
    # Validate hazard_type enum
    try:
        h_type = HazardType(body.hazard_type)
    except ValueError:
        valid = [t.value for t in HazardType]
        raise HTTPException(
            status_code=400,
            detail=f"Invalid hazard_type '{body.hazard_type}'. Must be one of: {valid}",
        )

    # Validate source enum
    try:
        h_source = HazardSource(body.source)
    except ValueError:
        valid = [s.value for s in HazardSource]
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source '{body.source}'. Must be one of: {valid}",
        )

    # Build polygon — auto-close if needed
    coords = [tuple(c) for c in body.polygon]
    if coords[0] != coords[-1]:
        coords.append(coords[0])

    if len(coords) < 4:  # Minimum for a closed polygon
        raise HTTPException(status_code=400, detail="Polygon must have at least 3 distinct points")

    try:
        shape = Polygon(coords)
        if not shape.is_valid:
            raise HTTPException(status_code=400, detail="Invalid polygon geometry")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not create polygon: {exc}")

    # Create DB record
    hazard = HazardZone(
        geom=from_shape(shape, srid=4326),
        hazard_type=h_type,
        severity=body.severity,
        confidence_score=1.0,
        source=h_source,
    )
    db.add(hazard)
    db.commit()
    db.refresh(hazard)

    return HazardResponse(
        id=hazard.id,
        hazard_type=hazard.hazard_type.value,
        severity=hazard.severity,
        confidence_score=hazard.confidence_score,
        source=hazard.source.value,
        created_at=hazard.created_at,
        expires_at=hazard.expires_at,
        polygon=_polygon_coords_from_model(hazard),
    )


@router.get("", response_model=list[HazardResponse], summary="List active hazard zones")
def list_hazards(db: Session = Depends(get_db)):
    """
    Return all active hazard zones (not expired).
    """
    now = datetime.utcnow()
    hazards = (
        db.query(HazardZone)
        .filter(
            (HazardZone.expires_at.is_(None)) | (HazardZone.expires_at > now)
        )
        .order_by(HazardZone.created_at.desc())
        .all()
    )

    return [
        HazardResponse(
            id=hz.id,
            hazard_type=hz.hazard_type.value,
            severity=hz.severity,
            confidence_score=hz.confidence_score,
            source=hz.source.value,
            created_at=hz.created_at,
            expires_at=hz.expires_at,
            polygon=_polygon_coords_from_model(hz),
        )
        for hz in hazards
    ]
