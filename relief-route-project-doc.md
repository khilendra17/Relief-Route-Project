# RELIEF-ROUTE — Disaster-Aware Convoy Routing System
### Unique Angle: Live Digital-Twin Simulation + Hazard-Weighted Routing + SAR Flood AI

---

## 1. PRD (Product Requirements Document)

**Problem:** Post-disaster, GPS/maps route relief convoys onto flooded/damaged roads because they don't know real-time hazard state. Convoys carrying insulin, blood, infant nutrition get stranded or delayed for days.

**Goal:** A system that (a) detects hazards in near-real-time (satellite + crowdsource), (b) computes cargo-priority-aware safe routes, and (c) lets operators simulate & watch convoys reroute live as new hazards appear — a "digital twin" of the relief network.

**Target users:** District Disaster Management control-room operators, NGO relief-fleet dispatchers.

**Core user stories:**
1. Dispatcher marks a relief hub + shelter destinations → system computes safest route per vehicle, weighted by cargo urgency (insulin > water).
2. Operator injects a new hazard (flood spreading) mid-transit → all affected convoys auto-reroute live.
3. Field responder submits a "road blocked" report from mobile → hazard confidence score updates.
4. Satellite SAR pass auto-updates flood extent polygons → hazard layer refreshes without manual input.
5. Control room dashboard shows convoys, ETA, risk score per route segment, and cargo criticality.

**Success metrics (for demo/judging):**
- Live reroute latency < 5s after hazard injection
- Route respects bridge weight-limits and flood-depth thresholds (hard constraints, not just penalties)
- Cargo-tiered routing visibly changes route choice between "insulin convoy" vs "bottled water convoy"

**Out of scope (hackathon MVP):** Real hardware IoT sensors, production-scale nationwide data, user auth beyond basic roles.

---

## 2. TRD (Technical Requirements Document)

**Unique-angle stack (top 3 open-source picks):**
1. **SUMO (Eclipse Simulation of Urban MObility)** + **TraCI** — live digital-twin simulation; import real OSM road network of demo region (e.g., Sitabuldi/Nagpur-style grid); dynamically close/degrade edges mid-simulation to represent floods/bridge damage.
2. **GraphHopper (self-hosted, custom Flexible Weighting)** — core routing engine; custom cost function = `f(base_time, flood_depth_penalty, bridge_load_violation=∞, cargo_urgency_factor)`.
3. **SAR Flood AI (Sentinel-1 + lightweight U-Net, fine-tuned in Colab on Sen1Floods11/S1GFloods dataset)** — generates flood-extent GeoJSON polygons, fed into GraphHopper as dynamic avoid-zones (same pattern as ORS `avoid_polygons`).

**Supporting stack:**
- Backend: FastAPI (Python), WebSockets for live convoy/hazard push updates
- DB: PostgreSQL + PostGIS + **pgRouting** (graph queries in-DB)
- Frontend: React + TypeScript + MapLibre GL JS + deck.gl (animated convoy paths)
- Hazard data ingestion: Overpass API (OSM bridge `maxweight`/`bridge=yes` tags), manual crowdsource report endpoint
- Model training: Google Colab (T4 GPU), PyTorch + segmentation-models-pytorch
- Multi-convoy optimization (stretch): VROOM (vehicle routing solver)

**Non-functional requirements:**
- Reroute computation < 5s for demo-scale graph (~500–2000 nodes)
- System must run fully offline/local during demo (no live satellite dependency — pre-baked SAR inference results acceptable for MVP)

---

## 3. App Flow

```
[Control Room Dashboard]
   ├─ View live map (convoys, hubs, shelters, hazard zones)
   ├─ Select hub → destination(s) → cargo type → "Dispatch Convoy"
   │       └─ Backend: GraphHopper computes cargo-weighted safest route
   │       └─ SUMO: convoy spawned in simulation, moves along route
   ├─ Operator/Judge Action: "Inject Hazard" (draw flood polygon or click bridge=damaged)
   │       └─ Backend: hazard zone pushed → GraphHopper edge weights updated
   │       └─ Affected convoys mid-route recomputed → SUMO shows live detour
   ├─ Field Report Panel: submit "road blocked" (mobile-style form)
   │       └─ Confidence score updates hazard layer
   └─ Convoy Detail View: ETA, risk score per segment, cargo urgency, alt-route comparison
```

---

## 4. UI/UX Design Brief

**Visual direction:** Command-center / crisis-ops aesthetic — dark base UI (reduces eye strain for long ops sessions, feels "mission control"), high-contrast hazard colors, not a generic dashboard template.

