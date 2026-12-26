"""Pydantic validation schemas for CrisisGrid REST API."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

IncidentCategory = Literal[
    "flood",
    "cyclone",
    "landslide",
    "fire",
    "earthquake",
    "medical_emergency",
    "trapped_person",
    "infrastructure_damage",
    "food_water_shortage",
    "other",
]

IncidentStatus = Literal[
    "reported",
    "ai_analysed",
    "under_verification",
    "verified",
    "team_assigned",
    "in_progress",
    "resolved",
    "rejected",
    "duplicate",
]

PriorityLevel = Literal["critical", "high", "medium", "low"]
UserRole = Literal["admin", "rescue_member", "shelter_manager", "citizen"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=32)


class IncidentCreateRequest(BaseModel):
    reported_category: IncidentCategory
    title: str = Field(min_length=4, max_length=140)
    description: str = Field(min_length=10, max_length=2500)
    location_address: str = Field(min_length=3, max_length=240)
    district: Optional[str] = Field(default=None, max_length=100)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    location_source: Literal["browser_gps", "manual_map", "manual_text", "demo_simulated"] = "manual_text"
    people_affected: int = Field(default=1, ge=0, le=50000)
    anyone_trapped: bool = False
    medical_required: bool = False
    food_water_required: bool = False
    reporter_name: Optional[str] = Field(default=None, max_length=100)
    reporter_contact: Optional[str] = Field(default=None, max_length=80)


class IncidentUpdateRequest(BaseModel):
    status: Optional[IncidentStatus] = None
    verified_category: Optional[str] = None
    final_priority: Optional[PriorityLevel] = None
    priority_override_reason: Optional[str] = Field(default=None, max_length=500)
    duplicate_of_incident_id: Optional[str] = None
    internal_notes: Optional[str] = Field(default=None, max_length=2000)
    resolution_notes: Optional[str] = Field(default=None, max_length=2000)
    reason: Optional[str] = Field(default=None, max_length=500)


class TeamCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=120)
    leader_name: str = Field(min_length=2, max_length=100)
    contact_phone: str = Field(min_length=5, max_length=32)
    contact_email: Optional[str] = Field(default=None, max_length=160, pattern=EMAIL_PATTERN)
    capabilities: List[str] = Field(default_factory=list)
    member_count: int = Field(default=6, ge=1, le=200)
    availability: Literal["available", "deployed", "standby", "offline"] = "available"
    current_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    current_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    location_label: Optional[str] = Field(default=None, max_length=160)


class TeamUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    leader_name: Optional[str] = None
    contact_phone: Optional[str] = None
    capabilities: Optional[List[str]] = None
    member_count: Optional[int] = Field(default=None, ge=1, le=200)
    availability: Optional[Literal["available", "deployed", "standby", "offline"]] = None
    status: Optional[Literal["active", "en_route", "on_site", "returning", "inactive"]] = None
    current_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    current_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    location_label: Optional[str] = None
    location_source: Optional[Literal["manual", "browser_gps", "base_station", "demo_simulated"]] = None


class AssignTeamRequest(BaseModel):
    team_id: str
    dispatch_notes: Optional[str] = Field(default=None, max_length=1000)


class AssignmentProgressRequest(BaseModel):
    assignment_status: Literal["acknowledged", "en_route", "on_site", "completed", "cancelled"]
    field_notes: Optional[str] = Field(default=None, max_length=1500)
    resolution_notes: Optional[str] = Field(default=None, max_length=1500)
    current_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    current_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)


class ShelterCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=140)
    address: str = Field(min_length=3, max_length=240)
    district: str = Field(min_length=2, max_length=100)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    total_capacity: int = Field(ge=1, le=100000)
    current_occupancy: int = Field(default=0, ge=0, le=100000)
    contact_person: str = Field(min_length=2, max_length=100)
    contact_phone: str = Field(min_length=5, max_length=32)
    operational_status: Literal["operational", "near_capacity", "full", "temporarily_closed"] = "operational"
    facilities: List[str] = Field(default_factory=list)


class ShelterUpdateRequest(BaseModel):
    current_occupancy: Optional[int] = Field(default=None, ge=0, le=100000)
    total_capacity: Optional[int] = Field(default=None, ge=1, le=100000)
    operational_status: Optional[Literal["operational", "near_capacity", "full", "temporarily_closed"]] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None


class ResourceCreateRequest(BaseModel):
    resource_type: Literal["food", "water", "medicines", "first_aid", "blankets", "clothing", "other"]
    item_name: str = Field(min_length=2, max_length=120)
    unit: str = Field(min_length=1, max_length=40)
    quantity: float = Field(ge=0)
    min_threshold: float = Field(ge=0)
    daily_consumption_estimate: Optional[float] = Field(default=None, ge=0)


class ResourceTransactionRequest(BaseModel):
    transaction_type: Literal["incoming", "distributed", "adjustment"]
    quantity: float = Field(gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class DemoSimulateIncidentRequest(BaseModel):
    scenario: Optional[Literal["flood_rooftop", "medical_boat", "duplicate_embankment", "landslide_road"]] = "flood_rooftop"
