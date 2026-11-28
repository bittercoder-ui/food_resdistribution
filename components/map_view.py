import streamlit as st
import folium
from streamlit_folium import st_folium
from config import DEFAULT_CITY_LAT, DEFAULT_CITY_LON


def _route_color(route_index: int) -> str:
    """Pick a distinct color per route."""
    colors = ["blue", "red", "green", "purple", "orange", "darkred", "darkblue", "cadetblue"]
    return colors[route_index % len(colors)]


def render_distribution_map(donations, route_plans: list = None):
    """
    Render a folium map showing donation markers and route polylines.

    Args:
        donations: List of donation dicts (with latitude/longitude/status).
        route_plans: Optional list of RoutePlan objects (from routing) with stops
                     containing latitude/longitude/name/type/donation_id.
    """
    m = folium.Map(location=[DEFAULT_CITY_LAT, DEFAULT_CITY_LON], zoom_start=13)

    # Draw donation markers
    for d in donations:
        color = "green" if d["status"] == "AVAILABLE" else "gray"
        folium.Marker(
            [d["latitude"], d["longitude"]],
            popup=f"{d['food_name']} ({d['quantity_kg']}kg)",
            icon=folium.Icon(color=color, icon="info-sign"),
        ).add_to(m)

    # Draw route polylines if provided
    if route_plans:
        for i, route in enumerate(route_plans):
            color = _route_color(i)
            coords = []
            stop_names = []
            for stop in route.stops:
                lat = stop.get("latitude")
                lon = stop.get("longitude")
                if lat is not None and lon is not None:
                    coords.append([lat, lon])
                    stop_names.append(f"{stop.get('type','').upper()}: {stop.get('name','')}")
            if len(coords) >= 2:
                folium.PolyLine(
                    locations=coords,
                    color=color,
                    weight=4,
                    opacity=0.8,
                    popup=f"Route {i+1}: {route.driver_id} ({route.vehicle_type}) — "
                          f"{route.capacity_used_kg:.1f}/{route.max_capacity_kg:.1f} kg",
                ).add_to(m)

                # Add numbered stop markers along the route
                for idx, (c, name) in enumerate(zip(coords, stop_names), start=1):
                    folium.Marker(
                        c,
                        popup=f"Route {i+1} Stop {idx}: {name}",
                        icon=folium.DivIcon(
                            html=f'<div style="font-size:12px;color:{color};font-weight:bold">{idx}</div>'
                        ),
                    ).add_to(m)

    st_folium(m, width=1200, height=500)
