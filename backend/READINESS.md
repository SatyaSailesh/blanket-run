# Phase 5A integration and readiness review

**Disposition — ready for team review and further isolated testing. Live
deployment and operational use remain blocked.** All data is synthetic.
The changes stay in the backend. See the [deployment runbook](DEPLOYMENT.md)
and [unapproved contract proposals](CONTRACT_PROPOSALS.md).

## Findings and checks

| Area | Change and evidence | Remaining exposure or decision |
| --- | --- | --- |
| Authentication | Lambda requires production mode and rejects a local signing secret. A fixed regional JWKS URL, RS256, issuer, access-token purpose, app client, scope and lifetime are checked. A consistent Users lookup controls role and entity approval. Tests sign with temporary local keys and mock discovery. | Verify hosted login, key rotation and account revocation in the approved pool. Do not use self-editable role attributes. |
| Recipient privacy | The development CLI formerly assumed an administrator and accepted output redirection. It now requires a hidden recipient JWT and attached terminal. Wrong owners and admins are rejected. Public schemas have no code field in responses. Tests check responses and persisted rows for plaintext. | Local token minting assumes a trusted machine. No production issuer, notification provider, delivery guarantee or approved public operation exists. Keep live dispatch disabled. |
| Authorization and idempotency | Scoped reads and POST checks cover the 31 v1 operations. Replay binds subject, operation, body, route and scope. DynamoDB now serializes simultaneous applications from one volunteer even with different contacts. Both stores passed a concurrent submission test. | Historical records and replay entries contain synthetic personal fields. Define retention, access reviews and revocation behavior before operational data. Never delete replay state while active plans can resume. |
| Consistency | Per-task transactions cover centre, shelter, request, driver, reservation, task, audit and retry state. Tests cover same-stock and same-driver contention, duplicate receipts, mid-transaction errors and the expiry boundary. | Approvals can have committed children after interruption. Retry using the same key. Dashboard and listings are advisory cross-table reads. |
| Performance | Reads select only necessary DynamoDB tables. Delivery detail uses a single item read. Weather refresh scans shelters only. Real route calls and retry time are bounded. | Active lists and the expiry scan still grow with history. Add indexed queries, agreed pagination and route-geometry sizing before scaling. Large multi-task responses can finish partially or fail closed. |
| Secrets, CORS and errors | Production requires explicit HTTPS origins. Response caching is disabled. Unhandled request exceptions return generic errors. Free-form cancellation text is excluded from audit projections. The package omits local configuration, SQLite and developer scripts. | Do not enable event logging, token logging, HTTP debug dumps or unsanitized tracing. Gateway-generated failures need edge validation. Free-text business fields should never contain credentials. |
| Data | Both stores share the validated seed mapping. The DynamoDB Local importer resumed after an injected interruption, verified identical replay and refused a changed stock row. | Require a quiescent dedicated prefix and review policies before any live import. No ongoing live reconciliation service is implied. |
| Routing and weather | Simulation is labelled. Step 5B blocks paid application sends. The Lambda configuration requires Amazon Location and disables automatic fallback. The weather job requires explicit enablement. | Complete [provider and retention review](aws/ROUTING.md), verify map layers and deploy isolated cleanup controls before activation. No GPS attestation or production alerts. |
| Accuracy | Impact uses confirmed receipts. The critical subset uses stored high priority. The benchmark separately scores open requests at a fixed time. | Historical unscored requests remain unclassified. Dashboard distance is a route estimate. It cannot reconstruct previously travelled handover legs. |

## Actual local test run

The pre-change run passed 86 backend, 6 contract and 28 emulator tests.
The final Phase 5A suites passed **99 backend, 6 shared and 31 DynamoDB Local
executions**. Repeated storage scenarios are counted per adapter. The shared
reproducibility suite ran in an isolated copy. Runtime schema checks covered
all 36 components and 31 operations, including roles, status codes, parameters
and response models. The equivalent single-value enum and const forms were
normalized for the schema comparison.

The HTTP integration case starts from an empty repository, creates a centre
and shelter, approves two volunteers, verifies a 30-blanket donation, ranks a
request, previews and reserves the load, claims and picks it up, reports a
breakdown, verifies transfer and confirms receipt. Both adapters finished with
30 received once and zero remaining at the centre or in transit. The tests
use local credentials, synthetic routes and private test challenges.

