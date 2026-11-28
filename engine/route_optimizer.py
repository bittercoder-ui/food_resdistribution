"""Route optimization using Google OR-Tools (TSP/VRP)."""

from typing import List, Dict, Any, Optional
from ortools.constraint_solver import routing_enums_pb2, pywrapcp
from utils.geo import haversine_distance


def _build_distance_matrix(stops: List[Dict]) -> List[List[int]]:
    """
    Build an integer distance matrix (in meters) between all stops.
    OR-Tools requires integer cost values.
    """
    n = len(stops)
    matrix = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            dist_km = haversine_distance(
                stops[i]["latitude"], stops[i]["longitude"],
                stops[j]["latitude"], stops[j]["longitude"],
            )
            matrix[i][j] = int(dist_km * 1000)  # convert km -> meters
    return matrix


def solve_tsp(
    stops: List[Dict],
    start_index: int = 0,
    end_index: Optional[int] = None,
) -> List[int]:
    """
    Solve the Traveling Salesperson Problem for a single vehicle with a fixed
    start stop and an optional fixed end stop. Intermediate stops are reordered
    to minimize total distance.

    Args:
        stops: List of stop dicts with latitude/longitude.
        start_index: Index of the depot/warehouse stop (must be visited first).
        end_index: Optional index of the stop that must be visited last
                   (e.g. the recipient drop-off). Remaining stops are optimized
                   in between.

    Returns:
        Ordered list of stop indices representing the optimal route.
    """
    n = len(stops)
    if n <= 2:
        return list(range(n))

    # RoutingIndexManager(num_nodes, num_vehicles, depot)
    manager = pywrapcp.RoutingIndexManager(n, 1, start_index)
    routing = pywrapcp.RoutingModel(manager)

    distance_matrix = _build_distance_matrix(stops)

    def distance_callback(from_index: int, to_index: int) -> int:
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return distance_matrix[from_node][to_node]

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # Force a specific stop to be visited last (and every other node not last).
    if end_index is not None and end_index != start_index:
        end_node_index = manager.NodeToIndex(end_index)
        routing.solver().Add(routing.NextVar(end_node_index) == routing.End(0))
        for node in range(n):
            if node not in (start_index, end_index):
                routing.solver().Add(
                    routing.NextVar(manager.NodeToIndex(node)) != routing.End(0)
                )

    # Search parameters
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.FromSeconds(30)

    solution = routing.SolveWithParameters(search_parameters)
    if solution is None:
        # Fallback: return original order
        return list(range(n))

    # Extract the route order
    route_indices: List[int] = []
    index = routing.Start(0)
    while not routing.IsEnd(index):
        route_indices.append(manager.IndexToNode(index))
        index = solution.Value(routing.NextVar(index))
    # Don't append the End(0) node — it maps back to the depot and creates a duplicate.

    return route_indices


def solve_vrp(
    stops: List[Dict],
    vehicle_count: int,
    start_index: int = 0,
) -> List[List[int]]:
    """
    Solve the Vehicle Routing Problem for multiple vehicles.

    Args:
        stops: List of stop dicts with latitude/longitude.
        vehicle_count: Number of vehicles available.
        start_index: Index of the depot/warehouse stop.

    Returns:
        List of routes, each route is an ordered list of stop indices.
    """
    n = len(stops)
    if n <= 2:
        return [list(range(n))] if n > 0 else []

    manager = pywrapcp.RoutingIndexManager(n, vehicle_count, start_index)
    routing = pywrapcp.RoutingModel(manager)

    distance_matrix = _build_distance_matrix(stops)

    def distance_callback(from_index: int, to_index: int) -> int:
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return distance_matrix[from_node][to_node]

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # Add distance dimension to limit max distance per vehicle (optional)
    dimension_name = "Distance"
    routing.AddDimension(
        transit_callback_index,
        0,  # no slack
        50000,  # max travel distance per vehicle (50 km in meters)
        True,  # start cumul to zero
        dimension_name,
    )
    distance_dimension = routing.GetDimensionOrDie(dimension_name)
    distance_dimension.SetGlobalSpanCostCoefficient(100)

    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.FromSeconds(30)

    solution = routing.SolveWithParameters(search_parameters)
    if solution is None:
        # Fallback: single route with all stops
        return [list(range(n))]

    routes: List[List[int]] = []
    for vehicle_id in range(vehicle_count):
        route_indices: List[int] = []
        index = routing.Start(vehicle_id)
        while not routing.IsEnd(index):
            route_indices.append(manager.IndexToNode(index))
            index = solution.Value(routing.NextVar(index))
        route_indices.append(manager.IndexToNode(index))
        # Only include non-empty routes (vehicle actually used)
        if len(route_indices) > 1 or route_indices[0] != route_indices[-1]:
            routes.append(route_indices)

    return routes


def optimize_stop_order(
    stops: List[Dict],
    depot_index: int = 0,
    dropoff_index: Optional[int] = None,
) -> List[Dict]:
    """
    Reorder stops for an efficient single-vehicle route starting at depot and
    ending at the dropoff stop (if given). Intermediate stops are reordered to
    minimize total distance.

    Args:
        stops: List of stop dicts with latitude/longitude.
        depot_index: Index of the depot/warehouse stop (must be visited first).
        dropoff_index: Optional index of the recipient drop-off stop (must be visited last).

    Returns:
        Reordered list of stop dicts.
    """
    if len(stops) <= 2:
        return stops

    order = solve_tsp(stops, start_index=depot_index, end_index=dropoff_index)

    # Reorder stops according to the TSP solution
    optimized = [stops[i] for i in order]
    return optimized


def optimize_multi_vehicle_stop_order(
    stops: List[Dict],
    vehicle_count: int,
    depot_index: int = 0,
) -> List[List[Dict]]:
    """
    Reorder and assign stops across multiple vehicles using VRP.

    Returns:
        List of routes, each a list of stop dicts.
    """
    if not stops:
        return []

    orders = solve_vrp(stops, vehicle_count, start_index=depot_index)

    routes: List[List[Dict]] = []
    for order in orders:
        route = [stops[i] for i in order]
        routes.append(route)

    return routes
