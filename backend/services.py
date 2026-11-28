from typing import List, Optional, Dict, Any
from datetime import datetime
import logging
from backend.models import Donation, Claim, User, RoutePlan, SavedRoute
from engine.urgency import compute_urgency_score
from backend.db import get_supabase_client
from config import SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

# Fallback in-memory storage when DB credentials are missing or unavailable
_in_memory_donations: List[dict] = []
_in_memory_claims: List[dict] = []
_in_memory_users: List[dict] = []
_in_memory_routes: List[dict] = []

def _is_db_configured() -> bool:
    """Check if Supabase credentials are present."""
    return bool(SUPABASE_URL and SUPABASE_KEY)

def get_all_donations(status_filter: Optional[str] = None) -> List[dict]:
    """Retrieve all food donations from Supabase (or fallback in-memory)."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            query = client.table("donations").select("*")
            if status_filter:
                query = query.eq("status", status_filter)
            res = query.execute()
            return res.data or []
        except Exception as e:
            logger.error(f"Error fetching donations from Supabase: {e}")

    # Fallback in-memory behavior
    if status_filter:
        return [d for d in _in_memory_donations if d.get("status") == status_filter]
    return _in_memory_donations

def create_donation(donation: Donation) -> dict:
    """Insert a new food listing into Supabase (or fallback in-memory)."""
    data = donation.model_dump(exclude_none=True)

    # Format datetime if present
    if isinstance(data.get("expiry_time"), datetime):
        data["expiry_time"] = data["expiry_time"].isoformat()

    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("donations").insert(data).execute()
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.error(f"Error creating donation in Supabase: {e}")

    # Fallback in-memory behavior
    if not data.get("id"):
        data["id"] = f"don_{len(_in_memory_donations) + 1}"
    _in_memory_donations.append(data)
    return data

def claim_donation(donation_id: str, recipient_id: str, quantity_kg: float) -> dict:
    """Claim a donation listing for a recipient food bank with quantity constraint checks.

    Raises:
        ValidationError: on expired donations, bad quantities, or already-claimed items.
        NotFoundError: when the donation does not exist.
        DatabaseError: when Supabase rejects the write for an infrastructure reason.
    """
    donation = None
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("donations").select("*").eq("id", donation_id).execute()
            if res.data:
                donation = res.data[0]
        except Exception as e:
            logger.error(f"Error fetching donation for claim validation: {e}")
            raise DatabaseError(f"Could not validate donation: {e}") from e
    else:
        for d in _in_memory_donations:
            if d.get("id") == donation_id:
                donation = d
                break

    if donation is None:
        raise NotFoundError(f"Donation {donation_id} not found")

    # Check expiry - cannot claim expired donations
    expiry_time = donation.get("expiry_time")
    if expiry_time:
        try:
            if isinstance(expiry_time, str):
                expiry_time = datetime.fromisoformat(expiry_time)
            now = datetime.now(expiry_time.tzinfo) if expiry_time.tzinfo else datetime.now()
            if expiry_time < now:
                raise ValidationError("Cannot claim an expired donation")
        except ValidationError:
            raise
        except (ValueError, TypeError) as e:
            # A malformed stored timestamp should not crash the claim flow
            logger.warning(f"Unparseable expiry_time for donation {donation_id}: {e}")

    available_qty = donation.get("quantity_kg", 0.0)
    if quantity_kg <= 0:
        raise ValidationError("Allocation quantity must be greater than 0 kg")
    if quantity_kg > available_qty:
        raise ValidationError(
            f"Requested quantity ({quantity_kg} kg) exceeds available quantity ({available_qty} kg)"
        )

    # Don't allow claims against listings that are no longer available
    status = (donation.get("status") or "AVAILABLE").upper()
    if status in {"MATCHED", "IN_TRANSIT", "DELIVERED", "EXPIRED"}:
        raise ValidationError(f"Donation is no longer available (status: {status})")

    claim_payload = {
        "donation_id": donation_id,
        "recipient_id": recipient_id,
        "allocated_quantity_kg": quantity_kg,
        "status": "PENDING"
    }

    if _is_db_configured():
        try:
            client = get_supabase_client()
            claim_res = client.table("claims").insert(claim_payload).execute()

            # If fully claimed, mark the donation as matched
            if quantity_kg >= available_qty:
                client.table("donations").update({"status": "MATCHED"}).eq("id", donation_id).execute()

            if claim_res.data:
                return claim_res.data[0]
            raise DatabaseError("Insert returned no data")
        except FoodRedistributionError:
            raise
        except Exception as e:
            logger.error(f"Error executing claim in Supabase: {e}")
            raise DatabaseError(f"Could not save claim: {e}") from e

    # Fallback in-memory behavior
    claim_payload["id"] = f"claim_{len(_in_memory_claims) + 1}"
    _in_memory_claims.append(claim_payload)
    for d in _in_memory_donations:
        if d.get("id") == donation_id:
            if quantity_kg >= d.get("quantity_kg", 0.0):
                d["status"] = "MATCHED"
            break

    return claim_payload

def create_user(user: User) -> dict:
    """Insert a new user (donor, recipient, or logistics) into Supabase."""
    data = user.model_dump(exclude_none=True)
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("users").insert(data).execute()
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.error(f"Error creating user in Supabase: {e}")

    if not data.get("id"):
        data["id"] = f"user_{len(_in_memory_users) + 1}"
    _in_memory_users.append(data)
    return data

def get_user(user_id: str) -> Optional[dict]:
    """Retrieve user details by ID."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("users").select("*").eq("id", user_id).execute()
            if res.data:
                return res.data[0]
        except Exception as e:
            logger.error(f"Error fetching user from Supabase: {e}")

    for u in _in_memory_users:
        if u.get("id") == user_id:
            return u
    return None

