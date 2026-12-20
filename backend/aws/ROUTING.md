# BLANKET RUN Amazon Location routing

## Approval boundary

Keep `ROUTING_MODE=simulated` and `ROUTING_FALLBACK=disabled` for normal development.
The [Step 5A evidence](../STEP_5_EVIDENCE.md) covers one previously approved
request. Its authorization is spent. Step 5B is offline only. Do not repeat
the live smoke test, request map data or activate persistent routing.

Run the offline check from the repository root. It reads the exported
[synthetic fixtures](../../datasets/README.md), validates the selected records
against the shared models, checks availability, stock and demand and prints the
proposed payload. This path creates no AWS client.

```powershell
.\backend\.venv\Scripts\python.exe -m backend.scripts.routing_smoke
```

| Stop | Fixture | Latitude | Longitude |
|---|---|---:|---:|
| Car with capacity for 50 blankets | V022 | 28.58917 | 77.04334 |
| Pickup with 164 available | C005 | 28.62469 | 77.09248 |
| Destination for 15 blankets on OPEN-S005 | S005 | 28.64633 | 77.11791 |

The separate `--live` option requires fresh approval. The script checks
the configured account through STS, then sends at most one `CalculateRoutes`
request with the centre as a stop, current departure, fastest route, zero
alternatives, simple geometry and leg summaries. It bypasses the allocation
workflow, disables SDK and application retries, and allows no fallback. It sends
coordinates and routing options only. The success output includes the request ID,
HTTP status, pricing bucket, elapsed time, distance, duration and geometry point
count. It does not save the polyline. Avoid redirecting output into the repository.
An unavailable route or failed configuration returns a nonzero exit code.

## AWS configuration and costs

