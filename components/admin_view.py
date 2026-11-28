import json
import streamlit as st
from backend.services import get_analytics_summary, get_all_donations, save_route_to_db
from components.map_view import render_distribution_map
from engine.routing import (
    solve_vehicle_routing,
    get_vehicle_fleet,
    route_output,
    route_outputs,
)
from engine.route_optimizer import optimize_stop_order


def render_admin_page():
    st.header("📊 Admin & Logistics Operations Dashboard")

    summary = get_analytics_summary()

    # Metric Row
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Food Rescued", f"{summary['total_rescued_kg']} kg")
    m2.metric("Meals Provided", f"{summary['meals_provided']}")
    m3.metric("CO₂ Saved", f"{summary['co2_saved_kg']} kg")
    m4.metric("Active Listings", f"{summary['active_listings']}")

    st.divider()

    # Vehicle Fleet Overview
    st.subheader("🚚 Vehicle Fleet & Capacity")
    vehicles = get_vehicle_fleet()
    if vehicles:
        v_cols = st.columns(min(len(vehicles), 3))
        for i, v in enumerate(vehicles):
            with v_cols[i % 3]:
                st.info(
                    f"**{v.vehicle_type.title()} ({v.id})**\n"
                    f"Driver: {v.driver_id}\n"
                    f"Capacity: {v.max_capacity_kg} kg"
                )

    st.divider()

    st.subheader("🗺️ Live Geographic Distribution & Route Optimization")

    donations = get_all_donations()

    available = [d for d in donations if d.get("status") == "AVAILABLE"]
    if not available:
        st.info("No available donations to route.")
    else:
        total_available_kg = sum(d.get("quantity_kg", 0) for d in available)
        total_capacity = sum(v.max_capacity_kg for v in vehicles)
        st.write(f"**{len(available)}** available donations totaling **{total_available_kg:.1f} kg**")
        st.write(f"**{len(vehicles)}** vehicle(s) available with combined capacity of **{total_capacity:.1f} kg**")

    if st.button("🚀 Run Vehicle Route Optimization (OR-Tools)"):
        route_plans = solve_vehicle_routing(donations)
        if not route_plans:
            st.warning("No routes could be generated (no available donations or vehicles at capacity).")
        else:
            total_distance = sum(r.total_distance_km for r in route_plans)
            total_time = sum(r.total_time_minutes for r in route_plans)
            total_used = sum(r.capacity_used_kg for r in route_plans)
            st.success(
                f"Route Plan Generated! {len(route_plans)} vehicle(s) deployed, "
                f"Total distance: {total_distance} km, "
                f"Capacity used: {total_used:.1f} kg"
            )

            # Show route details in expandable sections
            for i, route in enumerate(route_plans):
                with st.expander(f"Route {i + 1}: {route.driver_id} ({route.vehicle_type or 'N/A'})", expanded=True):
                    col1, col2, col3 = st.columns(3)
                    col1.metric("Distance", f"{route.total_distance_km} km")
                    col2.metric("Time", f"{route.total_time_minutes} min")
                    col3.metric(
                        "Capacity",
                        f"{route.capacity_used_kg:.1f} / {route.max_capacity_kg:.1f} kg",
                        delta=f"{route.capacity_remaining_kg:.1f} kg remaining"
                    )

                    st.write("**Waypoint Order:**")
                    for idx, wp in enumerate(route.waypoint_order):
                        st.write(f"{idx + 1}. {wp}")

                    if route.stops:
                        st.write("**Stops Detail:**")
                        for stop in route.stops:
                            st.write(
                                f"• **{stop.get('type', 'unknown').upper()}**: {stop.get('name', 'Unknown')} "
                                f"({stop.get('latitude', 0)}, {stop.get('longitude', 0)})"
                            )

                    # LOG-2.7: Route output — coordinates, stops, distances
                    st.subheader("📍 Route Output")
                    output = route_output(route)

                    # Save route to database (FS-2.6)
                    saved_route = save_route_to_db(route, output)
                    st.caption(f"Route saved with ID: {saved_route.get('id', 'N/A')}")

                    c1, c2, c3 = st.columns(3)
                    c1.metric("Total Distance", f"{output['total_distance_km']} km")
                    c2.metric("Total Time", f"{output['total_time_minutes']} min")
                    c3.metric("Route Coordinates", f"{len(output['route_coordinates'])} points")

                    st.write("**Route Coordinates (ordered):**")
                    for idx, coord in enumerate(output['route_coordinates'], start=1):
                        st.write(f"{idx}. [{coord[0]}, {coord[1]}]")

                    st.write("**Route Segments:**")
                    for seg in output['segments']:
                        st.write(
                            f"• **{seg['from']} → {seg['to']}**: "
                            f"{seg['distance_km']} km"
                        )

                    # JSON export of full route output
                    st.download_button(
                        label=f"📥 Export Route {i + 1} Output (JSON)",
                        data=json.dumps(output, indent=2),
                        file_name=f"route_{i+1}_output.json",
                        mime="application/json",
                        key=f"export_route_{i}",
                    )

                    st.divider()

                    # Show route on map
                    st.subheader("🗺️ Route Visualization")
                    st.write("Click the button below to see the route on the map:")
                    if st.button(f"Show Route {i + 1} on Map", key=f"map_btn_{i}"):
                        # Reorder stops optimally: warehouse first, dropoff last
                        if len(route.stops) > 2:
                            # Find the dropoff stop (last one)
                            dropoff_stop = route.stops[-1]
                            # Find warehouse (first stop)
                            warehouse_stop = route.stops[0]
                            # Reorder intermediate stops
                            optimized_stops = optimize_stop_order(
                                route.stops[1:-1],  # exclude warehouse and dropoff
                                depot_index=0,
                                dropoff_index=len(route.stops) - 1
                            )
                            # Rebuild stops list with optimized order
                            optimized_route_stops = [
                                warehouse_stop,
                                *optimized_stops,
                                dropoff_stop
                            ]
                            route.optimized_stops = optimized_route_stops  # type: ignore
                        render_distribution_map(donations, [route])

    render_distribution_map(donations)