// Generated. Edit scripts/build_blanket_contract.py, not this file.
export interface Coordinate {
  latitude: number;
  longitude: number;
}

export interface Population {
  children_0_7: number;
  residents_8_59: number;
  elderly_60_69: number;
  elderly_70_79: number;
  elderly_80_89: number;
  elderly_90_plus: number;
  total: number;
}

export interface CentreCreate {
  name: string;
  contact_name: string;
  contact_number: string;
  address: string;
  location: Coordinate;
  initial_stock: number;
}

export interface Centre {
  centre_id: string;
  name: string;
  contact_name: string;
  contact_number: string;
  address: string;
  location: Coordinate;
  physical_stock: number;
  available_blankets: number;
  reserved_blankets: number;
  status: "active" | "inactive";
}

export interface Weather {
  temperature_c: number;
  apparent_temperature_c: number;
  forecast_min_c: number;
  observed_at: string;
  source: "live" | "cached" | "simulated" | "unavailable";
  stale: boolean;
}

export interface ShelterCreate {
  name: string;
  contact_name: string;
  contact_number: string;
  address: string;
  location: Coordinate;
  population: Population;
  existing_blankets: number;
  required_blankets: number;
}

export interface Priority {
  score: number;
  level: "high" | "medium" | "low";
  weather: number;
  vulnerability: number;
  shortage: number;
  urgency: number;
  waiting: number;
  explanation: string;
  algorithm_version: string;
}

export interface Shelter {
  shelter_id: string;
  name: string;
  contact_name: string;
  contact_number: string;
  address: string;
  location: Coordinate;
  population: Population;
  existing_blankets: number;
  required_blankets: number;
  committed_blankets: number;
  unallocated_demand: number;
  weather: Weather;
  priority: Priority;
  status: "pending_verification" | "active" | "inactive";
}

export interface VolunteerApply {
  name: string;
  contact_number: string;
  email: string;
  address: string;
  location: Coordinate;
  vehicle_type: "bike" | "car" | "van" | "truck" | "none";
  capacity_blankets: number;
  available: boolean;
  verification_document_id: string;
  license_document_id: string;
}

export interface Volunteer {
  volunteer_id: string;
  name: string;
  contact_number: string;
  location: Coordinate;
  vehicle_type: "bike" | "car" | "van" | "truck" | "none";
  capacity_blankets: number;
  status: "available" | "assigned" | "unavailable";
  active_delivery_id: string;
  verification_status: "pending_verification" | "approved" | "rejected";
}

export interface Application {
  application_id: string;
  status: "pending_verification" | "approved" | "rejected";
}

export interface Approval {
  approved: boolean;
  reason: string;
}

export interface Availability {
  available: boolean;
  location: Coordinate;
}

export interface DonationCreate {
  centre_id: string;
  donor_name: string;
  quantity: number;
}

export interface Donation {
  donation_id: string;
  centre_id: string;
  donor_name: string;
  quantity: number;
  status: "pending" | "verified" | "rejected";
  created_at: string;
}

export interface DonationVerify {
  accepted_quantity: number;
}

export interface RequestCreate {
  shelter_id: string;
  requested_quantity: number;
  urgency: "low" | "medium" | "high";
  reason: string;
}

export interface ShelterRequest {
  request_id: string;
  shelter_id: string;
  requested_quantity: number;
  committed_quantity: number;
  delivered_quantity: number;
  remaining_quantity: number;
  priority: Priority;
  status: "pending_allocation" | "partially_allocated" | "allocated" | "fulfilled" | "cancelled";
  created_at: string;
}

export interface AllocationInput {
  request_id: string;
}

export interface Route {
  distance_km: number;
  duration_minutes: number;
  geometry: Array<Coordinate>;
  source: "amazon_location" | "cached" | "simulated";
  calculated_at: string;
}

export interface AllocationCandidate {
  centre_id: string;
  volunteer_id: string;
  shelter_id: string;
  quantity: number;
  route: Route;
}

