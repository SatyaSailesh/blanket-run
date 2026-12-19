"""Generated. Edit scripts/build_blanket_contract.py, not this file."""
from typing import Literal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Coordinate(ContractModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class Population(ContractModel):
    children_0_7: int = Field(ge=0)
    residents_8_59: int = Field(ge=0)
    elderly_60_69: int = Field(ge=0)
    elderly_70_79: int = Field(ge=0)
    elderly_80_89: int = Field(ge=0)
    elderly_90_plus: int = Field(ge=0)
    total: int = Field(ge=0)

class CentreCreate(ContractModel):
    name: str
    contact_name: str
    contact_number: str
    address: str
    location: Coordinate
    initial_stock: int = Field(ge=0)

class Centre(ContractModel):
    centre_id: str = Field(min_length=1, max_length=80)
    name: str
    contact_name: str
    contact_number: str
    address: str
    location: Coordinate
    physical_stock: int = Field(ge=0)
    available_blankets: int = Field(ge=0)
    reserved_blankets: int = Field(ge=0)
    status: Literal['active', 'inactive']

class Weather(ContractModel):
    temperature_c: float
    apparent_temperature_c: float
    forecast_min_c: float
    observed_at: datetime
    source: Literal['live', 'cached', 'simulated', 'unavailable']
    stale: bool

class ShelterCreate(ContractModel):
    name: str
    contact_name: str
    contact_number: str
    address: str
    location: Coordinate
    population: Population
    existing_blankets: int = Field(ge=0)
    required_blankets: int = Field(ge=0)

class Priority(ContractModel):
    score: float = Field(ge=0, le=100)
    level: Literal['high', 'medium', 'low']
    weather: float = Field(ge=0, le=100)
    vulnerability: float = Field(ge=0, le=100)
    shortage: float = Field(ge=0, le=100)
    urgency: float = Field(ge=0, le=100)
    waiting: float = Field(ge=0, le=100)
    explanation: str
    algorithm_version: str

class Shelter(ContractModel):
    shelter_id: str = Field(min_length=1, max_length=80)
    name: str
    contact_name: str
    contact_number: str
    address: str
    location: Coordinate
    population: Population
    existing_blankets: int = Field(ge=0)
    required_blankets: int = Field(ge=0)
    committed_blankets: int = Field(ge=0)
    unallocated_demand: int = Field(ge=0)
    weather: Weather
    priority: Priority
    status: Literal['pending_verification', 'active', 'inactive']

class VolunteerApply(ContractModel):
    name: str
    contact_number: str
    email: str
    address: str
    location: Coordinate
    vehicle_type: Literal['bike', 'car', 'van', 'truck', 'none']
    capacity_blankets: int = Field(ge=0)
    available: bool
    verification_document_id: str
    license_document_id: str

class Volunteer(ContractModel):
    volunteer_id: str = Field(min_length=1, max_length=80)
    name: str
    contact_number: str
    location: Coordinate
    vehicle_type: Literal['bike', 'car', 'van', 'truck', 'none']
    capacity_blankets: int = Field(ge=0)
    status: Literal['available', 'assigned', 'unavailable']
    active_delivery_id: str
    verification_status: Literal['pending_verification', 'approved', 'rejected']

class Application(ContractModel):
    application_id: str = Field(min_length=1, max_length=80)
    status: Literal['pending_verification', 'approved', 'rejected']

class Approval(ContractModel):
    approved: bool
    reason: str

class Availability(ContractModel):
    available: bool
    location: Coordinate

class DonationCreate(ContractModel):
    centre_id: str = Field(min_length=1, max_length=80)
    donor_name: str
    quantity: int = Field(ge=1)

class Donation(ContractModel):
    donation_id: str = Field(min_length=1, max_length=80)
    centre_id: str = Field(min_length=1, max_length=80)
    donor_name: str
    quantity: int = Field(ge=1)
    status: Literal['pending', 'verified', 'rejected']
    created_at: datetime

class DonationVerify(ContractModel):
    accepted_quantity: int = Field(ge=0)

class RequestCreate(ContractModel):
    shelter_id: str = Field(min_length=1, max_length=80)
    requested_quantity: int = Field(ge=1)
    urgency: Literal['low', 'medium', 'high']
    reason: str

class ShelterRequest(ContractModel):
    request_id: str = Field(min_length=1, max_length=80)
    shelter_id: str = Field(min_length=1, max_length=80)
    requested_quantity: int = Field(ge=1)
    committed_quantity: int = Field(ge=0)
    delivered_quantity: int = Field(ge=0)
    remaining_quantity: int = Field(ge=0)
    priority: Priority
    status: Literal['pending_allocation', 'partially_allocated', 'allocated', 'fulfilled', 'cancelled']
    created_at: datetime

class AllocationInput(ContractModel):
    request_id: str = Field(min_length=1, max_length=80)

class Route(ContractModel):
    distance_km: float = Field(ge=0)
    duration_minutes: float = Field(ge=0)
    geometry: list[Coordinate]
    source: Literal['amazon_location', 'cached', 'simulated']
    calculated_at: datetime

class AllocationCandidate(ContractModel):
    centre_id: str = Field(min_length=1, max_length=80)
    volunteer_id: str = Field(min_length=1, max_length=80)
    shelter_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1)
    route: Route

