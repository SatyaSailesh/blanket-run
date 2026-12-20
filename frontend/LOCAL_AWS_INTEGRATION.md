# Local AWS integration

Use the `integration/local-test` branch and run this from `frontend/`.

```powershell
npm.cmd run dev -- --mode integration --host localhost --port 5173 --strictPort
```

The ignored `.env.integration.local` configures the API base URL, disables
fixtures with `VITE_USE_MOCKS=false`, and locks API writes with
`VITE_READ_ONLY=true`. Set `VITE_API_BASE_URL` to the `ApiBaseUrl` output of
`blanket-run-dev-synthetic-serverless`. Set the Cognito issuer, client ID,
hosted base URL, redirect URI and logout URI using the public Cognito stack
outputs listed in the [browser handoff](../backend/aws/COGNITO.md).
The exact registered origin is `http://localhost:5173` and the API scope
setting is `openid email blanket-run/access`.

Open [Dashboard](http://localhost:5173/#dashboard) and use the official hosted
sign-in and MFA flow. The browser uses Authorization Code with PKCE and sends
only the access token to FastAPI. The app keeps tokens in memory. A full
page reload requires going through hosted sign-in again. A 401 can trigger
one refresh and retry. A 403 is displayed as a denial. Sign out revokes
the refresh token, clears browser app state, and returns via Cognito logout.

An approved admin can open the full workspace. The admin menu is unlocked by a
successful admin-only applications read. Other hosted sessions see the common
dashboard and directory routes. The backend continues to enforce the access
grant and entity ownership on every request.

## Contract coverage

All 31 v1 operations are listed in the [generated API index](../docs/API_ENDPOINTS.md).
The React app uses generated operation metadata and request/response types.

| Existing UI | GET operations wired in the admin workspace | POST operations wired in the underlying UI |
| --- | --- | --- |
| Workspace health and dashboard | `health`, `dashboard` | |
| Collection centres and shelters | `listCentres`, `listShelters` | `createCentre`, `createShelter` |
| Volunteers and applications | `listVolunteers`, `listApplications` | `applyVolunteer`, `reviewApplication`, `updateAvailability` |
| Donations | `listDonations` | `createDonation`, `verifyDonation` |
| Shelter requests and allocation | `listRequests`, `listPriorities` | `createRequest`, `planAllocation`, `approveAllocation` |
| Deliveries | `listDeliveries`, `getDelivery` | `claimDelivery`, `startPickupJourney`, `confirmPickup`, `updateLocation`, `completeDelivery`, `reportEmergency`, `confirmHandover`, `cancelDelivery` |
| Map and analytics | `getMap`, `analytics` | |

Read-only integration blocks all 18 POST operations in the shared transport,
including allocation preview. Mutation code is present for normal authorized
workflows. The live review covers approved reads. Offline mock fixtures are
separate from the API mode. Map routes can still be labelled simulated from
the API's provenance fields. Landing artwork and vehicle animation are
illustrations.

## Proposals for joint review

- Add authenticated `GET /api/v1/me` returning the backend-authorized
  role and nullable scoped entity ID. Resolve the same issuer/subject grant
  as the protected routes and use standard 401/403 responses and
  `Cache-Control: no-store`. This supports centre and donor donation
  navigation, shelter requests and deliveries, and volunteer assignments and
  availability without inferring roles from token contents or list results.
- Add an audited, authorized receipt-code issuance workflow. Define a
  recipient-only delivery channel and exclude the code from audit and
  ordinary delivery responses. The existing completion UI accepts a code
  issued by an authorized operator. It cannot issue one itself.
- Consider an optional, role-scoped `accepted_quantity` on donation history
  if operators need historical accepted quantities per receipt. The current
  history schema exposes registered quantity and status.

These proposals require shared contract review before any implementation.

## Automated browser verification

With Vite already running in read-only integration mode, run these from
`frontend/`. The YAML parser is installed in an ignored test-only folder.
The app manifest and lockfile do not need changes.

```powershell
npm.cmd install --prefix .step9a-tools.local --no-save --no-package-lock --ignore-scripts yaml@2.8.2
node step9a-browser.mjs
```

Use the dedicated Chrome window to complete one official Cognito admin
login and MFA. The runner takes over after the workspace appears. It
uses an isolated incognito Chrome profile and never attaches debugging
to a personal or existing signed-in browser.

The check follows the ten workspace links and the historical delivery
detail, matches the live dashboard payload and cards to the DynamoDB
baseline, and validates successful GET bodies in the browser against
the generated OpenAPI schemas. It briefly holds completed API responses
to observe the loading state. To exercise refresh without waiting for
token expiry, the runner supplies one synthetic 401 inside the browser.
It then requires a real Cognito token response and a successful live
dashboard retry. The runner blocks operational POSTs independently of
the application's read-only setting.

Only route templates, status codes, validation flags, dashboard counters,
and error counts go into an ignored `.step9a-browser.local/report-*.json`.
The runner does not read tokens, cookies, authorization headers, or
Cognito response bodies. Keep the Vite session running for manual checks.
