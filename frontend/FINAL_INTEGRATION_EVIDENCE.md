# Final integration verification

## Release inputs

- Frontend: 4863d903669ebfd3e0e27130a3cbd6142d8d221d.
- Backend: f82da216f93dd4a421e39ece89b08578461c013b.
- Reviewed fallback: ca2b664e5f90d5f67fcfc5496bde40b9835b7805, also pinned locally at rollback/hackathon-ca2b664.

The integration keeps the winter landing page, role access screen, animated
workspace and directory layouts. Explore Demo opens the browser-local
ledger. Its five roles share one synthetic workflow in the current tab.
Secure Operations uses the existing Cognito client and scopes navigation from
access the API grants. The client rejects mutations before sending requests.

## Verification

- 175 backend regression tests, 44 DynamoDB Local tests, 35 frontend Node
  tests, eight fixture tests, and six shared contract tests passed. Lint,
  TypeScript and the production build passed. Vite reported a bundle-size
  warning for Three.js. The frozen OpenAPI file, generated
  frontend contract and authoritative datasets match the fallback.
- The public browser walkthrough exercised all five roles from donation
  registration and verification through request, reservation, pickup and
  confirmed receipt. An invalid receipt was rejected. The workflow ended at
  5,010 available and 1,010 delivered in the synthetic ledger. Cancelling
  reset preserved those results, and confirming reset restored the baseline.
- Desktop, 390px mobile, keyboard role switching, fixture loading, map and
  analytics passed. The public browser run recorded zero API requests,
  external fetches or JavaScript errors. The separate workspace browser suite
  passed for all five dataset and disposable local SQLite workspaces.
- The signed-out workspace exposed the Cognito entry and confirmed
  Authorization Code with PKCE S256, state and nonce. The browser intercepted
  the authorization navigation before sign-in. The existing deployed API
  returned HTTP 200 on health and HTTP 401 on anonymous dashboard access.
  An authenticated MFA session was outside this run.
- No AWS configuration, deployment or record changes were made. Local
  screenshots, ignored environment files and compiled assets stay local.

## Volunteer and map issue checks

- The donor dashboard now links to Volunteer Applications. A synthetic
  submission used a `DEMO-` contact, a valid Delhi coordinate, and fictional
  verification and licence references. The first attempt showed a useful
  document error, and an out-of-range coordinate showed a latitude error.
  The corrected application received `APP-D001`, appeared in the admin queue,
  and was approved with that same application ID in the isolated browser demo.
- The synthetic baseline has 170 distinct centre, shelter and volunteer
  coordinates around Delhi. A far-away valid point can widen the previous
  fit enough to visually compress the local records. The map now keeps the
  regional view, offers Fit all records for outliers, and groups overlapping
  points into numbered markers. Selecting a group reveals each record.
  Active delivery markers remain individually selectable. A mobile browser
  check showed 171 positioned records as 18 markers, verified access to
  individual records, and recorded zero external requests or browser errors.

## Local review

Start Vite from frontend with the ignored integration settings:
npm.cmd run dev -- --mode integration --host localhost --port 5173 --strictPort

The local review URL is http://localhost:5173/. The public demo needs no
configuration. Secure Operations requires the previously approved public
Cognito and API settings with VITE_READ_ONLY=true. Use the Amplify hosting
plan to prepare the release with its final HTTPS origin after approval.
