import streamlit as st
from backend.services import get_all_donations, claim_donation
from engine.matching import get_ranked_matches_for_recipient

def render_recipient_page():
    st.header("🤝 Recipient Portal - Food Bank & NGO Matching")

    recipient_name = st.selectbox(
        "Select Your Organization:",
        ["Hope Community Food Bank", "City Shelter NGO", "Care Center"]
    )

    st.subheader("Intelligent Food Match Recommendations")

    matches = get_ranked_matches_for_recipient(recipient_id=recipient_name)

    if not matches:
        st.info("No matching food listings currently available.")
        return

    for match in matches:
        don = match["donation"]
        score_pct = int(match["match_score"] * 100)
        urgency = match["urgency_level"]
        dist = match["distance_km"]

        col1, col2, col3 = st.columns([3, 1, 1])

        with col1:
            st.markdown(f"### {don['food_name']} ({don['quantity_kg']} kg)")
            st.write(f"**Category:** {don['food_category']} | **Storage:** {don['storage_type']}")
            st.write(f"**Location:** ({don['latitude']}, {don['longitude']}) - **{dist} km** away")

        with col2:
            st.metric("Match Score", f"{score_pct}%")
            if urgency == "CRITICAL":
                st.error("🚨 CRITICAL EXPIRY")
            elif urgency == "HIGH":
                st.warning("⚠️ HIGH URGENCY")
            else:
                st.info(f"Priority: {urgency}")

        with col3:
            # NEW: Multi-claim functionality
            st.subheader("Allocate Food")

            # Allow selecting multiple donations
            donation_ids = st.multiselect(
                f"Select donations to allocate for {don['food_name']}",
                options=[don["id"]],
                format_func=lambda x: f"{don['food_name']} ({don['quantity_kg']}kg)"
            )

            quantity_kg = st.number_input(
                "Quantity to allocate (kg)",
                min_value=0.1,
                max_value=don["quantity_kg"],
                value=1.0,
                step=0.5
            )

            if st.button("Allocate Food", key=f"allocate_{don['id']}"):
                if not donation_ids:
                    st.warning("Please select at least one donation to allocate")
                else:
                    # Claim the first selected donation with the specified quantity
                    claim_donation(
                        donation_id=donation_ids[0],
                        recipient_id=recipient_name,
                        quantity_kg=quantity_kg
                    )
                    st.success(f"Allocated {quantity_kg}kg of {don['food_name']}!")
                    st.rerun()

        st.divider()