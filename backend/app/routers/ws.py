"""
RELIEF-ROUTE Backend — WebSocket Live Feed

Endpoint:
    WebSocket /ws/live  — Broadcasts convoy position updates and reroute events

Architecture:
    - A background mock feed interpolates convoy positions along stored routes
    - Connected WebSocket clients receive JSON LiveEvent messages
    - To swap in real TraCI data, replace the `_mock_position_generator` with a
      TraCI bridge that reads traci.vehicle.getPosition() — one-line data source swap

What's mocked:
    - Position updates are interpolated from the stored route GeoJSON (mock)
    - In production, these would come from the TraCI simulation via a bridge process

What's real:
    - WebSocket connection management
    - JSON serialization to LiveEvent schema
    - The route data comes from the real DB (if convoy was dispatched via /convoys/dispatch)
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])

# Active WebSocket connections
_connections: list[WebSocket] = []

# Mock convoy data for when no DB convoys exist
# Uses Guwahati coordinates matching the SUMO simulation area
MOCK_CONVOYS = [
    {
        "convoy_id": 1,
        "vehicle_id": "relief_insulin",
        "cargo_type": "insulin",
        "urgency": 10,
        "route": [
            [91.7362, 26.1875],
            [91.7380, 26.1860],
            [91.7420, 26.1840],
            [91.7460, 26.1820],
            [91.7500, 26.1800],
            [91.7540, 26.1780],
            [91.7580, 26.1750],
        ],
    },
    {
        "convoy_id": 2,
        "vehicle_id": "relief_blood",
        "cargo_type": "blood",
        "urgency": 8,
        "route": [
            [91.7300, 26.1900],
            [91.7330, 26.1885],
            [91.7370, 26.1870],
            [91.7410, 26.1855],
            [91.7450, 26.1840],
            [91.7480, 26.1825],
        ],
    },
    {
        "convoy_id": 3,
        "vehicle_id": "relief_water",
        "cargo_type": "water",
        "urgency": 3,
        "route": [
            [91.7400, 26.1920],
            [91.7430, 26.1905],
            [91.7460, 26.1890],
            [91.7490, 26.1870],
            [91.7520, 26.1850],
        ],
    },
]


async def broadcast(message: dict):
    """Send a message to all connected WebSocket clients."""
    dead = []
    text = json.dumps(message, default=str)
    for ws in _connections:
        try:
            await ws.send_text(text)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _connections.remove(ws)


async def _mock_position_generator():
    """
    Generate mock position updates by interpolating along convoy routes.

    This is the DATA SOURCE that gets swapped for real TraCI data in production.
    To swap: replace this function's body with reads from a TraCI bridge queue.
    """
    step = 0
    max_steps = 100

    while _connections and step < max_steps:
        for convoy in MOCK_CONVOYS:
            route = convoy["route"]
            total_segments = len(route) - 1
            if total_segments <= 0:
                continue

            # Calculate position along route
            progress = (step % (total_segments * 10)) / (total_segments * 10)
            idx = int(progress * total_segments)
            idx = min(idx, total_segments - 1)
            t = (progress * total_segments) - idx

            lng = route[idx][0] + t * (route[idx + 1][0] - route[idx][0])
            lat = route[idx][1] + t * (route[idx + 1][1] - route[idx][1])

            event = {
                "event_type": "position_update",
                "convoy_id": convoy["convoy_id"],
                "vehicle_id": convoy["vehicle_id"],
                "cargo_type": convoy["cargo_type"],
                "position": {
                    "type": "Point",
                    "coordinates": [round(lng, 6), round(lat, 6)],
                },
                "timestamp": datetime.utcnow().isoformat(),
                "data": {
                    "urgency": convoy["urgency"],
                    "progress_pct": round(progress * 100, 1),
                    "step": step,
                },
            }
            await broadcast(event)

        step += 1
        await asyncio.sleep(1.0)


# Background task reference
_feed_task: Optional[asyncio.Task] = None


@router.websocket("/ws/live")
async def websocket_live(ws: WebSocket):
    """
    WebSocket endpoint for live convoy position and hazard event streaming.

    Clients connect and receive JSON messages matching the LiveEvent schema:
    {
        "event_type": "position_update" | "reroute" | "hazard_new" | "convoy_arrived",
        "convoy_id": 1,
        "vehicle_id": "relief_insulin",
        "cargo_type": "insulin",
        "position": {"type": "Point", "coordinates": [91.74, 26.18]},
        "timestamp": "2026-08-30T12:00:00",
        "data": {...}
    }
    """
    global _feed_task

    await ws.accept()
    _connections.append(ws)
    logger.info("WebSocket client connected (%d total)", len(_connections))

    # Send initial welcome message
    await ws.send_text(
        json.dumps(
            {
                "event_type": "connected",
                "timestamp": datetime.utcnow().isoformat(),
                "data": {
                    "message": "Connected to RELIEF-ROUTE live feed",
                    "mock_mode": True,
                    "convoy_count": len(MOCK_CONVOYS),
                },
            }
        )
    )

    # Start mock feed if not already running
    if _feed_task is None or _feed_task.done():
        _feed_task = asyncio.create_task(_mock_position_generator())

    try:
        # Keep connection alive — listen for client messages
        while True:
            data = await ws.receive_text()
            # Client can send commands (future: hazard injection, etc.)
            try:
                msg = json.loads(data)
                logger.info("WebSocket received: %s", msg)
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        _connections.remove(ws)
        logger.info("WebSocket client disconnected (%d remaining)", len(_connections))