def get_users_by_role(role: str) -> List[dict]:
    """Retrieve users filtered by role (DONOR, RECIPIENT, LOGISTICS)."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("users").select("*").eq("role", role).execute()
            return res.data or []
        except Exception as e:
            logger.error(f"Error fetching users by role: {e}")

    return [u for u in _in_memory_users if u.get("role") == role]

def get_analytics_summary() -> dict:
    """Return aggregated KPIs for dashboard."""
    donations = get_all_donations()
    total_rescued_kg = sum(
        d.get("quantity_kg", 0.0) for d in donations if d.get("status") in ["MATCHED", "DELIVERED"]
    )
    return {
        "total_donations": len(donations),
        "active_listings": len([d for d in donations if d.get("status") == "AVAILABLE"]),
        "total_rescued_kg": total_rescued_kg,
        "meals_provided": int(total_rescued_kg * 2.5),
        "co2_saved_kg": round(total_rescued_kg * 2.5, 2)
    }

def allocate_food_to_recipients(donation_ids: List[str], recipient_id: str, quantity_kg: float) -> dict:
    """Allocate food to a recipient with strict quantity constraint checks."""
    if not donation_ids:
        raise ValueError("At least one donation ID must be provided")

    # Delegate to claim_donation which validates quantity constraints
    return claim_donation(donation_id=donation_ids[0], recipient_id=recipient_id, quantity_kg=quantity_kg)


def save_route_to_db(route: RoutePlan, route_output: Dict[str, Any]) -> dict:
    """Persist a route to the Supabase routes table (FS-2.6).

    Stores the waypoint order as JSONB and the full route_output payload
    for audit/traceability purposes.
    """
    if not _is_db_configured():
        saved = {
            "id": f"route_{len(_in_memory_routes) + 1}",
            "driver_id": route.driver_id,
            "waypoint_order": route_output.get("route_coordinates", []),
            "estimated_distance_km": route_output.get("total_distance_km"),
            "route_payload": route_output,
        }
        _in_memory_routes.append(saved)
        return saved

    try:
        client = get_supabase_client()
        payload_to_store = route_output.copy()
        # Remove fields duplicated in their own columns
        for key in ("driver_id", "vehicle_id", "vehicle_type"):
            payload_to_store.pop(key, None)

        # Only pass driver_id when it is a real UUID (FK to users.id);
        # placeholder driver IDs from DEFAULT_VEHICLES would fail the FK.
        def _as_uuid(value):
            try:
                import uuid
                return str(uuid.UUID(str(value)))
            except (ValueError, AttributeError, TypeError):
                return None

        full_payload = {
            "driver_id": _as_uuid(route.driver_id),
            "waypoint_order": route_output.get("route_coordinates", []),
            "estimated_distance_km": route_output.get("total_distance_km"),
            "route_payload": payload_to_store,
        }

        # Try full insert; if the route_payload column doesn't exist yet,
        # retry without it so the route is still recorded.
        attempts = [full_payload]
        without_payload = {k: v for k, v in full_payload.items() if k != "route_payload"}
        attempts.append(without_payload)

        last_error = None
        for payload in attempts:
            try:
                res = client.table("routes").insert(payload).execute()
                if res.data:
                    return res.data[0]
            except Exception as e:
                last_error = e
                # Only retry when the failure is a missing route_payload column
                if "route_payload" not in str(e):
                    break

        raise ValueError(f"Failed to save route to database: {last_error}")
    except Exception as e:
        logger.error(f"Error saving route to Supabase: {e}")
        raise e


# --- Claim Management (FS-2.1) ---

def get_claims_by_recipient(recipient_id: str) -> List[dict]:
    """Retrieve all donation claims made by a specific recipient."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("claims").select("*").eq("recipient_id", recipient_id).execute()
            return res.data or []
        except Exception as e:
            logger.error(f"Error fetching claims for recipient {recipient_id}: {e}")

    # Fallback in-memory behavior
    return [c for c in _in_memory_claims if c.get("recipient_id") == recipient_id]


