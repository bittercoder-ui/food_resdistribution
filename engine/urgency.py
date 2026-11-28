from datetime import datetime

def compute_urgency_score(expiry_time: datetime, storage_type: str) -> str:
    """Calculates expiry urgency and returns category label."""
    # Parse string to datetime if necessary
    if isinstance(expiry_time, str):
        expiry_time = datetime.fromisoformat(expiry_time)

    # Ensure timezone awareness matches
    now = datetime.now(expiry_time.tzinfo) if expiry_time.tzinfo else datetime.now()

    delta = (expiry_time - now).total_seconds() / 3600

    if delta < 2: return "CRITICAL"
    if delta < 6: return "HIGH"
    if delta < 12: return "MEDIUM"
    return "LOW"
