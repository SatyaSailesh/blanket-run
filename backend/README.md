# Blanket Run backend · Phase 3

FastAPI serves the frozen v1 API using **synthetic** data and local SQLite.
Run the commands in PowerShell from the repository root with Python 3.12.
The frontend should read the API. The [generator](scripts/generate_dataset.py)
is the only source of seed data. The shared examples remain independent contract fixtures.

## First-time setup

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
if (-not (Test-Path -LiteralPath .\backend\.env)) {
    $key = .\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
    if ($LASTEXITCODE -ne 0) { throw "Key generation failed" }
    "LOCAL_JWT_SECRET=$key" | Out-File -FilePath .\backend\.env -Encoding ascii -NoClobber
    Remove-Variable -Name key
}
```

If you use uv, the equivalent environment and installation commands are
`uv venv --python 3.12 backend/.venv` and
`uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements-dev.txt`.
Run the key generation block above once. If `backend/.env` already exists, keep
its contents and add a random `LOCAL_JWT_SECRET` of at least 32 bytes.

## Generate and seed

Starting the development server automatically initializes an empty database at
`backend/.local/blanket-run.sqlite3`. Subsequent starts preserve existing records.
To validate the seed, export a portable JSON file, and import it into a separate
database, run these commands once with fresh output paths.

```powershell
$python = ".\backend\.venv\Scripts\python.exe"
& $python -m backend.scripts.generate_dataset
& $python -m backend.scripts.generate_dataset --output backend/.local/seed.json
& $python -m backend.scripts.generate_dataset --input backend/.local/seed.json --database backend/.local/demo.sqlite3
$env:LOCAL_DB_PATH = ".local/demo.sqlite3"
```

Omit `--input` to seed a fresh database directly from the generator. The command
refuses to overwrite an export or reseed an initialized database. CLI paths
are relative to the working directory. The server resolves relative
`LOCAL_DB_PATH` values from `backend/`. Both accept absolute paths.

Seed `20261219` uses approximate Delhi locality coordinates and fictional sites.
All timestamps are UTC. The generator validates the generated Pydantic records,
IDs, contact keys, references, age totals, custody quantities and per-centre
stock before import. The JSON can also feed a future repository adapter.

| Seed records | Count |
| --- | ---: |
| Collection centres | 20 |
| Shelters | 50 |
| Volunteers with private dummy profiles | 100 |
| Verified donations | 500 |
| Population and need observations | 200, four per shelter |
| Requests | 100 fulfilled and 10 pending |
| Historical delivered tasks | 100 |
| Emergency exercises | 20 |

The 6,000 verified blankets less 1,000 historical pickups leave 5,000 available
and zero reserved. Historical receipts are included in shelter stock. The
fresh dashboard shows 3,460 unmet blankets. Emergency exercises reference
historical deliveries and include both pickup stages and unavailable backups.
They have no effect on live counters. Weather and routes in the seed are simulated.

## Launch and check access

```powershell
.\backend\.venv\Scripts\python.exe -m backend.app.dev_token admin
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open [Swagger UI](http://localhost:8000/docs), select **Authorize**, and paste
only the printed token. It expires in one hour. The API base URL is
`http://localhost:8000/api/v1`. Other clients send `Authorization: Bearer <token>`.
Keep tokens local and never put the signing key in frontend configuration.

| GET path | Access |
| --- | --- |
| [`/health`](http://localhost:8000/api/v1/health) | Public |
| `/dashboard` | All authenticated accounts see aggregate totals |
| `/centres` | Admins see all rows. Centre accounts see their own row. Other accounts get `[]` |
| `/shelters` | Admins see all rows. Shelter accounts see their own row. Other accounts get `[]` |
| `/volunteers` | Admins only. Other authenticated accounts get 403 |
| `/volunteer-applications` | Admins only. The response contains application IDs and statuses |
| `/donations` | Admins see all rows. Donors see their own submissions. Centres see donations to their centre |
| `/requests` | Admins see all rows. Shelter accounts see their own requests |
| `/priorities` | Admins see ranked shelters with open demand. Shelter accounts see their own eligible row |
| `/deliveries` | Admins see all tasks. Centres, volunteers and shelters see their own tasks |
| `/deliveries/{id}` | Same scope as the delivery list. An unrelated account gets 403 |

| POST path | Access and effect |
| --- | --- |
| `/centres` | Admin creates an active centre with an audited opening balance |
| `/shelters` | Admin creates an active shelter. A shelter registers its own signed entity ID pending verification |
| `/volunteers/apply` | Any authenticated user can submit an application |
| `/volunteer-applications/{id}/review` | Admin approves or rejects once. Approval creates a volunteer |
| `/volunteers/{id}/availability` | Admin or the approved volunteer updates availability and location while unassigned |
| `/donations` | Admin, donor or the receiving centre registers a pending donation |
| `/donations/{id}/verify` | Admin or receiving centre records one physical receipt |
| `/requests` | Admin or the active shelter requests blankets within outstanding demand |
| `/allocations` | Admin previews a request and saves an expiring plan without changing stock or assignments |
| `/allocations/approve` | Admin reserves feasible tasks and receives the committed deliveries and remaining quantity |

To test scope, replace `admin` in the token command with `centre C001`,
`shelter S001`, `volunteer V001`, or `donor`. The lists include contacts and
coordinates, so a role and matching entity ID are both required for owner access.
Missing or invalid tokens return 401. Errors include `code`, `message` and `request_id`.
For self-registration, use a new scoped ID such as `shelter S-NEW` or
`volunteer V-NEW`. Other applicant roles get a generated volunteer ID on approval.
Use unique fictional contacts and `DEMO-` document identifiers only. A vehicle
requires positive capacity and a dummy licence. No vehicle requires zero
capacity and unavailable status. The API never returns document references.

Process variables override `backend/.env`. The defaults are `APP_ENV=development`,
`DATA_MODE=synthetic` and `CORS_ORIGINS=http://localhost:5173`. Use comma-separated
exact origins without trailing slashes. The local issuer and verifier are disabled
outside development or without a key. The server only initializes SQLite in
development. Operational mode is unsupported. No AWS services are required.

## Receipt and retry check

With Uvicorn running, open a second PowerShell session in the repository root.
This example adds seven blankets to the selected development database. Use
a disposable database for repeatable integration checks.

```powershell
$base = "http://localhost:8000/api/v1"
$token = .\backend\.venv\Scripts\python.exe -m backend.app.dev_token admin
$headers = @{ Authorization = "Bearer $token" }
$headers["Idempotency-Key"] = [guid]::NewGuid().ToString()
$gift = Invoke-RestMethod -Uri "$base/donations" -Method Post -Headers $headers -ContentType "application/json" -Body '{"centre_id":"C001","donor_name":"Demo Donor","quantity":7}'
$headers["Idempotency-Key"] = [guid]::NewGuid().ToString()
Invoke-RestMethod -Uri "$base/donations/$($gift.donation_id)/verify" -Method Post -Headers $headers -ContentType "application/json" -Body '{"accepted_quantity":7}'
Invoke-RestMethod -Uri "$base/dashboard" -Headers $headers
```

Use a fresh `Idempotency-Key` of 1–128 characters per intended POST. Retrying
the same operation, target and body with the same key returns its original
response, even after restart. Changing the payload or target with that key
returns 409. A different key represents a new intent. Re-verifying a reviewed
donation under another key returns 409. Zero accepted rejects the donation.
A partial receipt increases stock by the accepted quantity only. The contract
retains the original pledged quantity. The accepted quantity is stored privately.

SQLite serializes local writes with `BEGIN IMMEDIATE`. Entity changes, contact
uniqueness, audit history and the replay result commit together. Private
application details stay out of public responses and audit logs. The local
database contains synthetic data only and should remain ignored by Git.

Open requests reduce the quantity that can be requested again. Submitting a
request leaves stock and dashboard unmet demand unchanged. Approval moves
requests from `pending_allocation` to `partially_allocated` or `allocated`.

## Priority and routing

The API calculates priorities for open requests at active shelters with unmet
demand. The static fixtures retain the original seed values. Each shelter
appears once in `/priorities`, represented by its highest scoring request.
Ties go to the oldest request, then the lexicographically first request ID.
The explanation includes the source, request ID, factors and weights.

| v1 factor | Default weight | Score on a 0–100 scale |
| --- | ---: | --- |
| Weather | 25% | The colder of apparent and forecast minimum, from 0 at 15°C to 100 at 0°C |
| Vulnerability | 25% | Percentage aged 0–7 or 60+ |
| Shortage | 25% | Percentage of required blankets missing from existing stock |
| Urgency | 15% | Low 25, medium 60, high 100 |
| Waiting | 10% | Elapsed whole minutes, reaching 100 after 48 hours |

High starts at 80 and medium at 50. Distance has no effect on need.
Ageing protects older requests when other factors are equal. It cannot guarantee
service under sustained scarcity. Unavailable weather contributes a flagged
neutral 50. Stale readings are flagged for review. The seed uses simulated
weather. To tune the policy, set a JSON object such as
`PRIORITY_POLICY={"waiting":0.15,"waiting_hours":36,"high":78}` in `backend/.env`.
Weights are normalized. See [PriorityPolicy](app/priority.py) for all settings.

The admin chooses a request ID. The greedy matcher starts with five nearby
active centres and ten nearby available, approved volunteers per centre.
It expands the search if necessary to reach the largest feasible load.
It prefers useful quantity, then the lowest full journey minutes per blanket,
then centre and volunteer IDs. This heuristic has no global optimality guarantee.
Every task is bounded by vehicle capacity, available stock, outstanding shelter
demand and remaining request quantity. A volunteer can hold one active task.

`ROUTING_MODE=simulated` uses the two great-circle legs from volunteer to
centre to shelter at an illustrative 25 km/h. Routes and tracking are labelled
`simulated`. The Amazon Location adapter uses the centre as a waypoint and sums
both road legs. The cache holds up to 1,024 journeys for 120 seconds by vehicle
type and coordinates. A missing route excludes that pair. Provider failure
after two attempts returns 503 on preview. There is no automatic switch to
simulated routes.

## Preview, approve and expire

On a fresh development database use the following from a second shell. The
approval reserves 15 blankets for `OPEN-S005`. Reuse the same approval key
and body to recover the original response after a lost connection.

```powershell
$base = "http://localhost:8000/api/v1"
$token = .\backend\.venv\Scripts\python.exe -m backend.app.dev_token admin
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod -Uri "$base/priorities" -Headers $headers
$headers["Idempotency-Key"] = [guid]::NewGuid().ToString()
$plan = Invoke-RestMethod -Uri "$base/allocations" -Method Post -Headers $headers -ContentType "application/json" -Body '{"request_id":"OPEN-S005"}'
$headers["Idempotency-Key"] = [guid]::NewGuid().ToString()
$body = @{ plan_id = $plan.plan_id } | ConvertTo-Json
$result = Invoke-RestMethod -Uri "$base/allocations/approve" -Method Post -Headers $headers -ContentType "application/json" -Body $body
$result.deliveries
Invoke-RestMethod -Uri "$base/deliveries/$($result.deliveries[0].delivery_id)" -Headers $headers
```

`PLAN_SECONDS` defaults to 300. A preview can have zero candidates if supply,
volunteers or routes are missing. Generate a new preview once conditions change.
Approval rereads current counters, eligibility and route inputs for each task.
Each transaction updates the centre, shelter, request, volunteer and plan
progress and writes a unique reservation, a `pending_acceptance` delivery,
an audit event and a replay record. Physical centre stock stays constant.
The reservation ID is internal. The public delivery includes the deadline.

On contention, the engine tries up to two fresh plans per failed task within
the original approval quantity. A replacement may split a task across more
volunteers but must cover the contested quantity. When two plans compete for
30 each from 50, one succeeds and the other gets 409 if no alternative exists.
The remaining 20 can be previewed separately. Earlier committed tasks survive
a later conflict. The response reports committed tasks and the request's
remaining quantity. After an interruption, retry the same approval key to
resume from durable progress. Another key cannot take over that plan.

`RESERVATION_SECONDS` defaults to 900. Run the one-shot local sweep against
the same `LOCAL_DB_PATH` regularly to release due pre-pickup reservations.

```powershell
.\backend\.venv\Scripts\python.exe -m backend.scripts.expire_reservations
```

No background timer runs inside FastAPI. Until the sweep runs, expired holds
still occupy resources. The job atomically restores availability and both demand
counters, frees the assigned volunteer and expires the delivery. It skips tasks
already in transit. Claim, pickup, handover and receipt workflows remain outside
Phase 3.

## DynamoDB and AWS integration boundary

The default development server uses SQLite. The [DynamoDB adapter](app/dynamo_repository.py)
accepts an injected low-level Boto3 client and an environment-specific prefix.
`KEYS` lists the required string partition keys for existing `{prefix}-{table}`
tables. Domain items use native fields, a monotonic `version` and a `private`
JSON string. A compatible import must include private ownership, urgency and
contact uniqueness records. The server never auto-creates or seeds AWS tables.

Listings and previews use paginated scans. Each task uses consistent item reads,
version and value conditions, and one `TransactWriteItems` call. A transaction
conflict triggers up to three total attempts with fresh reads. Only one action
targets each item. A conditional failure rolls back the entire task.

Before deployment, coordinate table initialization, IAM, identity verification,
item-size checks for large route geometries, indexes for listing and expiry,
and a scheduler calling `expire_due(repository, utc_now)`. Inject
`DynamoRepository(client, prefix)` and the identity provider into `create_app`.
For approved live road routing, also set `ROUTING_MODE=amazon_location` and
inject `AmazonLocationRouting.from_session(session)`. No live integration is
enabled by these local setup steps.

## Tests

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

Phase 1 tests inject the original read-only fixture repository. Phase 2 tests
use temporary SQLite databases, check concurrent writes and compare actual HTTP
responses and Swagger metadata with the [OpenAPI contract](../docs/openapi.yaml).
Phase 3 extends those checks and runs SQLite contention, expiry and rollback,
scoring, simulated routes, mocked Amazon Location and mocked DynamoDB tests.
Run the separate emulator suite with Java on PATH and the unpacked
[DynamoDB Local distribution](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html)
under `backend/.local/dynamodb-local/` or set `DYNAMODB_LOCAL_JAR` to the JAR path.
It starts an in-memory emulator, connects over loopback with disposable
credentials and stops it on completion. These tests never target an AWS account.

```powershell
.\backend\.venv\Scripts\python.exe -m unittest backend.tests.dynamodb_local -v
```

Run the separate shared suite in a disposable copy of the checkout because
its reproducibility test runs the contract generator.

```powershell
python -m unittest discover -s tests -p test_blanket_contract.py -v
```