def get_claims_by_donation(donation_id: str) -> List[dict]:
    """Retrieve all donation claims for a specific donation."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("claims").select("*").eq("donation_id", donation_id).execute()
            return res.data or []
        except Exception as e:
            logger.error(f"Error fetching claims for donation {donation_id}: {e}")

    # Fallback in-memory behavior
    return [c for c in _in_memory_claims if c.get("donation_id") == donation_id]


def get_all_claims() -> List[dict]:
    """Retrieve all donation claims (for admin review)."""
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("claims").select("*").execute()
            return res.data or []
        except Exception as e:
            logger.error(f"Error fetching all claims: {e}")

    # Fallback in-memory behavior
    return list(_in_memory_claims)


def cancel_claim(claim_id: str) -> dict:
    """Cancel an active claim (PENDING -> CANCELLED).

    Only claims that are still PENDING can be cancelled.
    """
    if _is_db_configured():
        try:
            client = get_supabase_client()
            # Check if claim exists and is still pending
            claim_res = client.table("claims").select("status").eq("id", claim_id).execute()
            if not claim_res.data:
                raise ValueError(f"Claim {claim_id} not found")

            claim = claim_res.data[0]
            if claim.get("status") != "PENDING":
                raise ValidationError(f"Cannot cancel claim with status {claim.get('status')}. Only PENDING claims are cancellable.")

            # Update claim status
            claim_res = client.table("claims").update({"status": "CANCELLED"}).eq("id", claim_id).execute()
            if claim_res.data:
                return claim_res.data[0]

            raise DatabaseError("Failed to update claim status")
        except Exception as e:
            logger.error(f"Error cancelling claim {claim_id}: {e}")
            raise DatabaseError(f"Could not cancel claim: {e}") from e

    # Fallback in-memory behavior
    for c in _in_memory_claims:
        if c.get("id") == claim_id:
            if c.get("status") != "PENDING":
                raise ValidationError(f"Cannot cancel claim with status {c.get('status')}. Only PENDING claims are cancellable.")
            c["status"] = "CANCELLED"
            return c

    raise ValueError(f"Claim {claim_id} not found")


def update_claim_status(claim_id: str, new_status: str) -> dict:
    """Update the status of a claim (PENDING -> IN_TRANSIT -> COMPLETED or CANCELLED)."""
    valid_statuses = {"PENDING", "IN_TRANSIT", "COMPLETED", "CANCELLED"}
    if new_status.upper() not in valid_statuses:
        raise ValidationError(f"Invalid claim status: {new_status}. Must be one of {valid_statuses}")

    new_status = new_status.upper()

    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("claims").update({"status": new_status}).eq("id", claim_id).execute()

            # If claim is moved to IN_TRANSIT, mark donation as IN_TRANSIT (collected)
            if new_status == "IN_TRANSIT":
                claim_res = client.table("claims").select("donation_id").eq("id", claim_id).execute()
                if claim_res.data:
                    client.table("donations").update({"status": "IN_TRANSIT"}).eq("id", claim_res.data[0]["donation_id"]).execute()

            # If claim is completed, mark donation as DELIVERED
            if new_status == "COMPLETED":
                claim_res = client.table("claims").select("donation_id").eq("id", claim_id).execute()
                if claim_res.data:
                    client.table("donations").update({"status": "DELIVERED"}).eq("id", claim_res.data[0]["donation_id"]).execute()

            if res.data:
                return res.data[0]
            raise ValueError(f"Claim {claim_id} not found")
        except Exception as e:
            logger.error(f"Error updating claim {claim_id}: {e}")
            raise DatabaseError(f"Could not update claim {claim_id}: {e}") from e

    # Fallback in-memory behavior
    for c in _in_memory_claims:
        if c.get("id") == claim_id:
            c["status"] = new_status

            donation_id = c.get("donation_id")
            if new_status == "IN_TRANSIT":
                for d in _in_memory_donations:
                    if d.get("id") == donation_id:
                        d["status"] = "IN_TRANSIT"
                        break
            elif new_status == "COMPLETED":
                for d in _in_memory_donations:
                    if d.get("id") == donation_id:
                        d["status"] = "DELIVERED"
                        break
            return c

    raise ValueError(f"Claim {claim_id} not found")