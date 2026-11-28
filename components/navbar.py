import streamlit as st

def render_navbar() -> str:
    try:
        st.title("🍲 Food Expiry Redistribution Network")
        st.caption("Connecting Surplus Food Donors with Recipients & Logistics in Real Time")

        selected_role = st.selectbox(
            "Select Portal View:",
            ["Donor", "Recipient Food Bank", "Logistics & Admin"],
            index=0,
            key="nav_role_select"
        )
        return selected_role
    except Exception as e:
        st.error("Navigation error: " + str(e))
        return "Donor"  # fallback
