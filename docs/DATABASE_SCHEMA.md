# DynamoDB logical schema and access patterns
Use separate tables for clarity at this scale, names prefixed with environment. PKs string; timestamps UTC ISO-8601; quantities integral nonnegative. GSI results may be stale: never use them as concurrency authority. No implicit foreign keys.
| Table | PK | Attributes / indexes |
|---|---|---|
| Users | user_id | Cognito sub, role, scoped entity ID, approval |
| Centres | centre_id | location, status, physical_stock, available_blankets, reserved_blankets, version; status GSI |
| Shelters | shelter_id | population bins, existing_blankets, required_blankets, committed_blankets, version, approved status |
| Volunteers | volunteer_id | capacity_blankets, location, status, active_delivery_id, version; availability GSI |
| Applications | application_id | owner, details, document refs (private), status |
| Donations | donation_id | donor/centre ID, quantity, status, accepted quantity; centre/date GSI |
| Requests | request_id | shelter_id, requested_quantity, committed_quantity, delivered_quantity, status, priority, created_at, version; shelter/status GSI |
| Plans | plan_id | candidates, request, expiry, algorithm version |
| Reservations | reservation_id | centre/request/delivery/volunteer IDs, qty, state, expiry; expiry/status GSI |
| Deliveries | delivery_id | reservation ID, origin, destination, quantity, route, assigned volunteer, physical custodian, state, version, last location; volunteer/status GSI, shelter/date GSI |
| AuditEvents | event_id | entity ID, actor, before/after quantities, event type, UTC; entity/time GSI |
| Idempotency | key | principal + operation + key, request hash, committed response, expiry |
| WeatherCache | location_key | source, values, observed_at, stale |
| UniqueContacts | key | normalized contact keyed by value; owner ID |
| VerificationCodes | delivery_id | hashed code, expiry, attempts, used flag; never return in list APIs |
## Transaction rules
- Centre invariant physical_stock = available_blankets + reserved_blankets. Global conservation includes stock physical at centres + in transit + delivered (plus audited loss/return adjustments). Reserve: available -= q, reserved += q. Pickup: reserved -= q, physical -= q; q enters in-transit. Delivery: actual confirmed received adds shelter stock and reduces incoming commitment. Partial receipt discrepancy remains in custody/recovery until reconciled; do not silently drop blankets. No second deduction of centre stock.
- Outstanding shelter demand = max(0, required_blankets - existing_blankets - committed_blankets). Also constrain request quantity minus committed minus delivered; serialize through same Shelter row even across different requests.
- Approve each delivery atomically: conditional update Centre (active, stock >= q), Shelter (approved, sufficient uncommitted demand by version/derived counter), Request (open, remaining >= q), Volunteer (approved, available, no active task), put Reservation and Delivery with unique IDs, Audit and Idempotency record. Use version CAS for derived quantities. Read authoritative records consistently, retry bounded fresh plans on conflict. Approval may return only committed deliveries and remaining demand; not pretend whole plan is one transaction. Per-child idempotency and durable plan progress prevent repeat partial execution.
- Claim is acceptance of an existing reservation by its assigned volunteer, not another quantity decrement. Check state, identity and expiry. Pickup validates state/reservation/custody, cancel/expiry validates not picked up; release available/reserved + shelter/request commitment + volunteer assignment together. Do not rely on DynamoDB TTL for timely reservation release; scheduled scan/index on expiry with conditional transaction; TTL only for old audit-compatible transient records.
- After pickup, emergency handover changes physical custodian only after confirmed safe transfer; no new reservation, and old/new volunteer status updated atomically. Before pickup, transfer existing reservation/assignment with conditions. Delivery confirmation uses one-time code and expected state, recorded exactly once.
- Idempotency keyed by actor/operation/key; same payload returns original outcome, different payload returns 409. Atomic writes include durable dedupe; multi-task approval use deterministic child keys and resumable aggregate progress. Avoid transaction conditions on the same item twice: combine checks in Update condition. Store integer counters, not float stock. Unique contacts via conditional insert, synthetic contacts not real numbers.
