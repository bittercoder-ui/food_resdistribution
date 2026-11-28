import streamlit as st
import logging
from datetime import datetime, timedelta
from backend.models import Donation
from backend.services import create_donation, get_all_donations

logger = logging.getLogger(__name__)

def render_donor_page():
    st.header("🏪 Donor Portal - Surplus Food Listing")

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("List New Food Item")
        with st.form("donor_form"):
            food_name = st.text_input("Food Item Name", placeholder="e.g. Fresh Baguettes, Salad Boxes")
            category = st.selectbox("Food Category", ["Prepared", "Produce", "Bakery", "Dairy", "Other"])
            quantity_kg = st.number_input("Quantity (kg)", min_value=1.0, value=10.0, step=0.5)

            expiry_date = st.date_input("Expiry Date", value=datetime.now().date())
            expiry_time = st.time_input("Expiry Time", value=(datetime.now() + timedelta(hours=6)).time())

            storage_type = st.selectbox("Storage Condition", ["Room Temp", "Refrigerated", "Frozen"])

            address = st.text_input("Pickup Address", value="123 Market Street, City Center")
            lat = st.number_input("Latitude", value=3.1390, format="%.4f")
            lon = st.number_input("Longitude", value=101.6869, format="%.4f")

            submitted = st.form_submit_button("Publish Surplus Listing")

            if submitted:
                try:
                    exp_datetime = datetime.combine(expiry_date, expiry_time)
                    new_item = Donation(
                        food_name=food_name if food_name else "Surplus Food",
                        food_category=category,
                        quantity_kg=quantity_kg,
                        expiry_time=exp_datetime,
                        storage_type=storage_type,
                        latitude=lat,
                        longitude=lon,
                        status="AVAILABLE"
                    )
                    create_donation(new_item)
                    st.success(f"Successfully published listing: '{new_item.food_name}' ({quantity_kg} kg)!")
                except ValueError as e:
                    st.error(f"Validation error: {str(e)}")
                except Exception as e:
                    st.error(f"Failed to publish listing: {str(e)}")
                    logger.error(f"Donor form submission failed: {e}")

    with col2:
        st.subheader("Your Active Listings")
        all_items = get_all_donations()
        if not all_items:
            st.info("No active listings yet. Submit a listing using the form on the left.")
        else:
            for item in all_items:
                with st.expander(f"📦 {item['food_name']} ({item['quantity_kg']} kg) - Status: {item['status']}"):
                    st.write(f"**Category:** {item['food_category']}")
                    st.write(f"**Expiry Time:** {item['expiry_time']}")
                    st.write(f"**Storage:** {item['storage_type']}")
                    st.write(f"**Status:** {item['status']}")
