"""Typed exceptions for the food redistribution backend (FS-2.7).

Using distinct exception types lets the UI show a precise message instead of
leaking raw database errors to users.
"""


class FoodRedistributionError(Exception):
    """Base class for all application errors."""


class ValidationError(FoodRedistributionError):
    """User input or business-rule violation (safe to show to the user)."""


class DatabaseError(FoodRedistributionError):
    """Infrastructure failure talking to Supabase (log it, show a generic message)."""


class NotFoundError(FoodRedistributionError):
    """The requested record does not exist."""
