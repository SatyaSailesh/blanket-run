# API endpoints (generated)

Base path: /api/v1; 200 success; uniform Error body; all POST operations require Idempotency-Key.

| Method | Path | Operation | Input | Output | Roles |
|---|---|---|---|---|---|
| GET | `/health` | health | — | Health | public |
| GET | `/dashboard` | dashboard | — | Dashboard | authenticated |
| GET | `/centres` | listCentres | — | []Centre | authenticated |
| POST | `/centres` | createCentre | CentreCreate | Centre | admin |
| GET | `/shelters` | listShelters | — | []Shelter | authenticated |
| POST | `/shelters` | createShelter | ShelterCreate | Shelter | admin,shelter |
| GET | `/volunteers` | listVolunteers | — | []Volunteer | admin |
| POST | `/volunteers/apply` | applyVolunteer | VolunteerApply | Application | authenticated |
| GET | `/volunteer-applications` | listApplications | — | []Application | admin |
| POST | `/volunteer-applications/{id}/review` | reviewApplication | Approval | Application | admin |
| POST | `/volunteers/{id}/availability` | updateAvailability | Availability | Volunteer | admin,volunteer |
| GET | `/donations` | listDonations | — | []Donation | admin,centre,donor |
| POST | `/donations` | createDonation | DonationCreate | Donation | admin,donor,centre |
| POST | `/donations/{id}/verify` | verifyDonation | DonationVerify | Donation | admin,centre |
| GET | `/requests` | listRequests | — | []ShelterRequest | admin,shelter |
| POST | `/requests` | createRequest | RequestCreate | ShelterRequest | admin,shelter |
| GET | `/priorities` | listPriorities | — | []Shelter | admin,shelter |
| POST | `/allocations` | planAllocation | AllocationInput | AllocationPlan | admin |
| POST | `/allocations/approve` | approveAllocation | AllocationApprove | AllocationResult | admin |
| GET | `/deliveries` | listDeliveries | — | []Delivery | admin,volunteer,centre,shelter |
| GET | `/deliveries/{id}` | getDelivery | — | Delivery | admin,volunteer,centre,shelter |
| POST | `/deliveries/{id}/claim` | claimDelivery | — | Delivery | volunteer |
| POST | `/deliveries/{id}/start` | startPickupJourney | — | Delivery | volunteer |
| POST | `/deliveries/{id}/pickup` | confirmPickup | Pickup | Delivery | centre,admin |
| POST | `/deliveries/{id}/location` | updateLocation | LocationUpdate | Delivery | volunteer |
| POST | `/deliveries/{id}/complete` | completeDelivery | Completion | Delivery | shelter,admin |
| POST | `/deliveries/{id}/emergency` | reportEmergency | Emergency | Delivery | volunteer,admin |
| POST | `/deliveries/{id}/handover` | confirmHandover | Handover | Delivery | admin |
| POST | `/deliveries/{id}/cancel` | cancelDelivery | Cancel | Delivery | admin,volunteer |
| GET | `/map` | getMap | — | MapData | admin |
| GET | `/analytics` | analytics | — | Analytics | admin |
