"""
RELIEF-ROUTE -- TraCI Simulation Script
=======================================

Starts SUMO headless, spawns 3 relief convoy vehicles (insulin, blood, water),
steps the simulation printing positions, and demonstrates hazard injection
with live rerouting.

Usage:
    python sim/run_simulation.py                  # headless (default)
    python sim/run_simulation.py --gui             # with SUMO GUI

Requirements:
    - SUMO installed and on PATH
    - traci / sumolib Python packages installed
    - sim/guwahati.sumocfg and sim/routes.rou.xml in place
"""

import os
import sys
import io
import argparse
import traci
import sumolib

# Force UTF-8 output on Windows to avoid cp1252 encoding errors
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


# -- Configuration ------------------------------------------------------------

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SUMO_CFG = os.path.join(SCRIPT_DIR, "guwahati.sumocfg")

# Convoy metadata (mirrors routes.rou.xml vType params)
CONVOY_INFO = {
    "relief_insulin": {"cargo": "insulin", "urgency": 10, "label": "[RED/INSULIN]"},
    "relief_blood":   {"cargo": "blood",   "urgency": 8,  "label": "[AMB/BLOOD]"},
    "relief_water":   {"cargo": "water",   "urgency": 3,  "label": "[CYN/WATER]"},
}

# Hazard injection config: edge to block and the simulation step to trigger it
# This edge is on the insulin convoy's route (the longest route through the bridge area)
HAZARD_EDGE = "157587544#3"
HAZARD_INJECT_STEP = 20

# Print position every N steps
PRINT_INTERVAL = 5

# Maximum simulation steps (overrides sumocfg end time for script control)
MAX_STEPS = 200


# -- Hazard Injection ---------------------------------------------------------

def inject_hazard(edge_id: str, reason: str = "flood") -> bool:
    """
    Mark a given edge as blocked (hazard injection) mid-simulation.

    Uses two mechanisms for robust blocking:
    1. traci.edge.setMaxSpeed() -> 0.1 m/s (near-impassable, forces reroute cost)
    2. Adapts travel time so rerouting considers the block

    Then reroutes ALL active vehicles via traci.vehicle.rerouteTraveltime().

    Args:
        edge_id: SUMO edge ID to block.
        reason: Description of the hazard (for logging).

    Returns:
        True if hazard was successfully injected, False otherwise.
    """
    try:
        # Get list of all edges to verify the edge exists
        all_edges = traci.edge.getIDList()
        if edge_id not in all_edges:
            print(f"  [!]  Edge '{edge_id}' not found in network!")
            return False

        # Get original speed from first lane (TraCI has no edge.getMaxSpeed)
        first_lane = edge_id + "_0"
        original_speed = traci.lane.getMaxSpeed(first_lane)
        print(f"\n{'='*70}")
        print(f">>> HAZARD INJECTION: {reason.upper()}")
        print(f"    Edge: {edge_id}")
        print(f"    Original max speed: {original_speed:.1f} m/s")

        # Block the edge -- set max speed to near-zero on all lanes
        traci.edge.setMaxSpeed(edge_id, 0.1)

        # Set a very high travel time so rerouting avoids this edge
        traci.edge.adaptTraveltime(edge_id, 99999.0)

        print(f"    [OK] Edge blocked (maxSpeed -> 0.1 m/s, traveltime -> 99999s)")

        # Reroute all active vehicles
        active_vehicles = traci.vehicle.getIDList()
        rerouted_count = 0
        for vid in active_vehicles:
            route_before = traci.vehicle.getRoute(vid)
            if edge_id in route_before:
                print(f"    [REROUTE] {vid} (edge '{edge_id}' is on its route)...")
                traci.vehicle.rerouteTraveltime(vid)
                route_after = traci.vehicle.getRoute(vid)
                if route_after != route_before:
                    print(f"       Route changed: {len(route_before)} edges -> {len(route_after)} edges")
                    print(f"       Old: {' -> '.join(route_before[:4])}... -> {route_before[-1]}")
                    print(f"       New: {' -> '.join(route_after[:4])}... -> {route_after[-1]}")
                    rerouted_count += 1
                else:
                    print(f"       [!] No alternative route found -- vehicle may be stuck")
            else:
                print(f"    [SKIP] {vid} not affected (edge not on route)")

        print(f"    [STATS] Rerouted {rerouted_count}/{len(active_vehicles)} active vehicles")
        print(f"{'='*70}\n")
        return True

    except traci.TraCIException as e:
        print(f"  [ERR] TraCI error during hazard injection: {e}")
        return False


def clear_hazard(edge_id: str, original_speed: float = 13.89):
    """Remove a previously injected hazard from an edge."""
    try:
        traci.edge.setMaxSpeed(edge_id, original_speed)
        traci.edge.adaptTraveltime(edge_id, 0)  # Reset to default
        print(f"[OK] Hazard cleared on edge '{edge_id}' (speed restored to {original_speed:.1f} m/s)")
    except traci.TraCIException as e:
        print(f"[ERR] Error clearing hazard: {e}")


