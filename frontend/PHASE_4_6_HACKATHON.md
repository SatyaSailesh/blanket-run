# Phase 4.6 hackathon update

Judges can open the local dataset demo, select any of the five role cards and choose **Continue to Demo Workspace** without entering credentials. **Change demo role** returns to the chooser. The cinematic landing, winter artwork, inventory visuals and existing workspace components are reused. The role entry transition respects reduced-motion settings.

## Dataset workspaces

| Role | Working with shared synthetic fixtures | Actions shown for exploration |
| --- | --- | --- |
| Administrator | Dashboard, collection centre and shelter directories, volunteers, donations, allocation queue, delivery history, Operations Map and dataset analytics | Facility forms and volunteer availability. Application review and allocation mutations require the API. |
| Donor | Fictional donor history and donation status | Donation registration form with submission disabled. |
| Volunteer | Application and availability screens, completed assignments for the sample volunteer and delivery details | Application submission, availability changes and emergency reporting require the API. |
| Shelter | Sample shelter details, request history, eligible priority records, and scoped delivery history | The existing practice blanket request works with synthetic demand. It resets with the fixture server. Shelter registration is a preview. |
| Collection Centre | Sample centre inventory, centre-specific donations, and delivery details | Verification and pickup require eligible records and a connected workspace. The fixture donations and deliveries are historical. |

Run `npm.cmd run dev` from `frontend` with `VITE_USE_MOCKS=true` and no API base configured, then follow **Explore Dataset Demo**. The fixture server serves same-origin requests on loopback. For an optimized local review use `npm.cmd run build -- --mode demo` followed by `npm.cmd run preview`, with the same fixture settings.

## Connected hackathon mode

Set `VITE_CONNECTED_DEMO=true` and `VITE_API_BASE_URL` to the approved isolated HTTPS demo API ending in `/api/v1`. The frontend uses the configured REST base and omits credentials for the public health request. A configured API takes precedence over fixture mode. A failed or denied API request stays visible in connected mode.

Direct checks against the configured AWS endpoint returned HTTP 200 and contract version 1.0.0 for `GET /api/v1/health`, and HTTP 401 for an anonymous `GET /api/v1/dashboard`. The health response had no `Access-Control-Allow-Origin` value for `http://localhost:5173`. The successful health request establishes deployed API reachability. Browser access from that origin and credential-free operational access remain unverified.

The repository's OpenAPI v1 applies Bearer authentication to protected operations. FastAPI's `current_user` requires one authorization header and a provider-resolved principal. `AUTH_MODE=disabled` uses a provider that rejects identities, and the checked-in Lambda runtime requires Cognito. Removing a Gateway authorizer alone leaves the FastAPI identity requirement in place.

For connected judge access, the backend and AWS owners need to provide the isolated synthetic API URL, the permitted frontend origin and the approved browser-to-server identity handoff. The handoff must give the server a trusted role and subject for each of the five experiences, plus an owned entity ID for centre, shelter and volunteer. Confirm how the browser starts and ends the demo session and which existing endpoints the server allows for each role. The isolated deployment must keep all reads and writes in synthetic demo storage and preserve server role and ownership checks. Until the handoff exists, connected mode checks health and gates protected operations.

## Authenticated mode

Use the existing Cognito configuration with `VITE_CONNECTED_DEMO` unset. Production workspace navigation still follows authenticated backend permissions. The local FastAPI development JWT flow remains available in development. Neither flow uses the dataset role selection to determine permissions.

## Verification

- Frontend lint and production build passed. Vite emitted the existing winter journey bundle size advisory.
- The 27 Node tests and 8 Python fixture tests passed. Coverage includes existing REST calls and idempotency retry, fixture ownership, and connected demo health requests with no role header, credentials or fixture fallback.
- Headless Edge passed all five credential-free dataset entries and all five local FastAPI workspaces, plus restricted navigation, logout, and volunteer application and review.
- Direct AWS HTTP verification reached the health endpoint and confirmed anonymous dashboard denial.
- SHA-256 fingerprints and Git status for all 127 protected files matched the original Phase 4.6 baseline.

## Files updated in this pass

- Mode, entry and workspace navigation — `vite.config.ts`, `blanket-run.env.example`, `src/api.ts`, `src/App.tsx`, `src/Landing.tsx`, `src/NetworkAccess.tsx`, `src/NetworkAccess.css`, `src/workspaceAccess.ts`.
- Dataset workspace views — `src/Allocation.tsx`, `src/Deliveries.tsx`, `src/Donations.tsx`, `src/FacilityRegistration.tsx`, `src/VolunteerManagement.tsx`.
- Verification and evidence — `test_workspace_access.mjs`, `test_network_browser.mjs`, this report, and the [desktop](phase46-demo-entry.png) and [mobile](phase46-demo-mobile.png) screenshots.
