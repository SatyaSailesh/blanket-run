# Workflow and API integration
Donation create (pending) → physical verify (once) → centre available stock. Shelter request → priority → preview plan (no mutation) → approve commits reservation + volunteer + request commitment. Claim accepts assignment (no inventory decrement); start journey; verified pickup; location updates; confirmed delivery.
| From | Action | To | Guard |
|---|---|---|---|
| pending_acceptance | claim | reserved | assigned volunteer, reservation valid |
| reserved | start | en_route_pickup | assigned volunteer |
| en_route_pickup | pickup | in_transit | centre verifies exact reserved quantity |
| pending_acceptance/reserved/en_route_pickup | cancel/expire | cancelled/expired | no physical pickup, release counters atomically |
| in_transit | emergency | handover_pending | preserve physical custody |
| handover_pending | handover | in_transit | safe verified transfer, backup capacity/availability |
| in_transit | complete | delivered | authorized shelter/Admin receipt code + exact quantity for MVP |
| any pre-pickup active | emergency | pending_acceptance or cancelled | reassign or release/replan, no extra stock decrement |
Partial receipt: MVP reject completion with 409 and send to admin reconciliation; add audited discrepancy endpoint before enabling partial delivery. Post-pickup cancellation rejected; safety recovery required. Shelter changes or alternate destinations: no silent reroute until transactionally reassigning demand; extension planned.
## Wire conventions
GET returns documented object/array (no wrapper); POST 200 returns documented object. Every POST includes Idempotency-Key unique per intended mutation; on a retry reuse same key. Auth Bearer JWT except /health. 400 invalid action, 401 missing/invalid identity, 403 role/ownership forbidden, 404 missing entity, 409 inventory/state/demand/idempotency conflict, 422 invalid schema/business validation, 503 external dependency failure. Error shape {code,message,request_id}; FastAPI override default validation handler. Date-time UTC ISO string; coordinate object latitude/longitude. Canonical British spelling centre_id, snake_case. No camelCase on wire.
## Role scoping and demo
Admin sees all, centre sees own stock/donations/tasks, shelter sees own requests/tasks, volunteer sees own assignments, donor sees own donations. Restrict location/contact and identity documents. Lists and map are admin or scoped as contract; authorized user gets only necessary fields. Auth provider integration and production access controls are implementation tasks. Mock JSON files are independent representative examples, not a stateful API or complete seed. Frontend tests must not claim operational data based on them.
