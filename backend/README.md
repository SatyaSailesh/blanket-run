# Blanket Run backend · Phase 1

FastAPI serves five read-only routes from the shared **synthetic** examples in
[responses.json](../docs/mock-data/responses.json). Run the commands below in
PowerShell from the repository root. Python 3.12 was used for the local checks.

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

To test scope, replace `admin` in the token command with `centre C001`,
`shelter S001`, `volunteer V001`, or `donor`. The lists include contacts and
coordinates, so a role and matching entity ID are both required for owner access.
Missing or invalid tokens return 401. Errors include `code`, `message` and `request_id`.

Process variables override `backend/.env`. The defaults are `APP_ENV=development`,
`DATA_MODE=synthetic` and `CORS_ORIGINS=http://localhost:5173`. Use comma-separated
exact origins without trailing slashes. The local issuer and verifier are disabled
outside development or without a key. Operational mode is unsupported. No AWS
account, services, or network data sources are required.

## Integration check

With an admin token, check that the three arrays each contain one entry and
the dashboard shows 120 available, 30 reserved and 50 unmet. The backend derives
totals from the list records. The standalone dashboard example represents a
larger dataset. The examples are independent, so the volunteer's availability
and the delivery's reservation do not describe a consistent assignment.
Treat weather and priority as fixture values. Emergency count uses deliveries
awaiting handover. No workflow transitions are implemented.

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

The backend tests compare HTTP responses and Swagger metadata with the frozen
[OpenAPI contract](../docs/openapi.yaml). Run the separate shared suite in a
disposable copy of the checkout because its reproducibility test runs the generator.

```powershell
python -m unittest discover -s tests -p test_blanket_contract.py -v
```
