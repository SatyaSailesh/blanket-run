# Step 9C public demo and secure operations

## Local review

Run `npm.cmd run dev -- --mode integration --host localhost --port 5173 --strictPort`
from `frontend/`. The landing page offers **Explore Demo** and **Secure
Operations Login**. The direct paths are `/?mode=demo#dashboard` and
`/?mode=secure#dashboard`. Only the second uses Cognito and the live API.
Use the public Cognito settings in the [secure handoff](LOCAL_AWS_INTEGRATION.md).

Public Demo shares the original landing and workspace components. It loads
a copy of six authoritative, frontend-safe fixture exports: centres, shelters,
volunteers, donations, requests and deliveries. The baseline contains 20
centres, 50 shelters, 100 volunteers, 500 donations, 110 requests, 5,000
available blankets and 1,000 previously delivered. Historical exercise
files are separate from active records. The demo simulates new emergencies
through the delivery action instead of importing those exercises as incidents.

Each browser document holds an independent in-memory ledger. Role and entity
selection change the demo viewpoint in that document. Visiting Secure
Operations or reloading discards the demo ledger. **Reset Demo** restores
the original fixtures after an explicit confirmation. There are no demo
session cookies or persistent storage writes. Use fictional details in forms.

## Suggested walkthrough

1. In **Donor**, choose a centre and register a fictional donation. It
   appears as pending, and stock is unchanged.
2. Switch to **Collection centre**. The selector suggests the pending
   donation's centre. Verify receipt and check the centre inventory.
3. In **Shelter**, submit a request for uncovered demand using the selected
   synthetic profile. The request shows all five priority factors.
4. In **Administrator**, open Allocation, select the shelter and preview
   the new request. Review available stock, assigned capacity and
   simulated distance and time. Approve to reserve and create assignments.
5. In **Volunteer**, select the assigned volunteer, open the new delivery,
   accept it and start the pickup journey.
6. In **Collection centre**, open the same delivery and confirm the exact
   pickup quantity. The ledger moves the blankets into custody.
7. In **Shelter**, confirm the exact receipt with visibly labelled practice
   code `900009`. The administrator can review updated inventory and impact
   in Dashboard, Analytics, and the Operations Map.

Use **Inventory reconciliation and demo exercises** in the admin panel
to constrain a larger preview to one trip or advance the simulated clock
31 minutes. Advancing releases overdue pre-pickup holds once and preserves
collected stock in custody. In a post-pickup emergency, report the issue
as the assigned volunteer or admin, then confirm the exact physical handover
as admin using an available backup volunteer ID and the practice code.

The simulator uses fixed v1 priority weights and thresholds. Waiting time
advances in whole minutes. Seed exports omit private urgency, so existing
requests use the exported urgency factor when present and a medium fallback.
The simulated planner chooses maximum feasible quantity first, then lower
estimated simulated time per blanket, then stable IDs. Distance is air
distance over both legs and time is a simple estimate. Neither is actual
road routing. This local copy-and-commit adapter tests logical conservation
and stale plans. It does not model distributed concurrency or prove DynamoDB
transaction behavior.

## Boundaries and limitations

- Public reads and writes go directly to the in-memory adapter. The
  adapter has no fetch, Cognito session, AWS SDK, or credential inputs.
  Secure mode cannot use the demo role selector or demo data. Its live
  write guard stays enabled.
- New demo centres start at zero stock and receive inventory through
  verification. Volunteer approval is a local workflow with fictional
  references, without document uploads. Shelter self-registration can
  remain pending because v1 has no shelter approval operation.
- Donations fund a pooled inventory. Individual donor-to-delivery
  attribution is unavailable. Verified count and receipt status are
  supported. The existing API does not expose accepted quantities in history.
- Public receipt and handover codes are exercise inputs, not security
  credentials. Replays and repeats are rejected or return the original
  result according to the demo action key. The live code handling is unchanged.
- Simulated positions are explicitly labelled, and the demo map never
  invokes Amazon Location or renders an unapproved provider overlay.

## Optional public AWS metrics proposal

For joint contract review only, consider a public GET returning a coarse,
dated snapshot with total blankets delivered, active centre count and data
provenance. Omit IDs, coordinates, user inputs, identities, detailed timestamps
and small drilldowns. Define an additive response schema and separate
allowlisted read permission. Prefer a periodically generated aggregate
served from cache with a documented freshness window and per-client
throttling. Repeated traffic should never trigger full operational table
scans. Review cache, Gateway and compute request costs, cache misses,
abuse monitoring and a disable switch before deciding to deploy. Public
demo values remain labelled synthetic.

## Verification and deployment checklist

The local review passed 31 Node frontend tests, eight Python frontend fixture
tests, six shared contract tests, ESLint, TypeScript and the integration build.
An additional check validated successful responses for all 31 simulator
operations against OpenAPI. The build emitted the existing large winter
journey chunk warning. A targeted bundle scan found no AWS access-key,
session-token variable, private-key or local JWT secret patterns.

Chrome exercised all five role views and a donation-to-delivery journey.
The sample added 20 verified blankets and delivered 10. Final values were
5,010 available and 1,010 delivered. It observed the loading state, donor
empty state, rejected receipt code and successful retry, keyboard role
selection, map and analytics navigation, 390px mobile layout, and both
cancelled and confirmed resets. Across the instrumented public walkthrough
there were zero external fetches, operational API fetches or browser
application errors. Secure Operations opened the Cognito sign-in gate.
A fresh live MFA session was outside this run. Step 9A records the earlier
authenticated AWS verification.

### File review

- Demo model and mode boundary: `src/publicDemo.ts`, `src/demoSession.ts`,
  `src/api.ts` and `vite.config.ts`.
- Entry and reused workspace: `src/App.tsx`, `src/Landing.tsx`,
  `src/DemoConsole.tsx`, `src/DemoConsole.css`, `src/Allocation.tsx`,
  `src/Donations.tsx` and `src/DeliveryControls.tsx`.
- Local verification and handoff: `test_public_demo.mjs`,
  `step9c-browser.mjs` and this document.
- The checkout also contains earlier Step 9A visual and read-only changes
  in `src/Landing.css`, `src/Deliveries.tsx`, `src/ShelterRequest.tsx`,
  `src/VolunteerManagement.tsx`, `test_allocation.mjs`,
  `LOCAL_AWS_INTEGRATION.md`, `STEP_9A_EVIDENCE.md` and `step9a-browser.mjs`.

### Deployment checklist

- Confirm the target static deployment serves both entry URLs and the
  registered Cognito callback. Agree the exact HTTPS origin separately
  before requesting AWS configuration changes.
- Build with only the approved public API and Cognito settings. Keep live
  writes disabled. Check the bundle for credential patterns and confirm
  anonymous navigation emits no live API or authentication requests.
- Use the review screenshots generated by `node step9c-browser.mjs` in
  the ignored `.step9c-evidence.local` folder. This script uses installed
  Chrome and never signs in.
- Review the simulator and visual changes with both developers before
  publishing. Configure a separate disposable backend target before
  any controlled live write test. No deployment or shared contract update
  is part of this review.
