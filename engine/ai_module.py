"""AI-powered ranking of donations for recipients."""
import json
import logging
import os
from typing import List, Optional

import httpx

from backend.services import get_all_donations, get_user
from engine.urgency import compute_urgency_score
from utils.geo import haversine_distance
from config import OPENROUTER_API_KEY, OPENROUTER_MODEL, OPENROUTER_BASE_URL

logger = logging.getLogger(__name__)

# OpenRouter client setup
_openrouter_client = None


def _get_openrouter_client():
    """Lazy-initialize the OpenRouter client with API key."""
    global _openrouter_client
    if _openrouter_client is None:
        if not OPENROUTER_API_KEY or OPENROUTER_API_KEY == "YOUR_OPENROUTER_KEY":
            logger.warning("OpenRouter API key not configured; using heuristic ranking")
            _openrouter_client = None
        else:
            _openrouter_client = httpx.Client(
                base_url=OPENROUTER_BASE_URL.rstrip("/"),
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/bittercoder-ui/food_redistribution",
                    "X-Title": "Food Redistribution AI Ranking",
                },
                timeout=60.0,
            )
    return _openrouter_client


def _is_openrouter_api_configured() -> bool:
    """Check if a real OpenRouter API key is configured."""
    key = (OPENROUTER_API_KEY or "").strip()
    return key != "" and key != "YOUR_OPENROUTER_KEY"


# Claude API integration for AI-enhanced ranking (kept as fallback)
_client = None


def _get_client():
    """Lazy-initialize the Anthropic client as fallback."""
    global _client
    if _client is None:
        from anthropic import Anthropic
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if key and key != "YOUR_ANTHROPIC_API_KEY":
            _client = Anthropic(api_key=key)
        else:
            _client = None
    return _client


def get_ai_ranked_matches_for_recipient(recipient_id: str) -> list:
    """AI-powered ranking of donations for a recipient.

    Uses the OpenRouter AI API to enhance the heuristic scoring with
    reasoning capabilities. Falls back to pure heuristic if
    the API is unavailable or returns an error.
    """
    all_donations = get_all_donations(status_filter="AVAILABLE")

    # Look up the recipient's real location from the database
    recipient = get_user(recipient_id)
    if recipient:
        rec_lat = recipient["latitude"]
        rec_lon = recipient["longitude"]
    else:
        # Fallback to city center if recipient not found
        rec_lat, rec_lon = 3.1390, 101.6869

    # Filter donations with valid id
    valid_donations = [d for d in all_donations if d.get("id")]

    if not valid_donations:
        return []

    # Build candidate summaries for OpenRouter
    candidates = []
    for d in valid_donations:
        dist = haversine_distance(rec_lat, rec_lon, d["latitude"], d["longitude"])
        urgency = compute_urgency_score(d["expiry_time"], d["storage_type"])
        candidates.append({
            "id": d["id"],
            "food_name": d.get("food_name", "Unknown"),
            "quantity_kg": d.get("quantity_kg", 0),
            "category": d.get("food_category", "uncategorized"),
            "distance_km": round(dist, 2),
            "urgency": urgency,
            "expiry": str(d.get("expiry_time", "unknown")),
        })

    # Try OpenRouter API for AI-enhanced ranking
    if not _is_openrouter_api_configured():
        logger.warning("OpenRouter API key not configured; using heuristic ranking")

    if _is_openrouter_api_configured():
        try:
            client = _get_openrouter_client()
            if client is None:
                raise RuntimeError("OpenRouter client not initialized")

            candidate_summaries = json.dumps(candidates, indent=2)[:8000]

            system_prompt = """You are an AI assistant for a food redistribution network.
Rank these donations by how well they match a recipient's needs. Consider:
1. Proximity (closer = better)
2. Urgency (CRITICAL/HIGH urgency = better)
3. Quantity (larger quantities = better, but don't exceed reasonable needs)
4. Category relevance

Return a JSON array matching the input order, each with:
- "match_score": number 0.0-1.0 (1.0 = best match)
- "reason": brief text explaining the score

Be conservative - scores should mostly be 0.3-0.8 range. Do NOT include any reasoning about user identity or personal data."""

            user_prompt = f"""Rank these {len(candidates)} donations for recipient matching. Return ONLY valid JSON array.

{candidate_summaries}"""

            response = client.post(
                "/chat/completions",
                json={
                    "model": OPENROUTER_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4000,
                },
            )

            if response.status_code != 200:
                logger.error(f"OpenRouter API error: {response.status_code} {response.text}")
                raise RuntimeError(f"OpenRouter API returned status {response.status_code}")

            response_data = response.json()

            # Extract response text (OpenAI-compatible format)
            if "choices" in response_data and len(response_data["choices"]) > 0:
                text = response_data["choices"][0]["message"]["content"]
            else:
                raise RuntimeError("Unexpected OpenRouter API response format")

            # Extract JSON array from response
            scores = json.loads(text)

            # Rebuild results with scores
            results = []
            for i, d in enumerate(valid_donations):
                if i < len(scores) and "match_score" in scores[i]:
                    score = float(scores[i]["match_score"])
                else:
                    # Fall back to heuristic
                    dist = haversine_distance(rec_lat, rec_lon, d["latitude"], d["longitude"])
                    urgency = compute_urgency_score(d["expiry_time"], d["storage_type"])
                    score = (
                        (1.0 / (dist + 1)) * 0.3
                        + (0.5 if urgency == "CRITICAL" else 0.2 if urgency == "HIGH" else 0.1)
                        + (d["quantity_kg"] / 100) * 0.4
                    )
                    score = min(score, 1.0)

                results.append({
                    "donation": d,
                    "recipient_id": recipient_id,
                    "match_score": round(score, 2),
                    "urgency_level": candidates[i]["urgency"],
                    "distance_km": candidates[i]["distance_km"],
                    "confidence": round(score, 2),
                })

            return sorted(results, key=lambda x: x["match_score"], reverse=True)

        except Exception as e:
            logger.error(f"OpenRouter API failed, falling back to heuristic: {e}")

    # Pure heuristic fallback
    results = []
    for d in valid_donations:
        dist = haversine_distance(rec_lat, rec_lon, d["latitude"], d["longitude"])
        urgency = compute_urgency_score(d["expiry_time"], d["storage_type"])
        score = (
            (1.0 / (dist + 1)) * 0.3
            + (0.5 if urgency == "CRITICAL" else 0.2 if urgency == "HIGH" else 0.1)
            + (d["quantity_kg"] / 100) * 0.4
        )
        score = min(score, 1.0)

        results.append({
            "donation": d,
            "recipient_id": recipient_id,
            "match_score": round(score, 2),
            "urgency_level": urgency,
            "distance_km": round(dist, 2),
            "confidence": round(score, 2),
        })

    return sorted(results, key=lambda x: x["match_score"], reverse=True)