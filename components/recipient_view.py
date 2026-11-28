import logging
import streamlit as st
from backend.services import (
    claim_donation,
    cancel_claim,
    get_claims_by_recipient,
    update_claim_status,
    get_users_by_role,
)
from backend.exceptions import ValidationError, DatabaseError, NotFoundError
from engine.ai_module import get_ai_ranked_matches_for_recipient

logger = logging.getLogger(__name__)


def _resolve_recipient() -> tuple[str, str]:
    """Return (recipient_id, display_name) for the selected organization.

    Prefers real RECIPIENT users from the database so that claims reference a
    valid UUID. Falls back to a demo name when no recipient users exist.
    """
    recipients = get_users_by_role("RECIPIENT")

    if recipients:
        name_to_id = {r["name"]: r["id"] for r in recipients}
        selected_name = st.selectbox("Select Your Organization:", list(name_to_id.keys()))
        return name_to_id[selected_name], selected_name

    # Fallback: no recipients seeded in DB - demo mode (claims may fail FK checks)
    st.warning("No recipient organizations found in the database. Showing demo mode.")
    selected_name = st.selectbox(
        "Select Your Organization:",
        ["Hope Community Food Bank", "City Shelter NGO", "Care Center"],
    )
    return selected_name, selected_name


def _render_my_claims(recipient_id: str):
    """FS-2.1: Show and manage the recipient's existing claims."""
    st.subheader("📋 My Claims")

    try:
        claims = get_claims_by_recipient(recipient_id)
    except DatabaseError as e:
        logger.error(f"Failed to load claims for recipient {recipient_id}: {e}")
        st.error("Unable to load your claims right now. Please try again later.")
        return
    except Exception as e:
        logger.error(f"Unexpected error loading claims: {e}")
        st.error("An unexpected error occurred while loading your claims.")
        return

    if not claims:
        st.info("You have no claims yet. Allocate food above to create one.")
        return

    status_badge = {
        "PENDING": "🟡 PENDING",
        "IN_TRANSIT": "🔵 IN_TRANSIT",
        "COMPLETED": "🟢 COMPLETED",
        "CANCELLED": "🔴 CANCELLED",
    }
    next_status = {"PENDING": "IN_TRANSIT", "IN_TRANSIT": "COMPLETED"}

    for c in claims:
        claim_id = c.get("id")
        status = (c.get("status") or "PENDING").upper()
        with st.expander(
            f"{status_badge.get(status, status)} — Claim {str(claim_id)[:8]} "
            f"({c.get('allocated_quantity_kg', 0)} kg)"
        ):
            st.write(f"**Donation ID:** {c.get('donation_id')}")
            st.write(f"**Allocated Quantity:** {c.get('allocated_quantity_kg', 0)} kg")
            if c.get("claimed_at"):
                st.write(f"**Claimed At:** {c.get('claimed_at')}")

            # Claim lifecycle actions
            col_action1, col_action2 = st.columns(2)
            with col_action1:
                if status in next_status:
                    if st.button(f"Mark as {next_status[status]}", key=f"advance_{claim_id}"):
                        try:
                            update_claim_status(claim_id, next_status[status])
                            st.success(f"Claim moved to {next_status[status]}!")
                            st.rerun()
                        except ValidationError as e:
                            st.error(f"Claim validation: {str(e)}")
                        except DatabaseError as e:
                            st.error("Database error updating claim. Please try again later.")
                        except Exception as e:
                            logger.error(f"Error advancing claim {claim_id}: {e}")
                            st.error("Unexpected error updating claim.")

            with col_action2:
                if status == "PENDING":
                    if st.button(f"Cancel Claim", key=f"cancel_{claim_id}"):
                        try:
                            cancel_claim(claim_id)
                            st.success("Claim cancelled.")
                            st.rerun()
                        except ValidationError as e:
                            st.error(str(e))
                        except DatabaseError as e:
                            st.error("Database error cancelling claim. Please try again later.")
                        except Exception as e:
                            logger.error(f"Error cancelling claim {claim_id}: {e}")
                            st.error("Unexpected error cancelling claim.")


def render_recipient_page():
    st.header("🤝 Recipient Portal - Food Bank & NGO Matching")

    try:
        recipient_id, recipient_name = _resolve_recipient()
    except Exception as e:
        logger.error(f"Error resolving recipient: {e}")
        st.error("Could not load recipient information.")
        return

    st.subheader("Intelligent Food Match Recommendations")

    try:
        matches = get_ai_ranked_matches_for_recipient(recipient_id)
    except Exception as e:
        logger.error(f"Error fetching AI matches: {e}")
        st.error("Unable to load food recommendations right now. Please try again later.")
        return

    if not matches:
        st.info("No matching food listings currently available.")
    else:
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
                    st.error("CRITICAL EXPIRY")
                elif urgency == "HIGH":
                    st.warning("HIGH URGENCY")
                else:
                    st.info(f"Priority: {urgency}")

            with col3:
                st.subheader("Allocate Food")

                donation_ids = st.multiselect(
                    f"Select donations to allocate for {don['food_name']}",
                    options=[don["id"]],
                    format_func=lambda x: f"{don['food_name']} ({don['quantity_kg']}kg)",
                    key=f"select_{don['id']}",
                )

                quantity_kg = st.number_input(
                    "Quantity to allocate (kg)",
                    min_value=0.1,
                    max_value=float(don["quantity_kg"]),
                    value=1.0,
                    step=0.5,
                    key=f"quantity_{don['id']}",
                )

                if st.button("Allocate Food", key=f"allocate_{don['id']}"):
                    if not donation_ids:
                        st.warning("Please select at least one donation to allocate")
                    else:
                        try:
                            claim_donation(
                                donation_id=donation_ids[0],
                                recipient_id=recipient_id,
                                quantity_kg=quantity_kg,
                            )
                            st.success(f"Allocated {quantity_kg}kg of {don['food_name']}!")
                            st.rerun()
                        except ValidationError as e:
                            st.error(f"Allocation failed: {str(e)}")
                        except DatabaseError as e:
                            st.error("Database error saving allocation. Please try again later.")
                        except NotFoundError as e:
                            st.error(str(e))
                        except Exception as e:
                            logger.error(f"Unexpected allocation error: {e}")
                            st.error("An unexpected error occurred during allocation.")

            st.divider()

    st.divider()
    _render_my_claims(recipient_id)
