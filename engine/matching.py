from backend.services import get_all_donations, get_user
from engine.urgency import compute_urgency_score
from utils.geo import haversine_distance

def get_ranked_matches_for_recipient(recipient_id: str) -> list:
    """Rank available donations by distance and urgency for a recipient."""
    all_donations = get_all_donations(status_filter="AVAILABLE")

    # Look up the recipient's real location from the database
    recipient = get_user(recipient_id)
    if recipient:
        rec_lat = recipient["latitude"]
        rec_lon = recipient["longitude"]
    else:
        # Fallback to city center if recipient not found
        rec_lat, rec_lon = 3.1390, 101.6869

    results = []
    for d in all_donations:
        dist = haversine_distance(rec_lat, rec_lon, d["latitude"], d["longitude"])
        urgency = compute_urgency_score(d["expiry_time"], d["storage_type"])

        # Simple scoring
        score = (1.0 / (dist + 1)) * 0.5 + (0.5 if urgency == "CRITICAL" else 0.2)

        results.append({
            "donation": d,
            "recipient_id": recipient_id,
            "match_score": min(score, 1.0),
            "urgency_level": urgency,
            "distance_km": round(dist, 2)
        })

    return sorted(results, key=lambda x: x["match_score"], reverse=True)
