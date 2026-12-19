# BLANKET RUN | Step 5 routing evidence

**One approved live journey succeeded in Step 5A. Persistent road routing
and map overlays remain disabled.** Step 5B used synthetic responses and
local databases only. No additional routes, map tiles or AWS infrastructure
were requested.

## Step 5A | Previously measured live request

The one-shot smoke command validated the synthetic records and used the
Sydney Amazon Location Routes v2 endpoint. It evaluated an immediate car
journey for 15 blankets from volunteer V022 through collection centre C005
to shelter S005. The centre was a stop. The request specified fastest route,
simple geometry, leg summaries and zero alternatives. The script bypassed
the allocation workflow, local cache and databases.

| Check | Recorded result |
|---|---|
| Operation | CalculateRoutes, HTTP 200, Core |
| Attempts | One outbound request, zero retries, no simulated fallback |
| Structure | Two ordered vehicle legs, 358 points after joining the shared stop, no reported warnings |
| Response validation | Both shared Pydantic Route and OpenAPI Route checks passed |
| Transport interval | 2,073.47 ms |
| Timed SDK routing operation | 2,100.46 ms |
| End-to-end smoke command including identity check | 4,100.42 ms |
| Data integrity | Before and after fingerprints matched for SQLite and all 1,286 records across 17 development tables |
| Estimated request cost | USD 0.0005 before credits and taxes at the [Sydney Core rate](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonLocationService/current/ap-southeast-2/index.json) |

Timings measure overlapping intervals of the same single execution. They
are neither a latency distribution nor evidence of actual driving time.
The original one-shot result reported the summed road distance and travel
estimate. This durable report deliberately omits reusable route content,
including coordinates, distances, durations and geometry, pending provider
clearance. It also omits the raw response, account and request identifiers,
credentials, tokens and headers. The original smoke authorization is spent.

## Step 5B | Offline verification on 20 December 2026

The final Python runs blocked external sockets for the backend and emulator
suites. Stubbed SDK transports intercepted Routes and Maps requests. The
DynamoDB Local JVM used loopback, in-memory tables and disabled telemetry.
Contract regeneration ran in a temporary copy to protect shared files.

| Suite | Executions passed | Measured time |
|---|---:|---:|
| Backend regression, SQLite, HTTP, mocked providers and SDK interception | 130 | 36.987 s |
| DynamoDB Local, including conditional transactions and physical deletion | 39 | 37.013 s |
| Shared schema, examples, negative cases and generator reproducibility | 6 | 2.166 s |
| **Total** | **175** | |

No failed or skipped tests. Some business scenarios intentionally run against
both storage engines. Timings are local unittest timings and suites ran
concurrently. Additional checks outside that count verified all nine fixture
files in check-only mode, the unchanged local SQLite fingerprint, eight
JavaScript assertions on the [rendering example](aws/ROUTING.md#rendering-a-scoped-response)
and the cleanup CLI. The CLI removed one expired synthetic row, retained
one current row, removed zero on repetition and rejected a missing path.

### What the tests establish

- The application guard blocked the installed Routes SDK before transport.
  A separate intercepted Maps v2 request produced the expected Sydney
  Standard style URL. The JavaScript example checked longitude-first
  ordering, planned arrival, unavailable geometry, expired results, invalid
  coordinates, simulation and the approval gate.
- A controlled clock advanced through a preview, approval, pickup, emergency,
  verified handover and receipt. The first estimate disappeared at 24 hours
  before cleanup. The replacement remained usable until its own cutoff.
  Retries reused the same delivery and never recreated expired payloads.
- For 100 starting blankets and a 30-blanket request, the custody transition
  retained 70 available, zero reserved and 30 in transit. Receipt left 70
  available, zero reserved, zero in transit and 30 confirmed delivered.
  Both storage engines rolled back injected route-write failures during
  handover. Retrying with the same key and code then succeeded once.
- Operational records, audit events and replay rows excluded the synthetic
  provider metrics. A restored SQLite backup preserved the original hold
  without the route. Legacy inline results were withheld and the logical
  backup refused them. Physical cleanup left no expired test payloads.
- A single worker coalesced concurrent cache misses. Request attempts,
  candidate checks, retry limits, deadlines and a rolling per-worker quota
  were exercised. The selection heuristic offers no global optimum.

### Limits on deployment

[Amazon Location attribution](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html)
and [AWS Service Terms section 82](https://aws.amazon.com/service-terms/) apply.
The v2 response identifies no underlying supplier. The SDK and documented
MapLibre integration establish technical request compatibility only. The
actual map sources, attribution display, storage permission, allowed use,
live deletion schedule, alarm handling and fleet-wide spend controls still
require verification. No GPS trace, browser map rendering, live dispatch,
live route-storage transaction or cloud purge was tested in Step 5B.

See the [operations and frontend guide](aws/ROUTING.md) for the approval
gates and proposed infrastructure. Use the [backend test commands](README.md#tests)
and `python -m backend.scripts.export_fixtures --check` from the repository
root with the backend virtual environment. Do not repeat the paid request.

## Backend file inventory

The working tree combines the existing Step 5 adapter and smoke-test work
with Step 5B. All paths below are relative to `backend/`.

| Area | Files |
|---|---|
| Routing, candidate selection and safe defaults | `app/routing.py`, `app/matching.py`, `app/recovery.py`, `app/config.py`, `app/factory.py`, `blanket-run.env.example` |
| Retention and operational records | `app/route_retention.py`, `app/sqlite_repository.py`, `app/dynamo_repository.py`, `app/records.py`, `app/reservations.py`, `app/lifecycle.py`, `app/jobs.py`, `.gitignore` |
| Commands | `scripts/purge_routes.py`, `scripts/export_fixtures.py`, `scripts/routing_smoke.py` |
| Offline validation | `tests/retention_cases.py`, `tests/test_route_retention.py`, `tests/test_location.py`, `tests/dynamodb_local.py` |
| Guides and evidence | `README.md`, `DEPLOYMENT.md`, `READINESS.md`, `aws/ROUTING.md`, `STEP_5_EVIDENCE.md` |