# -- Simulation Runner --------------------------------------------------------

def run_simulation(use_gui: bool = False):
    """
    Main simulation loop.

    1. Starts SUMO with the Guwahati convoy config
    2. Steps the simulation, printing convoy positions
    3. Injects a hazard at step HAZARD_INJECT_STEP
    4. Shows rerouting in action
    """

    # Choose SUMO binary
    sumo_binary = "sumo-gui" if use_gui else "sumo"

    # Verify config exists
    if not os.path.isfile(SUMO_CFG):
        print(f"[ERR] SUMO config not found: {SUMO_CFG}")
        sys.exit(1)

    # Build SUMO command
    sumo_cmd = [
        sumo_binary,
        "-c", SUMO_CFG,
        "--start",  # auto-start (for GUI mode)
        "--quit-on-end",
    ]

    print(f"[START] SUMO simulation ({'GUI' if use_gui else 'headless'})...")
    print(f"   Config: {SUMO_CFG}")
    print(f"   Convoys: {', '.join(CONVOY_INFO.keys())}")
    print(f"   Hazard injection at step {HAZARD_INJECT_STEP} on edge '{HAZARD_EDGE}'")
    print()

    # Start SUMO via TraCI
    traci.start(sumo_cmd)

    try:
        step = 0
        departed_vehicles = set()
        arrived_vehicles = set()
        hazard_injected = False

        print(f"{'Step':>5} | {'Vehicle':<18} | {'Edge':<25} | {'Speed':>7} | {'Pos (x,y)':>20} | {'Cargo':<10}")
        print("-" * 95)

        while step < MAX_STEPS:
            traci.simulationStep()
            step = int(traci.simulation.getTime())

            # Check for newly departed vehicles
            new_departed = set(traci.simulation.getDepartedIDList())
            for vid in new_departed - departed_vehicles:
                if vid in CONVOY_INFO:
                    info = CONVOY_INFO[vid]
                    print(f"\n  [DEPART] {vid} ({info['label']} urgency={info['urgency']})")
                departed_vehicles.add(vid)

            # Check for arrived vehicles
            new_arrived = set(traci.simulation.getArrivedIDList())
            for vid in new_arrived - arrived_vehicles:
                if vid in CONVOY_INFO:
                    info = CONVOY_INFO[vid]
                    print(f"\n  [ARRIVE] {vid} ({info['label']}) reached destination!")
                arrived_vehicles.add(vid)

            # -- Hazard injection at configured step --
            if step == HAZARD_INJECT_STEP and not hazard_injected:
                inject_hazard(HAZARD_EDGE, reason="Flood reported on bridge segment")
                hazard_injected = True

            # -- Print vehicle positions --
            if step % PRINT_INTERVAL == 0:
                active_vehicles = traci.vehicle.getIDList()
                if not active_vehicles and departed_vehicles:
                    # All vehicles have arrived
                    if len(arrived_vehicles) >= len(CONVOY_INFO):
                        break

                for vid in active_vehicles:
                    if vid not in CONVOY_INFO:
                        continue

                    edge = traci.vehicle.getRoadID(vid)
                    speed = traci.vehicle.getSpeed(vid)
                    pos = traci.vehicle.getPosition(vid)
                    cargo = CONVOY_INFO[vid]["cargo"]

                    print(
                        f"{step:>5} | {vid:<18} | {edge:<25} | "
                        f"{speed:>5.1f}ms | ({pos[0]:>8.1f}, {pos[1]:>7.1f}) | {cargo}"
                    )

        # -- Summary --
        print(f"\n{'='*70}")
        print(f"[SUMMARY] SIMULATION COMPLETE")
        print(f"   Total steps: {step}")
        print(f"   Vehicles departed: {len(departed_vehicles)}")
        print(f"   Vehicles arrived: {len(arrived_vehicles)}")
        print(f"   Hazard injected: {'Yes' if hazard_injected else 'No'}")

        # Print final trip stats if available
        for vid in CONVOY_INFO:
            if vid in arrived_vehicles:
                info = CONVOY_INFO[vid]
                print(f"   [OK] {vid} ({info['cargo']}): arrived")
            elif vid in departed_vehicles:
                print(f"   [..] {vid}: still en route (sim ended)")
            else:
                print(f"   [!!] {vid}: never departed")

        print(f"{'='*70}")

    except traci.TraCIException as e:
        print(f"\n[ERR] TraCI error: {e}")
    except KeyboardInterrupt:
        print(f"\n[!] Simulation interrupted by user")
    finally:
        traci.close()
        print("\n[STOP] SUMO simulation closed.")


# -- CLI Entry Point ----------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RELIEF-ROUTE TraCI Simulation")
    parser.add_argument("--gui", action="store_true", help="Run with SUMO GUI instead of headless")
    args = parser.parse_args()

    run_simulation(use_gui=args.gui)
