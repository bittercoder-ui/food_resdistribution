from pydantic import BaseModel, Field, field_validator, EmailStr
from typing import Optional, List
from datetime import datetime, timezone

class User(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, description="User or organization name")
    role: str = Field(..., description="Role must be DONOR, RECIPIENT, or LOGISTICS")
    address: Optional[str] = None
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    contact_email: Optional[str] = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        valid_roles = {"DONOR", "RECIPIENT", "LOGISTICS"}
        v_upper = v.upper()
        if v_upper not in valid_roles:
            raise ValueError(f"Role must be one of {valid_roles}")
        return v_upper

class Donation(BaseModel):
    id: Optional[str] = None
    donor_id: Optional[str] = None
    donor_name: Optional[str] = "Donor Partner"
    food_name: str = Field(..., min_length=1)
    food_category: str = Field(..., description="Category like Prepared, Produce, Bakery, Dairy")
    quantity_kg: float = Field(..., gt=0.0, description="Quantity in kg must be greater than 0")
    expiry_time: datetime
    storage_type: str = Field("Room Temp", description="Room Temp, Refrigerated, or Frozen")
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    status: str = Field("AVAILABLE", description="AVAILABLE, MATCHED, IN_TRANSIT, DELIVERED, EXPIRED")

    @field_validator("expiry_time")
    @classmethod
    def validate_expiry(cls, v: datetime) -> datetime:
        # If the datetime is naive (no timezone), compare to datetime.now()
        # If it has a timezone, compare to datetime.now() with that same timezone
        now = datetime.now(v.tzinfo) if v.tzinfo else datetime.now()
        if v < now:
            raise ValueError("Expiry time must be in the future")
        return v

    @field_validator("food_category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        valid_cats = {"Prepared", "Produce", "Bakery", "Dairy", "Other"}
        if v not in valid_cats:
            raise ValueError(f"Category must be one of {valid_cats}")
        return v

    @field_validator("storage_type")
    @classmethod
    def validate_storage(cls, v: str) -> str:
        valid_types = {"Room Temp", "Refrigerated", "Frozen"}
        if v not in valid_types:
            raise ValueError(f"Storage type must be one of {valid_types}")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid_statuses = {"AVAILABLE", "MATCHED", "IN_TRANSIT", "DELIVERED", "EXPIRED"}
        v_upper = v.upper()
        if v_upper not in valid_statuses:
            raise ValueError(f"Status must be one of {valid_statuses}")
        return v_upper

class Claim(BaseModel):
    id: Optional[str] = None
    donation_id: str
    recipient_id: str
    allocated_quantity_kg: float = Field(..., gt=0.0)
    status: str = Field("PENDING", description="PENDING, IN_TRANSIT, COMPLETED, CANCELLED")

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid_statuses = {"PENDING", "IN_TRANSIT", "COMPLETED", "CANCELLED"}
        v_upper = v.upper()
        if v_upper not in valid_statuses:
            raise ValueError(f"Status must be one of {valid_statuses}")
        return v_upper

class MatchRecommendation(BaseModel):
    donation: Donation
    recipient_id: str
    match_score: float = Field(..., ge=0.0, le=1.0)
    urgency_level: str
    distance_km: float = Field(..., ge=0.0)

class Vehicle(BaseModel):
    id: Optional[str] = None
    driver_id: str = Field(..., description="Driver/user ID assigned to this vehicle")
    vehicle_type: str = Field("van", description="Vehicle type: van, truck, bike")
    max_capacity_kg: float = Field(..., gt=0.0, description="Maximum weight capacity in kg")
    max_volume_m3: Optional[float] = Field(None, gt=0.0, description="Maximum volume capacity in cubic meters")
    license_plate: Optional[str] = None
    is_active: bool = True

    @field_validator("vehicle_type")
    @classmethod
    def validate_vehicle_type(cls, v: str) -> str:
        valid_types = {"van", "truck", "bike"}
        v_lower = v.lower()
        if v_lower not in valid_types:
            raise ValueError(f"Vehicle type must be one of {valid_types}")
        return v_lower


class RoutePlan(BaseModel):
    driver_id: Optional[str] = "DRIVER_01"
    vehicle_id: Optional[str] = None
    vehicle_type: Optional[str] = None
    max_capacity_kg: Optional[float] = None
    capacity_used_kg: float = Field(0.0, ge=0.0)
    capacity_remaining_kg: float = Field(0.0, ge=0.0)
    waypoint_order: List[str]
    total_distance_km: float = Field(..., ge=0.0)
    total_time_minutes: float = Field(..., ge=0.0)
    stops: List[dict]


class SavedRoute(BaseModel):
    """Persisted route record (FS-2.6) stored in the `routes` table."""
    id: Optional[str] = None
    driver_id: Optional[str] = None
    waypoint_order: List[str] = Field(default_factory=list)
    estimated_distance_km: Optional[float] = Field(None, ge=0.0)
    route_payload: Optional[dict] = None  # full route_output() payload for audit

