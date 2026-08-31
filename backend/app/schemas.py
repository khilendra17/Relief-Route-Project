"""
RELIEF-ROUTE Backend — Pydantic Schemas

Request/response models for the REST API.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# -- Hazard Schemas -----------------------------------------------------------


class HazardCreate(BaseModel):
    """Request body for POST /hazards."""

    polygon: list[list[float]] = Field(
        ...,
        description="Polygon coordinates as [[lng, lat], ...]. Must have >= 3 points. "
        "The ring will be auto-closed if first != last.",
        min_length=3,
        examples=[[[91.73, 26.18], [91.74, 26.18], [91.74, 26.19], [91.73, 26.19]]],
    )
    hazard_type: str = Field(
        ..., description="Type of hazard", examples=["flood", "bridge_damage", "landslide"]
    )
    severity: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Severity on 0-1 scale"
    )
    source: str = Field(default="manual", examples=["manual", "sar", "crowdsource"])


class HazardResponse(BaseModel):
    """Response model for hazard zones."""

    id: int
    hazard_type: str
    severity: float
    confidence_score: float
    source: str
    created_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    polygon: list[list[float]] = Field(description="Polygon as [[lng, lat], ...]")

    model_config = {"from_attributes": True}


# -- Convoy Schemas -----------------------------------------------------------


class ConvoyDispatchRequest(BaseModel):
    """Request body for POST /convoys/dispatch."""

    origin_lat: float = Field(..., description="Origin latitude", examples=[26.1875])
    origin_lng: float = Field(..., description="Origin longitude", examples=[91.7362])
    destination_lat: float = Field(..., description="Destination latitude", examples=[26.1750])
    destination_lng: float = Field(
        ..., description="Destination longitude", examples=[91.7580]
    )
    cargo_type: str = Field(
        ..., description="Cargo type", examples=["insulin", "blood", "water"]
    )
    vehicle_id: Optional[str] = Field(
        default=None, description="Optional vehicle ID (auto-generated if omitted)"
    )


class ConvoyResponse(BaseModel):
    """Response model for convoys."""

    id: int
    vehicle_id: str
    cargo_type: str
    urgency_score: int
    status: str
    current_route: Optional[dict] = Field(
        None, description="GeoJSON LineString of the route"
    )
    current_position: Optional[dict] = Field(
        None, description="GeoJSON Point of current position"
    )

    model_config = {"from_attributes": True}


# -- WebSocket Schemas --------------------------------------------------------


class LiveEvent(BaseModel):
    """WebSocket message schema for live convoy/hazard events."""

    event_type: str = Field(
        ...,
        description="Type of event",
        examples=["position_update", "reroute", "hazard_new", "convoy_arrived"],
    )
    convoy_id: Optional[int] = None
    vehicle_id: Optional[str] = None
    cargo_type: Optional[str] = None
    position: Optional[dict] = Field(None, description="GeoJSON Point")
    route: Optional[dict] = Field(None, description="GeoJSON LineString")
    hazard_id: Optional[int] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[dict] = Field(None, description="Additional event-specific data")
