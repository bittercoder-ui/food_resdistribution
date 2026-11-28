from typing import List, Dict, Any
from backend.models import Donation, Vehicle, RoutePlan
from utils.geo import haversine_distance
from engine.route_optimizer import optimize_stop_order
from engine.urgency import compute_urgency_score

# Default vehicles available for routing
DEFAULT_VEHICLES: List[Vehicle] = [
    Vehicle(
        id="VEH_001",
        driver_id="DRIVER_01",
        vehicle_type="van",
        max_capacity_kg=500.0,
        max_volume_m3=3.0,
        license_plate="ABC-123",
        is_active=True
    ),
    Vehicle(
        id="VEH_002",
        driver_id="DRIVER_02",
        vehicle_type="truck",
        max_capacity_kg=2000.0,
        max_volume_m3=15.0,
        license_plate="XYZ-789",
        is_active=True
    ),
    Vehicle(
        id="VEH_003",
        driver_id="DRIVER_03",
        vehicle_type="bike",
        max_capacity_kg=50.0,
        max_volume_m3=0.2,
        license_plate="BIKE-01",
        is_active=True
    ),
]


def _get_available_vehicles() -> List[Vehicle]:
    """Get all active vehicles, sorted by capacity (smallest first for efficient packing)."""
    return sorted([v for v in DEFAULT_VEHICLES if v.is_active], key=lambda v: v.max_capacity_kg)


def _calculate_route_distance_km(stops: List[Dict]) -> float:
    """Calculate total route distance from stop coordinates."""
    if len(stops) < 2:
        return 0.0

    total = 0.0
    for i in range(len(stops) - 1):
        a = stops[i]
        b = stops[i + 1]
        lat1, lon1 = a.get("latitude", 0), a.get("longitude", 0)
        lat2, lon2 = b.get("latitude", 0), b.get("longitude", 0)
        total += haversine_distance(lat1, lon1, lat2, lon2)
    return total


def _estimate_travel_time_minutes(distance_km: float, vehicle_type: str) -> float:
    """Estimate travel time based on distance and vehicle type."""
    # Average speeds by vehicle type (km/h)
    speeds = {"bike": 25.0, "van": 40.0, "truck": 35.0}
    speed = speeds.get(vehicle_type, 40.0)
    return (distance_km / speed) * 60.0


def _assign_donations_to_vehicle(
    donations: List[Dict],
    vehicle: Vehicle,
    start_lat: float,
    start_lon: float
) -> tuple[List[Dict], float, List[Dict]]:
    """
    Assign donations to a single vehicle up to its capacity.
    Returns: (assigned_donations, total_weight, stops)
    """
    assigned = []
    stops = []
    total_weight = 0.0

    # Build initial stop at warehouse/start location
    stops.append({
        "name": "Warehouse",
        "type": "warehouse",
        "latitude": start_lat,
        "longitude": start_lon,
        "donation_id": None
    })

    for don in donations:
        if total_weight + don.get("quantity_kg", 0) <= vehicle.max_capacity_kg:
            assigned.append(don)
            total_weight += don.get("quantity_kg", 0)

            # Add donor pickup stop
            stops.append({
                "name": f"Donor: {don.get('donor_name', 'Unknown')}",
                "type": "pickup",
                "latitude": don.get("latitude", 0),
                "longitude": don.get("longitude", 0),
                "donation_id": don.get("id"),
                "quantity_kg": don.get("quantity_kg", 0),
                "food_name": don.get("food_name", "")
            })

    # Add final recipient drop-off stop (for now, assume single recipient per route)
    if assigned:
        # Find the first donation's coordinates as recipient (simplified)
        first_don = assigned[0]
        stops.append({
            "name": "Recipient Drop-off",
            "type": "dropoff",
            "latitude": first_don.get("latitude", 0),
            "longitude": first_don.get("longitude", 0),
            "donation_id": first_don.get("id"),
            "total_delivered_kg": total_weight
        })

    return assigned, total_weight, stops


