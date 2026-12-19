# Blanket Run backend · Phase 2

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

Open requests reduce the quantity that can be requested again. They do not
reserve blankets or reduce the dashboard's unmet demand. New requests remain
`pending_allocation`. Required priority fields use `algorithm_version=unscored`
and zero placeholders. New shelter weather is marked `unavailable`. Ignore
these placeholders when interpreting need. The frozen contract has no separate
shelter approval, inventory adjustment or request status editing route.
Allocation, delivery transitions and distributed concurrency checks are outside Phase 2.

## Tests

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

Phase 1 tests inject the original read-only fixture repository. Phase 2 tests
use temporary SQLite databases, check concurrent writes and compare actual HTTP
responses and Swagger metadata with the [OpenAPI contract](../docs/openapi.yaml).
Run the separate shared suite in a disposable copy of the checkout because
its reproducibility test runs the contract generator.

```powershell
python -m unittest discover -s tests -p test_blanket_contract.py -v
```
