# Phase 4.6 | Authentication and workspace access

The previous localhost landing links opened the dashboard because the development configuration selected the public dataset demo. The Cognito entry was only reachable from a protected route in a hosted build. The local development token form was also behind that route or inside the winter journey's request dialog.

The landing page now links to **Sign In**, **Join the Network**, and, in dataset mode, **Explore Dataset Demo**. Sign In and Join share five keyboard-selectable role cards. The cards explain onboarding and do not affect identity. The journey, truck, blanket props and workspace artwork still use the existing assets and components.

## Architecture and sessions

- Cognito uses the existing public browser client and authorization-code flow with PKCE S256, state and nonce. The SPA processes the callback at `/auth/callback`, removes callback parameters and sends the access token to FastAPI. Cognito handles invitations, password setup and MFA. FastAPI validates the access token and looks up its issuer and subject in the approved Users directory. Cognito email, groups and role claims do not grant application access.
- Hosted navigation uses the documented results of scoped GET requests. A successful `GET /volunteer-applications` identifies administrator access, successful `GET /requests` identifies shelter access, and the combination of `GET /donations` and `GET /deliveries` differentiates centre, donor and volunteer access. Forbidden results are expected for unrelated capabilities. An unsupported combination or a failed lookup presents an access message. FastAPI independently checks role and ownership on every request.
- Access and refresh tokens stay in memory. A non-secret tab marker allows a reload of a workspace to start a fresh Cognito authorization request. The hosted cookie may restore the login. If the cookie has expired, Cognito can request credentials again. The configured classic hosted UI does not support managed login's `prompt=none`. [Cognito authorization endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)
- The API client serializes refresh, replaces rotated credentials and retries a 401 once with the original idempotency key. A second 401 clears the session. A 403 surfaces the denial without refreshing. Logout clears access, cancels protected requests and unmounts private views. Cognito logout also attempts refresh-token revocation and clears the hosted browser session.
- Local FastAPI uses short-lived development JWTs. The frontend validates the token with an authenticated dashboard request before opening a workspace. The signed local role and entity ID guide navigation after validation. Local tokens are cleared on expiry, logout or reload.
- The public dataset demo uses only same-origin fixtures and the existing synthetic shelter-request scenario. A configured connected build uses its API base URL and has no fixture fallback. Snapshots, weather and movement in the demo are synthetic.

## Workspace access and v1 endpoints

Paths in the table are relative to `/api/v1`. Every protected request uses `Authorization: Bearer <access-token>` (or a local development JWT). Every POST sends an `Idempotency-Key`. `GET /health` is public and `GET /dashboard` is available to authorized roles through the shared dashboard.

| Role | Joining and landing workspace | Additional scoped operations |
| --- | --- | --- |
| Administrator | Operator invitation and approved admin binding. Opens Dashboard. | GET /centres, /shelters, /volunteers, /volunteer-applications, /donations, /requests, /priorities, /deliveries, /deliveries/{id}, /map, /analytics. POST /centres, /shelters, /volunteer-applications/{id}/review, /volunteers/{id}/availability, /donations, /donations/{id}/verify, /requests, /allocations, /allocations/approve. Delivery confirmation, emergency, handover and cancellation use the delivery endpoints below. |
| Donor | Operator invitation and donor binding. Opens Donations. | GET and POST /donations. History and verification status are scoped to the donor subject. A donor who wants to volunteer can open Volunteers and POST /volunteers/apply. |
| Volunteer | Submit an application after invitation and initial donor access. An administrator reviews it, then a directory operator binds the approved volunteer account. Opens Volunteers. | POST /volunteers/apply and /volunteers/{id}/availability. GET /deliveries and /deliveries/{id}. POST /deliveries/{id}/claim, /start, /location, /emergency or /cancel when the record and state permit it. |
| Shelter | Operator invitation and assigned shelter ID. A new shelter can register for verification. Opens Shelters. | GET and POST /shelters and /requests, GET /priorities and scoped deliveries, POST /deliveries/{id}/complete. Request history shows the backend-calculated priority separately from reported urgency. |
| Collection Centre | An administrator creates the facility and an operator assigns a representative's binding. Opens Collection centres. | GET /centres for own available and reserved stock. GET and POST /donations, POST /donations/{id}/verify, GET /deliveries and /deliveries/{id}, POST /deliveries/{id}/pickup. |

Administrator delivery actions are `POST /deliveries/{id}/pickup`, `/complete`, `/emergency`, `/handover` and `/cancel`. Volunteers can report an emergency and see delivery progress. Physical pickup confirmation belongs to the centre or an administrator, and handover confirmation belongs to an administrator.

## Application and verification limits

The existing application form sends synthetic personal and contact details, coordinates, vehicle type, capacity and fictional `DEMO-` verification references. The response supplies the application ID and pending status. Administrators can approve or reject through the queue. Applicants must contact their coordinator with their receipt ID for a later decision. The v1 API has no applicant status lookup, self-profile endpoint, binding-management endpoint, document upload, public account sign-up, or shelter approval endpoint. New shelters remain pending verification until the team authorizes them through its existing process. Hosted volunteers must use their operator-provided volunteer ID for availability.

