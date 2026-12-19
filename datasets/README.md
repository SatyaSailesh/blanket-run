# Blanket Run synthetic frontend fixtures

These files come from [the Phase 2 generator](../backend/scripts/generate_dataset.py)
with seed `20261219`. All names, contacts and sites are fictional. Use these
files for local mock mode and label the data as synthetic. They represent the
full admin view. The backend enforces account-specific visibility in API mode.

## API response fixtures

Each file contains the complete JSON body for a successful GET under
`/api/v1`. The lists are arrays ordered by ID. The dashboard is a single
object. Use the [shared TypeScript types](../frontend/src/blanket-run-contract/types.ts)
and [OpenAPI schemas](../docs/openapi.yaml).

| File | GET path | Type | Contents |
| --- | --- | --- | --- |
| [centres.json](centres.json) | `/centres` | `Centre[]` | 20 centres with physical, reserved and available stock |
| [shelters.json](shelters.json) | `/shelters` | `Shelter[]` | 50 shelters with six age groups and demand |
| [volunteers.json](volunteers.json) | `/volunteers` | `Volunteer[]` | 100 volunteers with vehicle type, capacity and availability |
| [donations.json](donations.json) | `/donations` | `Donation[]` | 500 verified donations |
| [requests.json](requests.json) | `/requests` | `ShelterRequest[]` | 100 fulfilled and 10 pending requests |
| [deliveries.json](deliveries.json) | `/deliveries` | `Delivery[]` | 100 historical deliveries. The endpoint is specified but unavailable in Phase 2 |
| [dashboard.json](dashboard.json) | `/dashboard` | `Dashboard` | Totals calculated from these records |

Join deliveries to the other lists using `centre_id`, `shelter_id`,
`volunteer_id` and `request_id`. The 6,000 verified blankets minus 1,000
historical pickups leave 5,000 available and zero reserved. The dashboard
shows 3,460 unmet blankets. Routes, positions and weather are simulated.
Priority values with `algorithm_version` set to `unscored` are placeholders.

## Offline reference data

These arrays use the [existing seed record types](../backend/app/seed_data.py).
They have no API routes. Keep them separate from the response fixtures.

- [reference/needs.json](reference/needs.json) contains 200 observations, four per shelter. The latest observation matches the shelter's current population and stock.
- [reference/emergencies.json](reference/emergencies.json) contains 20 exercises linked by `delivery_id`. These do not count as active emergencies.

## Verify or refresh

From the repository root with the [backend development environment](../backend/README.md)
installed, run the read-only verification command in PowerShell.

```powershell
.\backend\.venv\Scripts\python.exe -m backend.scripts.export_fixtures --check
```

To refresh the files after an agreed seed change, run the same command without
`--check`. The exporter reads the deterministic generator directly and uses
the backend dashboard calculation. It checks the response bodies against the
shared schemas. Private volunteer profiles, document references, credentials
and local database contents are excluded. Keep the full backend seed export
out of this directory.
