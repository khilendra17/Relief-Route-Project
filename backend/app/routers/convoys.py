"""
RELIEF-ROUTE Backend — Convoys Router

Endpoints:
    POST /convoys/dispatch  — Dispatch a new convoy (calls GraphHopper for route)
    GET  /convoys/{id}      — Get convoy status, route, position
"""

import logging
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Point, LineString, mapping

from app.database import get_db
from app.models import Convoy, Location, CargoType, ConvoyStatus, RouteEvent, RouteEventType
from app.schemas import ConvoyDispatchRequest, ConvoyResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/convoys", tags=["convoys"])

# GraphHopper config
GRAPHHOPPER_URL = "http://localhost:8989/route"

# Cargo urgency mapping
URGENCY_MAP = {
    "insulin": 10,
    "blood": 8,
    "infant_nutrition": 6,
    "water": 3,
}


def _call_graphhopper(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
) -> Optional[dict]:
    """
    Call GraphHopper /route API for a car route.
    Returns GeoJSON LineString dict or None on failure.
    """
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                GRAPHHOPPER_URL,
                params={
                    "point": [
                        f"{origin_lat},{origin_lng}",
                        f"{dest_lat},{dest_lng}",
                    ],
                    "profile": "car",
                    "points_encoded": "false",
                },
            )

        if resp.status_code != 200:
            logger.warning(f"GraphHopper returned {resp.status_code}: {resp.text[:200]}")
            return None

        data = resp.json()
        paths = data.get("paths", [])
        if not paths:
            logger.warning("GraphHopper returned no paths")
            return None

        # Extract the route geometry (GeoJSON LineString)
        points = paths[0].get("points", {})
        if points.get("type") == "LineString":
            return points

        # If encoded, decode manually (shouldn't happen with points_encoded=false)
        coords = points.get("coordinates", [])
        if coords:
            return {"type": "LineString", "coordinates": coords}

        return None

    except httpx.ConnectError:
        logger.warning("GraphHopper is not reachable at %s — using mock route", GRAPHHOPPER_URL)
        return None
    except Exception as exc:
        logger.warning("GraphHopper error: %s — using mock route", exc)
        return None


def _mock_route(
    origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
) -> dict:
    """
    Generate a mock straight-line route when GraphHopper is unavailable.
    Creates a 5-point interpolated line.
    """
    coords = []
    for i in range(6):
        t = i / 5.0
        lat = origin_lat + t * (dest_lat - origin_lat)
        lng = origin_lng + t * (dest_lng - origin_lng)
        coords.append([lng, lat])
    return {"type": "LineString", "coordinates": coords}


def _convoy_to_response(convoy: Convoy) -> ConvoyResponse:
    """Convert a Convoy ORM model to a ConvoyResponse schema."""
    # Parse position geometry
    position_geojson = None
    if convoy.current_position is not None:
        try:
            shape = to_shape(convoy.current_position)
            position_geojson = mapping(shape)
        except Exception:
            pass

    return ConvoyResponse(
        id=convoy.id,
        vehicle_id=convoy.vehicle_id,
        cargo_type=convoy.cargo_type.value,
        urgency_score=convoy.urgency_score,
        status=convoy.status.value,
        current_route=convoy.current_route,
        current_position=position_geojson,
    )


@router.post(
    "/dispatch",
    response_model=ConvoyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Dispatch a new relief convoy",
)
def dispatch_convoy(body: ConvoyDispatchRequest, db: Session = Depends(get_db)):
    """
    Create a new convoy and compute its route via GraphHopper.

    If GraphHopper is unavailable, falls back to a mock straight-line route
    and logs a warning. The API contract remains the same either way.
    """
    # Validate cargo type
    try:
        cargo = CargoType(body.cargo_type)
    except ValueError:
        valid = [c.value for c in CargoType]
        raise HTTPException(
            status_code=400,
            detail=f"Invalid cargo_type '{body.cargo_type}'. Must be one of: {valid}",
        )

    # Generate vehicle_id if not provided
    vehicle_id = body.vehicle_id or f"convoy_{cargo.value}_{uuid.uuid4().hex[:6]}"

    # Check for duplicate vehicle_id
    existing = db.query(Convoy).filter(Convoy.vehicle_id == vehicle_id).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Vehicle '{vehicle_id}' already exists")

    # --- Route computation ---
    route_geojson = _call_graphhopper(
        body.origin_lat, body.origin_lng, body.destination_lat, body.destination_lng
    )
    route_source = "graphhopper"

    if route_geojson is None:
        route_geojson = _mock_route(
            body.origin_lat, body.origin_lng, body.destination_lat, body.destination_lng
        )
        route_source = "mock"
        logger.info("Using mock route for convoy %s", vehicle_id)

    # --- Create or find origin/destination locations ---
    # For simplicity, create ad-hoc locations if they don't exist
    origin_loc = Location(
        name=f"Origin ({body.origin_lat:.4f}, {body.origin_lng:.4f})",
        type="hub",
        geom=from_shape(Point(body.origin_lng, body.origin_lat), srid=4326),
    )
    dest_loc = Location(
        name=f"Destination ({body.destination_lat:.4f}, {body.destination_lng:.4f})",
        type="shelter",
        geom=from_shape(Point(body.destination_lng, body.destination_lat), srid=4326),
    )
    db.add(origin_loc)
    db.add(dest_loc)
    db.flush()  # Get IDs

    # --- Create convoy ---
    urgency = URGENCY_MAP.get(cargo.value, 1)
    convoy = Convoy(
        vehicle_id=vehicle_id,
        cargo_type=cargo,
        urgency_score=urgency,
        origin_id=origin_loc.id,
        destination_id=dest_loc.id,
        current_route=route_geojson,
        current_position=from_shape(
            Point(body.origin_lng, body.origin_lat), srid=4326
        ),
        status=ConvoyStatus.enroute,
    )
    db.add(convoy)
    db.flush()

    # --- Log dispatch event ---
    event = RouteEvent(
        convoy_id=convoy.id,
        event_type=RouteEventType.dispatch,
        new_route=route_geojson,
    )
    db.add(event)
    db.commit()
    db.refresh(convoy)

    logger.info(
        "Convoy %s dispatched (%s, urgency=%d, route_source=%s)",
        vehicle_id, cargo.value, urgency, route_source,
    )

    return _convoy_to_response(convoy)


@router.get(
    "/{convoy_id}",
    response_model=ConvoyResponse,
    summary="Get convoy status and route",
)
def get_convoy(convoy_id: int, db: Session = Depends(get_db)):
    """Return current status, route, and position for a convoy."""
    convoy = db.query(Convoy).filter(Convoy.id == convoy_id).first()
    if not convoy:
        raise HTTPException(status_code=404, detail=f"Convoy {convoy_id} not found")
    return _convoy_to_response(convoy)
