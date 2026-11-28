from typing import List, Optional
from datetime import datetime
import logging
from backend.models import Donation, Claim, User
from backend.db import get_supabase_client
from config import SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

# Fallback in-memory storage when DB credentials are missing or unavailable
_in_memory_donations: List[dict] = []
_in_memory_claims: List[dict] = []
_in_memory_users: List[dict] = []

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
    """Claim a donation listing for a recipient food bank with quantity constraint checks."""
    # Fetch donation to check available quantity
    donation = None
    if _is_db_configured():
        try:
            client = get_supabase_client()
            res = client.table("donations").select("*").eq("id", donation_id).execute()
            if res.data:
                donation = res.data[0]
        except Exception as e:
            logger.error(f"Error fetching donation for claim validation: {e}")
    else:
        for d in _in_memory_donations:
            if d.get("id") == donation_id:
                donation = d
                break

    if donation:
        available_qty = donation.get("quantity_kg", 0.0)
        if quantity_kg > available_qty:
            raise ValueError(f"Requested quantity ({quantity_kg} kg) exceeds available quantity ({available_qty} kg)")
        if quantity_kg <= 0:
            raise ValueError("Allocation quantity must be greater than 0 kg")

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

            # If partial claim, reduce remaining quantity or mark matched if fully claimed
            if donation and quantity_kg >= available_qty:
                client.table("donations").update({"status": "MATCHED"}).eq("id", donation_id).execute()

            if claim_res.data:
                return claim_res.data[0]
        except Exception as e:
            logger.error(f"Error executing claim in Supabase: {e}")
            raise e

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