- **Theme:** Deep charcoal/navy background, NOT pure black; accent hierarchy: red/amber = hazard & critical cargo, cyan/teal = active safe routes, muted gray = inactive roads.
- **Typography:** One geometric sans for headers (e.g., Space Grotesk / Inter), tabular/mono font for ETAs, coordinates, risk scores — gives a "data-real" feel.
- **Layout:** Full-bleed map as primary canvas (MapLibre/deck.gl) + slide-in side panel for convoy/cargo details, NOT modal popups (breaks live-monitoring flow).
- **Key micro-interactions:**
  - Hazard injection = draw-on-map polygon tool, animated pulse on new hazard
  - Reroute event = animated path morph (not instant snap) so judges visually see the "before → after" route change
  - Cargo urgency shown as colored convoy icon (red pulse = insulin/blood, blue = water)
- **Avoid:** default Bootstrap/Material look, generic dashboard card grids, light-mode-only design — this must not look like a template.

---

## 5. Backend Schema (PostgreSQL + PostGIS)

```sql
-- Road network (from OSM via osm2pgrouting)
roads (id, geom GEOMETRY(LineString,4326), source, target, cost, reverse_cost,
       maxweight_tons, bridge BOOLEAN, base_travel_time)

-- Hazard zones (dynamic)
hazard_zones (id, geom GEOMETRY(Polygon,4326), hazard_type ENUM('flood','bridge_damage','landslide'),
              severity FLOAT, confidence_score FLOAT, source ENUM('sar','crowdsource','manual'),
              created_at, expires_at)

-- Relief hubs & shelters
locations (id, name, type ENUM('hub','shelter'), geom GEOMETRY(Point,4326), demand_notes)

-- Convoys
convoys (id, vehicle_id, cargo_type ENUM('insulin','blood','infant_nutrition','water'),
         urgency_score INT, origin_id FK, destination_id FK,
         current_route JSONB, current_position GEOMETRY(Point,4326),
         status ENUM('planned','enroute','rerouted','arrived','stranded'))

-- Crowdsource reports
field_reports (id, reporter_note, geom GEOMETRY(Point,4326), road_id FK NULLABLE,
               reported_hazard_type, created_at, verified BOOLEAN)

-- Route history (for demo playback / audit)
route_events (id, convoy_id FK, event_type ENUM('dispatch','reroute','arrival'),
              old_route JSONB, new_route JSONB, triggered_by_hazard_id FK, timestamp)
```

---

## 6. Implementation Plan (step-by-step, one task at a time)

| Phase | Task | Output |
|---|---|---|
| 0 | Setup: repo, FastAPI skeleton, Postgres+PostGIS+pgRouting Docker container | Running backend shell |
| 1 | Import demo region OSM data → osm2pgrouting → `roads` table populated | Working road graph in DB |
| 2 | Stand up GraphHopper locally with OSM extract; test default routing | Base routing works |
| 3 | Implement custom GraphHopper weighting (bridge maxweight hard-block, flood penalty) | Hazard-aware routing works |
| 4 | Build hazard_zones API (CRUD) + connect to GraphHopper avoid-polygon equivalent | Manual hazard injection reroutes |
| 5 | Set up SUMO with same OSM network; write TraCI script to spawn convoy, move along GraphHopper route | Live simulated convoy movement |
| 6 | WebSocket bridge: SUMO position + reroute events → FastAPI → frontend | Real-time data flow working |
| 7 | Frontend: MapLibre/deck.gl base map, convoy icons, hazard draw tool | Visual live demo shell |
| 8 | Train SAR flood-detection U-Net in Colab (Sen1Floods11) → export inference as GeoJSON | Flood polygon generator |
| 9 | Wire SAR output → hazard_zones (auto mode) alongside manual/crowdsource mode | Full 3-source hazard fusion |
| 10 | Cargo-urgency weighting in routing cost function + convoy detail UI panel | Differentiated routing visible |
| 11 | Polish: dark UI theme, animated reroute morph, demo script (judge-triggerable hazard) | Demo-ready |
| 12 | Field report mock endpoint + confidence scoring (stretch) | Bonus differentiator |

---

**Recommended demo narrative:** Start with all convoys moving normally → judge draws a flood polygon live → watch 2–3 convoys recompute and detour in real time, with insulin convoy taking a riskier-but-faster path than the water convoy — proving cargo-aware, hazard-aware, live-adaptive routing in one shot.
