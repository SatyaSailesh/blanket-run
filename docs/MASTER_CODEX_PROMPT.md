# BLANKET RUN — MASTER CODEX PROMPT (give to both developers)
You are building BLANKET RUN, an AWS winter hackathon prototype for intelligent blanket distribution and emergency relief. Build real working business logic, not a static dashboard. Read AGENTS.md and every shared docs file, especially ORIGINAL_SPECIFICATION.txt (all 17 sections), PROJECT_SPEC.md and openapi.yaml. Follow the frozen contract and repository ownership. Inspect existing files first; never overwrite teammates' work. Do not provision AWS resources or incur charges without explicit approval. Work in small phases and report tested results honestly.

## Objective and entire workflow
Connect donors, collection centres, shelters (old-age homes, orphanages, homeless shelters), volunteers and NGO administrators. A donor registers blankets; centre staff verify and increase stock; shelter submits age-group population and unmet requirements; fetch weather and calculate transparent priority; generate multi-centre allocation with feasible road routes and vehicle capacity; admin approves; atomically reserve centre stock, shelter demand and volunteer; volunteer accepts, travels to pickup; centre confirms pickup; track in-transit movement; recover from emergencies; shelter verifies received quantity via one-time code; update actual stock, commitments, dashboard, audit history. Do not conflate centre with shelter. The original brief is preserved, with final decisions below overriding contradictions.

## Technology and shared interfaces
React + TypeScript + Tailwind + existing Vite project; Python FastAPI/Pydantic/Boto3; DynamoDB; Amazon Location Service; Open-Meteo weather; Cognito; AWS Lambda/API Gateway; Amplify; optional EventBridge/SNS/S3/CloudWatch integration. Local adapters for tests; exact origins for CORS and shared API base /api/v1. Use docs/openapi.yaml and generated Pydantic/TS types. All mutations use idempotency key and documented errors. Backend owns business logic and role permissions; frontend never treats mock or client-side validation as database truth.

## Complete functional requirements
- Centre details, address, map position, contact, physical/available/reserved inventory, donation/distribution history, operating status. Only verified donations enter stock. Validate pickup against reservation.
- Shelter details, contact, coordinates, existing usable blankets, population bins 0–7, 8–59, 60–69, 70–79, 80–89, 90+, counts sum to total; required, outstanding and committed quantities. Explainable prioritization from weather, vulnerability, shortage, urgency and waiting time. Do not use average age or distance as the humanitarian ranking.
- Volunteer details, availability, vehicle type, capacity, location, approval, assignment and status. Registration with private dummy ID/license references; admin review; use actual documents only with separately approved private flow. One active task per volunteer.
- Register centres and shelters (approval before eligibility). Donor create/centre verify. Allocation preview/approval, split requests, route display, live status polling, emergency reassignment and handover, recipient confirmation, impact dashboard.
- UI: home dashboard, live map, collection centres, shelters, volunteers, donations, intelligent allocation centre, delivery tracking, become a volunteer, register shelter, add centre, admin pages, login. Responsive original green/yellow illustrations, truck animates along road geometry with ETA and quantity; clearly label simulated progress vs actual GPS. Loading, empty, error, conflict and stale states.
- Dataset: deterministic Python generator, 20 centres, 50 shelters, 100 volunteers, 5,000 initial available blankets, 500 donations, 200 associated population/need records, 100 historical deliveries, 20 emergency cases. Fictional contacts and dummy documents, real locality coordinates; reconcile historical inventory. Generate and seed one shared dataset; frontend consumes APIs. No ML training dataset needed.

## Mandatory extra problems and solutions (all 12 from team review)
| Problem | Solution | Acceptance criterion |
|---|---|---|
| One centre cannot fulfill request | Multi-centre allocation and partial fulfillment | 200 required; 100+70+30 across centres makes 200; no negative stock |
| Limited vehicle capacity | Capacity-aware assignment | 50-capacity car never assigned 150; split tasks or choose feasible van |
| Multiple requests same shelter | Atomically validate outstanding demand across requests | Requirement 100, existing 20, committed 50: maximum new allocation 30 even under concurrency |
| Inventory deducted twice | Physical/reserved/available accounting | 100 initial, reserve 30 -> available 70/reserved 30/physical 100; pickup -> physical 70/reserved 0/transit 30; delivery does not deduct again |
| Fake delivery completion | Server-validated short-lived single-use OTP/QR and recipient authorization | Wrong/expired/replayed code rejected; duplicate completion never increments stock |
| Remote shelters repeatedly ignored | Waiting-time scoring and transparent fairness | Other factors equal, older request ranks higher; distance not part of need score |
| Weather/routing API failure | Bounded retry, caching, timestamps, stale/unavailable label, safe manual review | Timeout never invents a live route/weather; no indefinite retry |
| Volunteer rejects assignment | Acceptance timeout, cancellation and atomic reassignment | Release pre-pickup reservation safely or transfer it; no duplicate stock or volunteer assignment |
| Sensitive volunteer documents | Private storage, access checks, no real PII in demo | Unauthorized user cannot retrieve private documents; no public S3 objects |
| No baseline comparison | Repeatable automated benchmarking | Same seed/constraints for baseline and improved system; output measured priority fulfillment/travel metrics |
| Excessive routing calls | Geographical candidate prefilter + road route cache | Route only feasible shortlisted combinations; cache hit avoids API call, expand search if needed |
| False emergency requests | Authorized report, admin verification, auditable state and handover | Unassigned actor rejected; show event/actor/time/reason and require safe confirmed handover after pickup |

Additional requirements: atomically prevent 2 volunteers reserving 30 each from stock 50 (only one can succeed); handle alternative centre; track physical custody when already picked up and backup capacity; dynamic redirection only when authorized with demand transferred transactionally; hold pending if no stock/volunteer/valid route. Weather forecasts trigger reviewed early alerts. No random auto-completion or invented metrics. Use exact delivery states and schemas in shared contract; for features lacking an endpoint, propose a shared contract change before implementation, do not invent a private frontend API.

## Work sequence and definition of done
1. Inspect repo and verify branch. Read docs and run shared contract suite. Report gaps.
2. Build core CRUD plus first integrated dashboard and list pages. Backend exposes Swagger; frontend uses conforming mock responses behind one API client then switches via env.
3. Implement priority, multi-centre/capacity-aware matching, route provider adapter, actual atomic reservations; test conflicts across stock, request, shelter and volunteer.
4. Implement verified delivery, cancellation, expiry, emergency reassignment, weather fallback, map/analytics UI; add authorization and audit. Prioritize reliable end-to-end workflow over extras.
5. Benchmark, run contract/functional/UI tests, merge safely. AWS teammate prepares infra only after explicit approval; no keys in source. Provide actual test logs, pending items, launch commands and demo instructions.
Stop at each phase boundary and report files changed, tests run, results, unresolved risks and exact next step. Do not claim production readiness, AWS validation or real NGO data without evidence.