The supported [Routes v2 Boto3 operation](https://docs.aws.amazon.com/boto3/latest/reference/services/geo-routes/client/calculate_routes.html)
uses the regional default provider. It needs no provisioned route calculator,
browser API key or new infrastructure. Boto3 and Botocore 1.45.5 were checked
offline using the SDK request and response models and an intercepted HTTP
transport. The [Sydney endpoint](https://docs.aws.amazon.com/general/latest/gr/location.html)
is `https://routes.geo.ap-southeast-2.amazonaws.com/v2/routes`.
The SDK resolves this URL when it serializes the request. [Coverage in India](https://docs.aws.amazon.com/location/latest/developerguide/data-quality.html)
does not guarantee a usable road for each synthetic coordinate or vehicle.

Use the existing development profile `blanket-run`, region `ap-southeast-2`
and verified `AWS_EXPECTED_ACCOUNT_ID` from the ignored local environment.
Keep the account number, login credentials and session material out of Git.
The profile and any future API execution role need this [specific permission](https://docs.aws.amazon.com/service-authorization/latest/reference/list_geo-routes.html).
The statement below is for review only.

```json
{
  "Effect": "Allow",
  "Action": "geo-routes:CalculateRoutes",
  "Resource": "arn:aws:geo-routes:ap-southeast-2::provider/default"
}
```

The Step 6 [deployment plan](../scripts/deployment_plan.py) excludes
this action while routing remains simulated. A matching STS identity alone cannot confirm
effective access. No IAM changes are part of this step.

The [Routes pricing guide](https://docs.aws.amazon.com/location/latest/developerguide/routes-pricing.html)
counts one request for this two-leg journey. Estimates use the
[Sydney public price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonLocationService/current/ap-southeast-2/index.json)
before credits and taxes.

| Request | Rate per 1,000 | Estimate |
|---|---:|---:|
| One Car request, Core | USD 0.50 | USD 0.0005 |
| Six Core attempts, including retries | USD 0.50 | USD 0.003 |
| Six Scooter attempts, Advanced | USD 1.50 | USD 0.009 |

The backend maps a car or van to Car and a truck to Truck. Both modes use Core
without toll cost calculation. The existing bike mapping assumes a motor
scooter and uses Scooter. Confirm vehicle suitability and restrictions before
rollout. A bicycle would require a different routing policy. No vehicle dimensions
or special cargo parameters are available through the current contract.

## Provider and display decision

Reviewed 20 December 2026. Step 5A confirmed **Amazon Location Routes v2,
Sydney, provider/default** for a journey in India. The
[response fields](https://docs.aws.amazon.com/location/latest/APIReference/API_CalculateRoutes.html)
and the installed SDK expose no underlying supplier ID. Core is a price tier.
The [provider directory](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html)
lists multiple sources. A region, a map style, an older named route calculator
and a successful request cannot establish the supplier for this journey.

**Live use remains blocked.** Ask AWS to confirm in writing the actual route
supplier for the Step 5A request (use the original request ID privately), the
regions and geographies covered by that assurance, whether the intended storage
and volunteer/vehicle dispatch use is permitted, the compatible Maps v2 style
and its underlying layers, and the attribution to display. Record the answer,
review date and scope in the deployment approval. Recheck after supplier, style,
geography, SDK or terms changes. If the answer varies by request and cannot be
verified, leave road calls, storage and overlay disabled.

Apply [AWS Service Terms section 82](https://aws.amazon.com/service-terms/)
and the [AWS attribution instructions](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html).

- Sections 82.1–3 require attention to third-party processing, possible
  processing outside the selected region, changes of supplier and accuracy.
  Evaluate privacy and consent before sending volunteer or meeting locations.
- Section 82.4 restricts copying and caching non-open Location Data. The route
  storage exception for HERE and Esri has a 30-day ceiling. Do not infer a
  storage right for another or unknown source, map tiles or a public dataset.
  Keep provider data outside Git and open-data exports. Avoid advertising,
  branding on map content and prohibited in-vehicle uses.
- Section 82.5 prohibits HERE data storage and caching for Japan. It also
  prohibits combining HERE routes with a different third-party basemap, or a
  different third-party route with HERE maps. Keep any new geography outside
  the approved scope disabled. Verify the entire journey, including waypoints.
- Section 82.6 requires express written consent for Esri asset management or
  tracking, which can include routing people, cargo and vehicles. Section 82.7
  excludes hazardous or safety-critical uses. Limit this exercise to synthetic
  demonstrations and obtain a separate review before real relief operations.
- Section 82.10 requires passing through attribution. Keep the native notices
  visible, include a conspicuous link to AWS's data sources, retain any additional
  supplier notices, and confirm licensing before showing even a text estimate.

## Retention implemented for offline validation

Only synthetic responses exercise the following policy. The FastAPI and Lambda
factories install an SDK before-send guard on Routes v2. Changing an environment
variable alone cannot authorize a billable application request. The standalone
smoke CLI is separate and requires fresh approval for any future live use.

| Surface | Policy |
|---|---|
| Process cache | Reuse for at most 120 seconds and never past the original deadline. Check on lookup, remove idle entries by timer, cap size at 1,024 and disable in production workers. |
| Previews, approvals, deliveries and reassignments | Store only a random reference, application timestamp and source in the enduring record. Write distance, duration and line into isolated transient storage in the same transaction. The original timestamp follows every copy. A newly calculated handover route has its own deadline. |
| Idempotency | Apply the same separation recursively to the stored command response, including approval subtasks. A retry preserves IDs, quantities and the original outcome, even after route deletion. It cannot reserve twice or reissue a route request. |
| Audit and operational fields | Preserve events, actor scope, decisions, stock, custody and receipts. Exclude road metrics, minutes per blanket and geometry-derived progress. Keep original application locations separate from road geometry. Never submit animated positions as location updates. |
| Analytics and exports | Confirmed delivery counts remain permanent. The API sums available estimates only. The total can fall after deletion. Use `export_data` for durable projections, omitting aggregate distance and emptying road geometry and metrics even before expiry. The fixture exporter uses synthetic sources only. |
| Logs and clients | API responses carry `Cache-Control: no-store`. Disable body logging, HTTP debugging, trace payloads, client telemetry capture, session replay, offline tile packs and persistent browser caching. Never archive the raw CLI output. |

The internal **24-hour** window starts at the server's original UTC calculation
time. It is a deliberately shorter policy for a future confirmed 30-day allowance.
It does not grant permission. A missing, future-dated, expired or legacy inline
route is unavailable. The frozen v1 Route still has its source and timestamp
with `geometry=[]`, `distance_km=0` and `duration_minutes=0`. Treat these together
as unavailable. Suppress both numbers. The API never draws a substitute line.
A preview without a usable estimate must be planned again. Existing deliveries
can still progress through custody, verified receipt or expiry. Verify this
display convention with the frontend owner before activation.

### Physical deletion and recovery

- **SQLite** uses an attached `<database>.routes` file and rollback journals
  with secure deletion of payloads. Both files must be on reliable local storage
  with DELETE or TRUNCATE journals. Fail closed on unsupported journal modes.
  Back up only via `SQLiteRepository.backup_operations(empty_connection)`.
  This logical copy excludes free pages and side files and refuses legacy inline
  results. Restore into a fresh path, never next to an old sidecar. Exclude the
  whole transient path, journals, dumps and temp files from sync and backups.
  Use encrypted volumes and review storage-level retention independently.
- **DynamoDB Local** tests explicitly opt into `DynamoRepository(..., route_storage=True)`.
  The proposed separate `<prefix>-RouteData` table uses string partition key
  `route_id`, string `payload` and numeric epoch-second `expires_at`. No sort key or
  index is required. Puts are conditional in the operational transaction.
  Deletes use a strongly consistent paginated scan and recheck the cutoff on
  each delete. No delete permission is needed on operational tables. Leave
  `route_storage=False` in the actual deployment. The existing 17-table template
  and seeded database are unchanged.
- **Future infrastructure requires approval.** Add an isolated encrypted
  on-demand table only after provider clearance. Authorize transactional
  PutItem and GetItem for the API on that table. Give a separate cleanup
  role only Scan and DeleteItem there. Exclude it from PITR, scheduled backups,
  AWS Backup selection, exports, streams, replication and restore sets.
  Keep the existing backup policy on operational tables. Inventory any legacy
  inline records and old backup copies before migration. Quarantine and review
  them separately. Read-time masking does not erase legacy media.
- Schedule `ScheduledJobs.route_cleanup` at least hourly on a dedicated worker
  with an explicitly configured repository. This is an injectable entry point,
  with no deployed schedule. For an approved local database use the command
  below. It never releases a reservation or initializes a seed. With hourly
  sweeps, normal physical deletion occurs within about 25 hours of calculation.
  Re-run to verify zero overdue entries, monitor last successful sweep and
  failures, and alert on a missed run. Block new road use if cleanup is unhealthy.
  Retry deletion immediately and verify storage, backups and exports before
  resuming. Optional DynamoDB TTL is a secondary safeguard only. Validate
  schedule reliability, alarm delivery and fail-closed enforcement before launch.

```powershell
.\backend\.venv\Scripts\python.exe -m backend.scripts.purge_routes --database <existing-local-sqlite-file>
```

### Budgets for a future approved rollout

| Setting | Default | Accepted | Example |
|---|---:|---:|---:|
| ROUTE_CALL_LIMIT per API request including retries | 50 | 1–100 | 6 |
| ROUTE_CANDIDATE_LIMIT including cache hits | 64 | 1–250 | 24 |
| ROUTE_CALLS_PER_MINUTE per provider instance | 120 | 1–600 | 30 |
| ROUTE_CACHE_SECONDS in development | 120 | 0–120 | 120 |

At the example limit, one worker making 30 Core attempts in a minute would
cost about USD 0.015 for routing. Six attempts cost up to USD 0.009 at the
Advanced rate shown above. Multiple workers multiply the limit. Configure
gateway throttling and concurrency bounds, investigate a shared quota before
scaling, set billing alerts and verify the effective cap. Budget separately
for map tiles, Cognito, route-item transactional writes, reads, hourly scans
(about 720 per 30 days), deletes, scheduling, logs and alarms. These costs
depend on usage, payload size and retention. No cloud resources or requests
are required for the offline test suites.

### Candidate selection and failures

- The planner filters ineligible drivers, inactive centres and invalid balances.
  It shortlists five centres and up to ten nearby volunteers per centre. The
  lookup order favours feasible load and then approximate full-journey distance.
  It can expand the shortlist to seek a larger load. The decision uses useful
  quantity, road results ahead of simulated estimates at equal quantity,
  journey minutes per blanket, then stable IDs. This is a bounded greedy heuristic.
- [CalculateRoutes](https://docs.aws.amazon.com/location/latest/APIReference/API_CalculateRoutes.html)
  receives ordered longitude/latitude pairs. The adapter converts the two
  [vehicle leg summaries](https://docs.aws.amazon.com/location/latest/APIReference/API_RouteVehicleOverviewSummary.html)
  to kilometres and minutes. It joins the road lines in order, removing adjacent
  duplicate points. A handover journey uses the meeting point as the stop.
- Each process caches up to 1,024 vehicle and coordinate combinations. A
  successful result is reusable for 120 seconds. An unavailable pair is skipped
  for up to 15 seconds. A cached road route keeps its original timestamp.
  The cache is local to each worker. Same-key lookups share a lock within one worker. Other workers may make separate calls.
- Each API request has a shared call budget across planning, retries and
  replanning. New calls stop after 18 seconds or sooner under the Lambda
  deadline. An in-flight call can finish later. The SDK uses one second to
  connect, two seconds to read and one attempt. The application retries a
  transient error or certain malformed responses once with a short randomized
  delay. A cap can leave a partial plan. With no evaluated candidate at
  exhaustion the API returns 503.
- No route, unsafe road restrictions or an unsupported leg exclude the pair.
  An unavailable service normally returns 503. Only development can set
  `ROUTING_FALLBACK=simulated` explicitly. After transient failures it returns a
  labelled estimate without caching that estimate. Access failures, invalid
  input, unusable routes and exhausted budgets never trigger simulation.
  Emergency reporting preserves custody if no backup can be routed.

## Frontend integration using the existing contract

Use the authorized API client and [shared Route model](../../docs/openapi.yaml).
The admin preview response from `POST /api/v1/allocations` contains
`candidates[].route`. Approved assignments expose `deliveries[].route`.
Use scoped `GET /api/v1/deliveries/{id}` or the administrator's
`GET /api/v1/map` for subsequent reads. Keep the original idempotency key for
retries of the same POST. Polling GETs does not recalculate a route.

### MapLibre and authentication

[AWS's MapLibre example](https://docs.aws.amazon.com/location/latest/developerguide/how-to-auth-helper.html)
supports MapLibre GL JS 5 with Maps v2 and the Amazon Location authentication
helper. The proposed [Standard style](https://docs.aws.amazon.com/location/latest/developerguide/map-styles.html)
uses the [Sydney endpoint](https://docs.aws.amazon.com/general/latest/gr/location.html).
The SDK test validates this URL offline. No deployed map, real style body,
licensed tile sources or browser rendering have been verified. The prior
frontend review at `feature/frontend` revision `c9a4074` found no configured
basemap. Treat this as an integration candidate only.

1. Obtain supplier and usage clearance first. In a later approved test inspect
   the actual descriptor, external sources, attributions, zoom layers and
   every fallback. Verify a route from that supplier may be shown over each
   one. Keep overlays off on unknown sources, failed attribution, style changes
   or changes to the scope of approval. Never switch to an arbitrary tile host.
2. Use the [Cognito guidance](https://docs.aws.amazon.com/location/latest/developerguide/authenticating-using-cognito.html)
   and an authenticated Identity Pool linked to the User Pool. Require the
   expected identity pool audience and authenticated identities in the trust
   policy. Review [Maps permissions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_geo-maps.html).
   Scope the browser role to `geo-maps:GetTile` on
   `arn:aws:geo-maps:ap-southeast-2::provider/default`. Do not grant route,
   static-map, DynamoDB or unrelated API rights. Verify style, glyph and sprite
   access with the approved SDK before deployment.
3. Pin reviewed versions and include the MapLibre CSS. Use short-lived signed
   requests. Pass an in-memory user-pool ID token to the helper and a separate
   access token to FastAPI. Refresh on expiry and dispose on sign-out. Never
   bundle a developer profile, static credentials or an unrestricted key.
   Limit CSP and signing to approved origins. Never forward credentials to
   arbitrary style URLs or third-party analytics. Configure the helper only
   after verifying and allowlisting the style and all resource hosts.

```ts
// Integration sketch for an approved deployment only.
const region = "ap-southeast-2"
const auth = await amazonLocationAuthHelper.withIdentityPoolId(identityPoolId, {
  logins: { [`cognito-idp.${region}.amazonaws.com/${userPoolId}`]: idToken }
})
const map = new maplibregl.Map({
  container: "map",
  style: `https://maps.geo.${region}.amazonaws.com/v2/styles/Standard/descriptor`,
  ...auth.getMapAuthenticationOptions()
})
```

Leave attribution controls enabled. Check desktop, mobile and fullscreen for
overlap or clipping. Display a prominent [AWS data sources and attribution](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html)
link in the map view and product terms. Preserve all provider notices verbatim.
Keep movement disabled where the provider or use case has no clearance.

### Rendering a scoped response

This pure JavaScript example converts the shared Route to a GeoJSON geometry
and fails closed until the map and provider are approved.

```js
function routeView(route, now, overlayApproved = false) {
  const calculated = Date.parse(route.calculated_at)
  const road = ["amazon_location", "cached"].includes(route.source)
  const expires = calculated + 24 * 60 * 60 * 1000
  if (!Number.isFinite(calculated) || !Array.isArray(route.geometry)
      || route.geometry.length < 2 || (!road && route.source !== "simulated")) return null
  if (road && (!overlayApproved || calculated > now || now >= expires)) return null
  const coordinates = route.geometry.map(p => [p.longitude, p.latitude])
  if (coordinates.some(([x, y]) => !Number.isFinite(x) || !Number.isFinite(y)
      || Math.abs(x) > 180 || Math.abs(y) > 90)) return null
  return {
    line: { type: "LineString", coordinates },
    plannedArrival: new Date(calculated + route.duration_minutes * 60000),
    removeAt: road ? expires : null,
    source: route.source
  }
}
```

- After style load, add a GeoJSON source containing a Feature with the returned
  line, then a line layer. Use `setData` on refresh. Preserve point order and
  fit bounds with padding. Draw a dashed demo line for simulated journeys.
  Use authorized volunteer, centre and shelter `location` values for distinct
  markers. During recovery use the authorized meeting position and retain the
  original inventory centre. Never infer a new facility from a snapped vertex.
- Show kilometres and minutes as planned estimates. Label the source, cache
  age and local arrival time. The estimate assumes departure at calculation
  time and excludes loading and transfer delays. Hide stale arrival times.
  The API has no per-leg or live remaining-time forecast.
- Keep the latest reported `delivery.position` and `tracking_mode` separate.
  For an optional **simulated animation** use a distinct icon, cumulative
  segment lengths and interpolation at a chosen demo speed. Respect reduced
  motion, cancel on status changes and never write interpolation back as GPS.
- Schedule removal at `removeAt`, recheck before drawing and on tab resume,
  and clear the line, ETA, labels, animation and in-memory data on expiry,
  loss of approval, sign-out or any unavailable response. Show “Route estimate
  unavailable” while retaining operational status and markers. A missing line
  must never be displayed as a zero-length journey. Never issue an automatic
  planning POST to refresh a GET.
