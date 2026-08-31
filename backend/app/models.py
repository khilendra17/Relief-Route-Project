"""
RELIEF-ROUTE Backend — SQLAlchemy / GeoAlchemy2 ORM Models

Schema mirrors the PRD spec:
  roads, hazard_zones, locations, convoys, field_reports, route_events
"""

import enum
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from geoalchemy2 import Geometry

from app.database import Base


# ── Enums ────────────────────────────────────────────────────────────────────


class HazardType(str, enum.Enum):
    flood = "flood"
    bridge_damage = "bridge_damage"
    landslide = "landslide"


class HazardSource(str, enum.Enum):
    sar = "sar"
    crowdsource = "crowdsource"
    manual = "manual"


class LocationType(str, enum.Enum):
    hub = "hub"
    shelter = "shelter"


class CargoType(str, enum.Enum):
    insulin = "insulin"
    blood = "blood"
    infant_nutrition = "infant_nutrition"
    water = "water"


class ConvoyStatus(str, enum.Enum):
    planned = "planned"
    enroute = "enroute"
    rerouted = "rerouted"
    arrived = "arrived"
    stranded = "stranded"


class RouteEventType(str, enum.Enum):
    dispatch = "dispatch"
    reroute = "reroute"
    arrival = "arrival"


# ── Models ───────────────────────────────────────────────────────────────────


class Road(Base):
    """Road network segments (populated via osm2pgrouting in Phase 1)."""

    __tablename__ = "roads"

    id = Column(Integer, primary_key=True, index=True)
    geom = Column(Geometry("LINESTRING", srid=4326), nullable=False)
    source = Column(Integer, index=True, doc="pgRouting source node id")
    target = Column(Integer, index=True, doc="pgRouting target node id")
    cost = Column(Float, doc="Forward traversal cost")
    reverse_cost = Column(Float, doc="Reverse traversal cost")
    maxweight_tons = Column(Float, nullable=True, doc="Bridge max weight limit (tons)")
    bridge = Column(Boolean, default=False)
    base_travel_time = Column(Float, doc="Travel time in seconds under normal conditions")


class HazardZone(Base):
    """Dynamic hazard zones — flood polygons, bridge damage, landslides."""

    __tablename__ = "hazard_zones"

    id = Column(Integer, primary_key=True, index=True)
    geom = Column(Geometry("POLYGON", srid=4326), nullable=False)
    hazard_type = Column(Enum(HazardType), nullable=False)
    severity = Column(Float, default=0.5, doc="0.0–1.0 severity scale")
    confidence_score = Column(Float, default=1.0, doc="0.0–1.0 confidence in the hazard data")
    source = Column(Enum(HazardSource), nullable=False, default=HazardSource.manual)
    created_at = Column(DateTime, server_default=func.now())
    expires_at = Column(DateTime, nullable=True)

    # Back-ref: which reroutes were triggered by this hazard
    triggered_events = relationship("RouteEvent", back_populates="triggered_by_hazard")


class Location(Base):
    """Relief hubs and shelter destinations."""

    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    type = Column(Enum(LocationType), nullable=False)
    geom = Column(Geometry("POINT", srid=4326), nullable=False)
    demand_notes = Column(Text, nullable=True)


class Convoy(Base):
    """Active relief convoys with cargo, route, and live position."""

    __tablename__ = "convoys"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(String(64), nullable=False, unique=True)
    cargo_type = Column(Enum(CargoType), nullable=False)
    urgency_score = Column(Integer, default=1, doc="Higher = more urgent (insulin > water)")
    origin_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    destination_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    current_route = Column(JSONB, nullable=True, doc="GeoJSON of active route")
    current_position = Column(Geometry("POINT", srid=4326), nullable=True)
    status = Column(Enum(ConvoyStatus), default=ConvoyStatus.planned)

    origin = relationship("Location", foreign_keys=[origin_id])
    destination = relationship("Location", foreign_keys=[destination_id])
    events = relationship("RouteEvent", back_populates="convoy")


class FieldReport(Base):
    """Crowdsource / field-responder road-hazard reports."""

    __tablename__ = "field_reports"

    id = Column(Integer, primary_key=True, index=True)
    reporter_note = Column(Text, nullable=True)
    geom = Column(Geometry("POINT", srid=4326), nullable=False)
    road_id = Column(Integer, ForeignKey("roads.id"), nullable=True)
    reported_hazard_type = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    verified = Column(Boolean, default=False)

    road = relationship("Road")


class RouteEvent(Base):
    """Audit log of convoy routing decisions (dispatch / reroute / arrival)."""

    __tablename__ = "route_events"

    id = Column(Integer, primary_key=True, index=True)
    convoy_id = Column(Integer, ForeignKey("convoys.id"), nullable=False)
    event_type = Column(Enum(RouteEventType), nullable=False)
    old_route = Column(JSONB, nullable=True)
    new_route = Column(JSONB, nullable=True)
    triggered_by_hazard_id = Column(Integer, ForeignKey("hazard_zones.id"), nullable=True)
    timestamp = Column(DateTime, server_default=func.now())

    convoy = relationship("Convoy", back_populates="events")
    triggered_by_hazard = relationship("HazardZone", back_populates="triggered_events")