export interface AllocationPlan {
  plan_id: string;
  request_id: string;
  candidates: Array<AllocationCandidate>;
  unallocated_quantity: number;
  expires_at: string;
}

export interface AllocationApprove {
  plan_id: string;
}

export interface Delivery {
  delivery_id: string;
  request_id: string;
  centre_id: string;
  shelter_id: string;
  volunteer_id: string;
  quantity: number;
  received_quantity: number;
  status: "pending_acceptance" | "reserved" | "en_route_pickup" | "in_transit" | "handover_pending" | "delivered" | "cancelled" | "expired";
  route: Route;
  position: Coordinate;
  tracking_mode: "simulated" | "gps";
  reservation_expires_at: string;
  updated_at: string;
}

export interface AllocationResult {
  deliveries: Array<Delivery>;
  unallocated_quantity: number;
}

export interface Pickup {
  quantity: number;
}

export interface Completion {
  received_quantity: number;
  confirmation_code: string;
}

export interface Emergency {
  reason: "vehicle_breakdown" | "road_blockage" | "unavailable" | "other";
  position: Coordinate;
  note: string;
}

export interface Handover {
  backup_volunteer_id: string;
  quantity: number;
  confirmation_code: string;
}

export interface LocationUpdate {
  position: Coordinate;
  tracking_mode: "simulated" | "gps";
}

export interface Cancel {
  reason: string;
}

export interface Dashboard {
  centres: number;
  shelters: number;
  volunteers: number;
  available_blankets: number;
  reserved_blankets: number;
  in_transit_blankets: number;
  delivered_blankets: number;
  pending_requests: number;
  active_deliveries: number;
  emergency_requests: number;
  unmet_demand: number;
  data_mode: "synthetic" | "operational";
}

export interface Analytics {
  demand_fulfilment_percent: number;
  critical_fulfilment_percent: number;
  blocked_conflicts: number;
  confirmed_deliveries: number;
  total_distance_km: number;
  data_mode: "synthetic" | "operational";
}

export interface MapData {
  centres: Array<Centre>;
  shelters: Array<Shelter>;
  volunteers: Array<Volunteer>;
  deliveries: Array<Delivery>;
}

export interface Health {
  status: "ok";
  contract_version: string;
}

export interface Error {
  code: string;
  message: string;
  request_id: string;
}

export interface Operations {
  health: { request: null; response: Health };
  dashboard: { request: null; response: Dashboard };
  listCentres: { request: null; response: Centre[] };
  createCentre: { request: CentreCreate; response: Centre };
  listShelters: { request: null; response: Shelter[] };
  createShelter: { request: ShelterCreate; response: Shelter };
  listVolunteers: { request: null; response: Volunteer[] };
  applyVolunteer: { request: VolunteerApply; response: Application };
  listApplications: { request: null; response: Application[] };
  reviewApplication: { request: Approval; response: Application };
  updateAvailability: { request: Availability; response: Volunteer };
  listDonations: { request: null; response: Donation[] };
  createDonation: { request: DonationCreate; response: Donation };
  verifyDonation: { request: DonationVerify; response: Donation };
  listRequests: { request: null; response: ShelterRequest[] };
  createRequest: { request: RequestCreate; response: ShelterRequest };
  listPriorities: { request: null; response: Shelter[] };
  planAllocation: { request: AllocationInput; response: AllocationPlan };
  approveAllocation: { request: AllocationApprove; response: AllocationResult };
  listDeliveries: { request: null; response: Delivery[] };
  getDelivery: { request: null; response: Delivery };
  claimDelivery: { request: null; response: Delivery };
  startPickupJourney: { request: null; response: Delivery };
  confirmPickup: { request: Pickup; response: Delivery };
  updateLocation: { request: LocationUpdate; response: Delivery };
  completeDelivery: { request: Completion; response: Delivery };
  reportEmergency: { request: Emergency; response: Delivery };
  confirmHandover: { request: Handover; response: Delivery };
  cancelDelivery: { request: Cancel; response: Delivery };
  getMap: { request: null; response: MapData };
  analytics: { request: null; response: Analytics };
}