def solve_vehicle_routing(
    donations: List[Dict],
    start_lat: float = 3.1390,
    start_lon: float = 101.6869,
    vehicles: List[Vehicle] = None
) -> List[RoutePlan]:
    """
    Solve vehicle routing with capacity constraints and urgency-based sorting.

    Args:
        donations: List of available donations (AVAILABLE status)
        start_lat: Starting latitude (warehouse)
        start_lon: Starting longitude (warehouse)
        vehicles: Optional list of vehicles to use (defaults to DEFAULT_VEHICLES)

    Returns:
        List of RoutePlan objects, one per vehicle used
    """
    if not donations:
        return []

    # Filter available donations
    available_donations = [d for d in donations if d.get("status") == "AVAILABLE"]
    if not available_donations:
        return []

    # Sort donations by urgency (CRITICAL first) then by distance from warehouse
    for don in available_donations:
        # Calculate urgency score
        urgency = compute_urgency_score(don["expiry_time"], don["storage_type"])
        # Assign urgency level as sort key (CRITICAL=0, HIGH=1, MEDIUM=2, LOW=3)
        urgency_level = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}.get(urgency, 3)
        # Calculate distance from warehouse
        don["_distance_from_warehouse"] = haversine_distance(
            start_lat, start_lon,
            don.get("latitude", 0), don.get("longitude", 0)
        )
        # Sort by urgency level first, then by distance
        don["_sort_key"] = (urgency_level, don["_distance_from_warehouse"])

    available_donations.sort(key=lambda d: d["_sort_key"])

    # Get vehicles
    vehicle_pool = vehicles if vehicles else _get_available_vehicles()

    routes = []
    remaining_donations = available_donations[:]

    for vehicle in vehicle_pool:
        if not remaining_donations:
            break

        # Assign donations to this vehicle
        assigned, total_weight, stops = _assign_donations_to_vehicle(
            remaining_donations, vehicle, start_lat, start_lon
        )

        if not assigned:
            continue

        # Remove assigned donations from remaining
        assigned_ids = {d["id"] for d in assigned}
        remaining_donations = [d for d in remaining_donations if d["id"] not in assigned_ids]

        # Optimize stop order: warehouse first, dropoff last, pickups optimized in between
        if len(stops) > 2:
            dropoff_idx = len(stops) - 1  # last stop is the dropoff
            stops = optimize_stop_order(stops, depot_index=0, dropoff_index=dropoff_idx)

        # Calculate route metrics
        distance_km = _calculate_route_distance_km(stops)
        time_minutes = _estimate_travel_time_minutes(distance_km, vehicle.vehicle_type)

        # Build waypoint order (names only for display)
        waypoint_order = [s["name"] for s in stops]

        route = RoutePlan(
            driver_id=vehicle.driver_id,
            vehicle_id=vehicle.id,
            vehicle_type=vehicle.vehicle_type,
            max_capacity_kg=vehicle.max_capacity_kg,
            capacity_used_kg=total_weight,
            capacity_remaining_kg=vehicle.max_capacity_kg - total_weight,
            waypoint_order=waypoint_order,
            total_distance_km=round(distance_km, 2),
            total_time_minutes=round(time_minutes, 1),
            stops=stops
        )
        routes.append(route)

    return routes


def get_vehicle_fleet() -> List[Vehicle]:
    """Get all available vehicles for display."""
    return _get_available_vehicles()


def route_output(route: RoutePlan) -> Dict[str, Any]:
    """
    Return a structured route output payload containing route coordinates,
    stops and distances (LOG-2.7).

    Args:
        route: A RoutePlan produced by solve_vehicle_routing().

    Returns:
        A dict with:
          - route_coordinates: ordered [lat, lon] pairs along the route
          - stops: ordered list of stop dicts (name, type, lat/lon, donation info)
          - total_distance_km: total route distance
          - total_time_minutes: estimated travel time
          - segments: per-leg distances between consecutive stops
          - capacity: used / max / remaining kg
    """
    stops = route.stops or []

    # Full ordered list of coordinates for the polyline.
    route_coordinates: List[List[float]] = [
        [s.get("latitude", 0.0), s.get("longitude", 0.0)] for s in stops
    ]

    # Per-leg distances between consecutive stops.
    segments: List[Dict[str, Any]] = []
    for i in range(len(stops) - 1):
        a, b = stops[i], stops[i + 1]
        seg_km = haversine_distance(
            a.get("latitude", 0.0), a.get("longitude", 0.0),
            b.get("latitude", 0.0), b.get("longitude", 0.0),
        )
        segments.append({
            "from": a.get("name", "Unknown"),
            "to": b.get("name", "Unknown"),
            "from_coordinates": [a.get("latitude", 0.0), a.get("longitude", 0.0)],
            "to_coordinates": [b.get("latitude", 0.0), b.get("longitude", 0.0)],
            "distance_km": round(seg_km, 2),
        })

    return {
        "driver_id": route.driver_id,
        "vehicle_id": route.vehicle_id,
        "vehicle_type": route.vehicle_type,
        "route_coordinates": route_coordinates,
        "stops": stops,
        "segments": segments,
        "total_distance_km": route.total_distance_km,
        "total_time_minutes": route.total_time_minutes,
        "capacity": {
            "used_kg": round(route.capacity_used_kg, 2),
            "max_kg": route.max_capacity_kg,
            "remaining_kg": round(route.capacity_remaining_kg, 2),
        },
    }


def route_outputs(routes: List[RoutePlan]) -> List[Dict[str, Any]]:
    """Return structured route outputs (coordinates, stops, distances) for all routes."""
    return [route_output(r) for r in routes]