A separate Chrome smoke test used a temporary local page and Uvicorn. It
checked cross-origin access, an anonymous 401 and the dashboard, analytics,
map and delivery list after a handover and repeated receipt. A separate mock
route test with one call allowed retained a 50-blanket journey out of 100
requested, leaving 50 unallocated. No unevaluated route was substituted.

Local Linux x86-64 Python 3.12 exercised the packaged handler with API Gateway
v2 events and mocked AWS clients. Health returned 200, unauthenticated
analytics 401 and production OpenAPI 404. No actual AWS account integration,
cloud IAM validation, paid routing or live deployment was performed.

## Controlled allocation benchmark

Run from the repository root in PowerShell.

```powershell
.\backend\.venv\Scripts\python.exe -B -m backend.scripts.benchmark
```

[Raw measured output](benchmark-results.json) includes input hashes and
timings. The runner starts each policy with a fresh temporary SQLite database
and the same canonical seed 20261219. Its clock is 2026-01-06 18:00 UTC,
48 hours after the last seeded request. It precomputes a common matrix of
16,000 two-leg journeys at an illustrative 25 km/h. No provider is contacted.
The four policy combinations share stock, eligibility, capacity, demand,
reservation guards and receipt checks. FCFS sorts by request time, then ID.
All ten open seeded requests have the same timestamp. The basic selector uses
the nearest centre to the shelter, then the nearest available driver to that
centre. The v1 journey matcher prefers feasible quantity and then duration per
blanket on its shortlist. It is a greedy heuristic.

Each wave dispatches before any volunteer is released. A second independently
previewed plan competes for every fully committed request. The measured count
is rejected stale approvals, separate from actual simultaneous-thread tests.
The runner then exercises the normal pickup and verification services with
synthetic actors. All fulfilment figures describe the newly exercised tasks.
Historical deliveries are excluded. Planning time is the median of seven
in-memory passes over the same snapshots. Workflow time is a single local run
including SQLite, duplicate checks and confirmations. It excludes setup and
matrix construction. Both timings vary by machine and cache state.

| Scenario | Queue | Selector | Blankets | Critical blankets | km per blanket | min per blanket | Median plan ms | Workflow ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Seeded | FCFS | Nearest | 150/150 | N/A | 0.0616 | 0.1479 | 0.754 | 1002.91 |
| Seeded | FCFS | Journey | 150/150 | N/A | 0.0616 | 0.1479 | 7.889 | 1144.67 |
| Seeded | Priority | Nearest | 150/150 | N/A | 0.0616 | 0.1478 | 1.557 | 1952.14 |
| Seeded | Priority | Journey | 150/150 | N/A | 0.0616 | 0.1478 | 3.585 | 842.03 |
| Cold wave | FCFS | Nearest | 75/150 | 0/15 | 0.4586 | 1.1007 | 0.253 | 546.15 |
| Cold wave | FCFS | Journey | 75/150 | 0/15 | 0.4544 | 1.0905 | 1.366 | 1693.56 |
| Cold wave | Priority | Nearest | 75/150 | 15/15 | 0.6322 | 1.5173 | 1.162 | 1501.72 |
| Cold wave | Priority | Journey | 75/150 | 15/15 | 0.6115 | 1.4676 | 0.983 | 1353.24 |

The seed has no open high-priority requests at this time. The explicit stress
case applies a simulated −5°C forecast, high urgency for every open request
and only the first five eligible drivers by ID. It changes temporary stores
only. One shelter crossed the high threshold. Priority reached that shelter
at higher travel cost than FCFS. Holding priority order fixed, journey matching
used less estimated distance than nearest selection in that scenario. There
is no evidence here of a universal improvement or global route optimum.

All 20 centres reconciled with zero inventory discrepancy in each run. Each
seeded policy rejected 10 stale approvals and each constrained policy rejected
5. Independent breakdown drills recovered one task and safely retained another
in handover pending without a backup. The deliberately unsafe arithmetic
example overcommits 50 by 10 when two readers independently take 30. It makes
no database writes.