A reviewed `GET /me` contract would let the frontend replace capability discovery with one backend-authoritative role/entity response. The current implementation uses the frozen v1 contract.

## Configuration and manual review

1. **Demo.** Run `npm.cmd run dev -- --host localhost --port 5173 --strictPort` from `frontend` with `VITE_USE_MOCKS=true`. Open the three landing entries, select all five cards, and explore the dataset dashboard without credentials.
2. **Local FastAPI.** Use the backend team's synthetic SQLite configuration with `APP_ENV=development`, `AUTH_MODE=local`, simulated routing, an ignored local signing secret, and CORS for the exact Vite origin. Set `VITE_USE_MOCKS=false` and `VITE_API_BASE_URL=http://localhost:8000/api/v1` in the frontend's ignored development settings, with Cognito settings absent. Issue tokens from the repo root with `python -m backend.app.dev_token admin`, `donor`, `shelter S001`, `centre C001` and `volunteer V001`, substituting authorized synthetic entity IDs if needed. Sign in independently with each token. Verify the landing workspace in the table, try `#map` with each non-admin token and sign out between accounts. Reloading a local workspace requires entering a token again.
3. **Volunteer review.** Sign in as a donor, open Volunteers and submit a synthetic application. Save the pending receipt ID. Sign in as an administrator, open Volunteers and review that ID. Test availability/deliveries separately with an approved volunteer account. In hosted mode the directory operator must also verify the new volunteer record and update the binding.
4. **Hosted.** The ignored `.env.hosted.local` contains the documented configuration keys. Run `npm.cmd run dev -- --mode hosted --host localhost --port 5173 --strictPort` from `frontend`. Ask teammates to confirm the approved deployment/API and provide five invited synthetic accounts with working MFA and approved Users bindings. Have an operator test an invited account without an approved grant as well. Complete the sign-in, reload an open workspace, check restricted URLs, and sign out of Cognito. Verify authorize, callback exchange, refresh rotation and logout against the actual pilot separately.

| Setting | Required value |
| --- | --- |
| VITE_USE_MOCKS | false for connected modes |
| VITE_API_BASE_URL | Approved FastAPI origin with /api/v1 |
| VITE_COGNITO_ISSUER | Exact approved regional pool issuer from the Issuer output |
| VITE_COGNITO_CLIENT_ID | Public client ID from ClientId, with no client secret |
| VITE_COGNITO_BASE_URL | HTTPS HostedBaseUrl output |
| VITE_COGNITO_REDIRECT_URI | Registered SPA origin plus /auth/callback |
| VITE_COGNITO_LOGOUT_URI | Registered SPA origin plus / |
| VITE_COGNITO_SCOPES | openid email blanket-run/access |
| VITE_AWS_REGION and VITE_COGNITO_USER_POOL_ID | Informational handoff values. The frontend uses the issuer, which identifies the region and pool. |

Deployments must serve the SPA on the callback path and allow the exact frontend origin in FastAPI CORS. The API must use the same pool, app client and API scope, with the approved Users directory grants. No Cognito identifiers, test credentials or tokens are included here.

## Files

- Entry and navigation. `App.tsx`, `Landing.tsx`, `Landing.css`, new `NetworkAccess.tsx`, `NetworkAccess.css` and `workspaceAccess.ts`.
- Sessions and scoped workflows. `api.ts`, `hostedSession.ts`, `Donations.tsx`, `ShelterRequest.tsx` and `VolunteerManagement.tsx`.
- Verification. `test_workspace_access.mjs`, `test_network_browser.mjs`, this report, screenshots and protected-file SHA-256 evidence.

## Test results and evidence

| Check | Result |
| --- | --- |
| Frontend lint and production build | Passed. Vite reported the 500 kB size advisory for the existing winter journey bundle. |
| Frontend Node tests | 26 passed, including the five hosted capability combinations, a missing grant, API failure and role-based map access. The hosted results use offline responses. |
| Frontend dataset tests | 8 passed. |
| Shared contract tests | 6 passed. |
| Backend tests | 170 passed using installed test dependencies. The suite includes local-auth, offline Cognito authorization, ownership and core delivery/allocation regressions. |
| Headless Edge and local FastAPI | The public demo links and mock-only access, five-card selection, invalid token feedback, all five default workspaces, non-admin deep links, logout, local reload and volunteer submission/approval passed. The browser used disposable synthetic SQLite data. |
| Live AWS Cognito | Pending. Requires approved pilot users and API access. Hosted authorization code exchange, MFA, restoration, rotation and hosted logout remain unverified in AWS. |

Screenshots from Edge

- [Sign In on desktop](phase46-sign-in-desktop.png)
- [Join the Network on mobile](phase46-join-mobile.png)

The 127 protected files had identical SHA-256 fingerprints before and after. Both manifests hash to `88D079C288B9D578558FBB99C84A04DF9AB807A6D21369FBF077EF4E1D76923E`. Protected-path Git status also matched, including the pre-existing backend changes, with snapshot hash `5D68D6B08375416274175C1115C32783D9DB507ECEFF52209D2E4FD16C8542EA`.

- [Protected hashes before](.phase46-protected-before.txt) and [after](.phase46-protected-after.txt)
- [Protected Git status before](.phase46-status-before.txt) and [after](.phase46-status-after.txt)