class AllocationPlan(ContractModel):
    plan_id: str = Field(min_length=1, max_length=80)
    request_id: str = Field(min_length=1, max_length=80)
    candidates: list[AllocationCandidate]
    unallocated_quantity: int = Field(ge=0)
    expires_at: datetime

class AllocationApprove(ContractModel):
    plan_id: str = Field(min_length=1, max_length=80)

class Delivery(ContractModel):
    delivery_id: str = Field(min_length=1, max_length=80)
    request_id: str = Field(min_length=1, max_length=80)
    centre_id: str = Field(min_length=1, max_length=80)
    shelter_id: str = Field(min_length=1, max_length=80)
    volunteer_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1)
    received_quantity: int = Field(ge=0)
    status: Literal['pending_acceptance', 'reserved', 'en_route_pickup', 'in_transit', 'handover_pending', 'delivered', 'cancelled', 'expired']
    route: Route
    position: Coordinate
    tracking_mode: Literal['simulated', 'gps']
    reservation_expires_at: datetime
    updated_at: datetime

class AllocationResult(ContractModel):
    deliveries: list[Delivery]
    unallocated_quantity: int = Field(ge=0)

class Pickup(ContractModel):
    quantity: int = Field(ge=1)

class Completion(ContractModel):
    received_quantity: int = Field(ge=0)
    confirmation_code: str = Field(min_length=1)

class Emergency(ContractModel):
    reason: Literal['vehicle_breakdown', 'road_blockage', 'unavailable', 'other']
    position: Coordinate
    note: str

class Handover(ContractModel):
    backup_volunteer_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1)
    confirmation_code: str

class LocationUpdate(ContractModel):
    position: Coordinate
    tracking_mode: Literal['simulated', 'gps']

class Cancel(ContractModel):
    reason: str

class Dashboard(ContractModel):
    centres: int = Field(ge=0)
    shelters: int = Field(ge=0)
    volunteers: int = Field(ge=0)
    available_blankets: int = Field(ge=0)
    reserved_blankets: int = Field(ge=0)
    in_transit_blankets: int = Field(ge=0)
    delivered_blankets: int = Field(ge=0)
    pending_requests: int = Field(ge=0)
    active_deliveries: int = Field(ge=0)
    emergency_requests: int = Field(ge=0)
    unmet_demand: int = Field(ge=0)
    data_mode: Literal['synthetic', 'operational']

class Analytics(ContractModel):
    demand_fulfilment_percent: float = Field(ge=0, le=100)
    critical_fulfilment_percent: float = Field(ge=0, le=100)
    blocked_conflicts: int = Field(ge=0)
    confirmed_deliveries: int = Field(ge=0)
    total_distance_km: float = Field(ge=0)
    data_mode: Literal['synthetic', 'operational']

class MapData(ContractModel):
    centres: list[Centre]
    shelters: list[Shelter]
    volunteers: list[Volunteer]
    deliveries: list[Delivery]

class Health(ContractModel):
    status: Literal['ok']
    contract_version: str

class Error(ContractModel):
    code: str
    message: str
    request_id: str

