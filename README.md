# RELIEF-ROUTE 🚚🌊

**Disaster-Aware Convoy Routing System for Relief Supply Chains**

Live digital-twin simulation + hazard-weighted routing + SAR flood-detection AI — built to keep relief convoys off flooded roads.

---

## Monorepo Structure

```
Relief_Supply_Chain_Project/
├── backend/          # FastAPI + SQLAlchemy + GeoAlchemy2
│   ├── app/
│   │   ├── main.py       # FastAPI entry point (/health)
│   │   ├── models.py     # ORM models (roads, hazard_zones, convoys, …)
│   │   ├── database.py   # Engine, session, Base
│   │   └── config.py     # Env-based configuration
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/         # React + TypeScript + Vite (Phase 7+)
├── sim/              # SUMO / TraCI configs (Phase 5+)
├── ml/               # Colab-trained SAR flood model artifacts (Phase 8+)
├── docker-compose.yml
└── relief-route-project-doc.md   # Full PRD / TRD
```

---

## Quick Start (Phase 0)

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Docker Engine ≥ 20, Compose v2)

### 1 — Clone & start services

```bash
git clone <repo-url> && cd Relief_Supply_Chain_Project

# Builds the FastAPI image and starts PostgreSQL + PostGIS
docker compose up --build
```

> First run pulls the `postgis/postgis:16-3.4` image (~400 MB) and installs Python deps — subsequent starts are near-instant.

### 2 — Verify everything is up

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{
  "status": "healthy",
  "service": "RELIEF-ROUTE API",
  "version": "0.1.0",
  "database": "connected",
  "postgis_version": "3.4 ..."
}
```

### 3 — Explore the API docs

Open **http://localhost:8000/docs** in your browser — FastAPI's interactive Swagger UI.

### 4 — Stop services

```bash
docker compose down          # stops containers, keeps data volume
docker compose down -v       # stops containers AND destroys DB volume
```

---

## Database Schema (auto-created on startup)

| Table | Purpose |
|-------|---------|
| `roads` | OSM road network (populated via osm2pgrouting in Phase 1) |
| `hazard_zones` | Dynamic flood / bridge-damage / landslide polygons |
| `locations` | Relief hubs & shelter destinations |
| `convoys` | Active vehicles with cargo type, route, live position |
| `field_reports` | Crowdsource "road blocked" reports |
| `route_events` | Audit log of dispatch / reroute / arrival decisions |

---

## Development (without Docker)

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -r requirements.txt

# Ensure a PostGIS-enabled Postgres is running and update .env
uvicorn app.main:app --reload

# Note: DB is exposed on host port 5433 (to avoid conflicts with local PostgreSQL)
```

---

## Roadmap

| Phase | Milestone |
|-------|-----------|
| **0 ✅** | Repo structure, FastAPI skeleton, PostGIS Docker, ORM models |
| 1 | OSM data import → `roads` table via osm2pgrouting |
| 2 | Self-hosted GraphHopper + base routing |
| 3 | Custom hazard-weighted routing cost function |
| 4 | Hazard zones CRUD API + rerouting |
| 5 | SUMO digital-twin simulation |
| 6 | WebSocket real-time convoy updates |
| 7 | React + MapLibre + deck.gl dashboard |
| 8 | SAR flood-detection U-Net (Colab) |
| 9 | Auto hazard ingestion from SAR model |
| 10 | Cargo-urgency differentiated routing |
| 11 | Dark theme polish, animated reroutes |
| 12 | Field report endpoint + confidence scoring |

---

## License

MIT
