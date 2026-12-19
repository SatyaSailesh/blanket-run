// Generated contract metadata
export const operations = {
  "health": {
    "method": "GET",
    "path": "/api/v1/health"
  },
  "dashboard": {
    "method": "GET",
    "path": "/api/v1/dashboard"
  },
  "listCentres": {
    "method": "GET",
    "path": "/api/v1/centres"
  },
  "createCentre": {
    "method": "POST",
    "path": "/api/v1/centres"
  },
  "listShelters": {
    "method": "GET",
    "path": "/api/v1/shelters"
  },
  "createShelter": {
    "method": "POST",
    "path": "/api/v1/shelters"
  },
  "listVolunteers": {
    "method": "GET",
    "path": "/api/v1/volunteers"
  },
  "applyVolunteer": {
    "method": "POST",
    "path": "/api/v1/volunteers/apply"
  },
  "listApplications": {
    "method": "GET",
    "path": "/api/v1/volunteer-applications"
  },
  "reviewApplication": {
    "method": "POST",
    "path": "/api/v1/volunteer-applications/{id}/review"
  },
  "updateAvailability": {
    "method": "POST",
    "path": "/api/v1/volunteers/{id}/availability"
  },
  "listDonations": {
    "method": "GET",
    "path": "/api/v1/donations"
  },
  "createDonation": {
    "method": "POST",
    "path": "/api/v1/donations"
  },
  "verifyDonation": {
    "method": "POST",
    "path": "/api/v1/donations/{id}/verify"
  },
  "listRequests": {
    "method": "GET",
    "path": "/api/v1/requests"
  },
  "createRequest": {
    "method": "POST",
    "path": "/api/v1/requests"
  },
  "listPriorities": {
    "method": "GET",
    "path": "/api/v1/priorities"
  },
  "planAllocation": {
    "method": "POST",
    "path": "/api/v1/allocations"
  },
  "approveAllocation": {
    "method": "POST",
    "path": "/api/v1/allocations/approve"
  },
  "listDeliveries": {
    "method": "GET",
    "path": "/api/v1/deliveries"
  },
  "getDelivery": {
    "method": "GET",
    "path": "/api/v1/deliveries/{id}"
  },
  "claimDelivery": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/claim"
  },
  "startPickupJourney": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/start"
  },
  "confirmPickup": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/pickup"
  },
  "updateLocation": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/location"
  },
  "completeDelivery": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/complete"
  },
  "reportEmergency": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/emergency"
  },
  "confirmHandover": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/handover"
  },
  "cancelDelivery": {
    "method": "POST",
    "path": "/api/v1/deliveries/{id}/cancel"
  },
  "getMap": {
    "method": "GET",
    "path": "/api/v1/map"
  },
  "analytics": {
    "method": "GET",
    "path": "/api/v1/analytics"
  }
} as const;
