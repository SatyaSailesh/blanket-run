# Phase 4.5 operations regression audit

Compared the working tree with local commit `f314e0e` (Implement Blanket Run frontend workflows and cinematic UI enhancements), the last frontend commit before the role chooser. All ten operation page modules and their v1 read and mutation paths remain present. Emergency reporting and custody recovery belong to Delivery details and the Operations Map, as in Phase 4.5.

The dataset demo previously opened as Administrator. Role selection had defaulted to Volunteer, so users who continued with the default saw a smaller menu. Initial role selection also replaced the requested page with the role home, and refreshes forgot the dataset role. The demo now preselects Administrator, opens an authorized bookmarked page with its filters intact, and retains the selected demo role for the browser tab. Change demo role clears that selection. Production and local auth sessions continue to use their own identity.

## Before and after

| Feature | Phase 4.5 | Current access and comparison |
| --- | --- | --- |
| Dashboard and original statistics | Default dataset entry with inventory, centre, shelter and volunteer counts, pending requests, unmet demand, active deliveries, received blankets and emergencies | Administrator default restored in the chooser. All roles can open their aggregate dashboard. Counts and totals still come from GET /dashboard, with the fixture server deriving the demo response from the selected exports. |
| Collection centre directory and inventory | Admin directory and centre-scoped directory with stock, search, registration and donation history | Admin sees the full authorized list. Centre accounts see their assigned centre. Admin registration still sends POST /centres. The dashboard retains stock share, available, reserved, in-transit and received totals. Centre inventory and donation-history links remain accessible. |
| Shelter directory and registration | Admin network directory and scoped shelter records, including age bins, demand, contacts and filmstrip | Admin sees the full authorized list. The shelter role uses its scoped records, including in the dataset demo. The request link is available on both. Administrator and shelter registration still use POST /shelters. |
| Donations and verification | Admin, donor and centre histories and authorized submissions in local API mode | Same role-scoped histories in API mode. Admin and centre can verify physically received donations. Centre directory links preserve the centre filter. The dataset shows fictional history and previews the form. |
| Shelter requests and priority scores | Admin/shelter records, request creation and backend-calculated priority. Dataset practice flow scoped to one fictional shelter | The same history and priority fields remain. Admin chooses a shelter to view its history. Connected creation still uses POST /requests. Dataset shelter can submit the existing in-memory practice request. Exported unscored records remain identified as such. |
| Volunteers and approval | Admin directory, application review and availability. Authenticated accounts could apply and volunteers could update their own availability. | Admin retains the complete directory, filmstrip, application queue, approval/rejection and availability. Every authenticated role retains the application form. Availability is shown for administrators and volunteers. Hosted volunteer availability still takes the approved volunteer's ID because the contract has no self-profile endpoint. |
| Allocation | Admin preview and reservation approval, shelter priority reads | Same /priorities, /allocations and /allocations/approve calls. Admin retains planning and approval on the API. Shelter sees its priority and open requests. Dataset admin retains the exported priority queue. |
| Deliveries and tracking | Admin management and assigned records for centre, shelter and volunteer. Detail, timeline and route with eligible lifecycle actions. | Same role and state gates for claim, start, pickup, reported position, receipt and cancellation. Delivery deep links retain the delivery ID. The newer route drawing uses the existing geometry. Dataset deliveries represent completed history. |
| Emergencies and handover | Eligible emergency action on deliveries, custody/handover and emergency map filter | Same authorized actions and map filter. In-progress controls require an eligible real or disposable local API delivery. The dataset history has no active deliveries to mutate. |
| Operations Map | Admin coordinate map, markers, filters, selected details and links to deliveries | Still available to admins for both data sources. A freshly allocated local delivery produces an active marker. Other roles cannot open the map. |
| Analytics | Admin snapshot charts and aggregate counts. Fulfilment, confirmed-distance and conflict metrics connected to the API. | Same charts and source rules. The fixture charts use the exported snapshot. API-only fulfilment metrics require an authenticated administrator. |

Paths in the matrix are relative to `/api/v1`. The previously supported local development token flow remains on the sign-in screen. The hosted admin can now reach Donations, Shelter Requests and Allocation through the same admin navigation once the backend authorizes the account. The original hosted branch hid these links.

## Data sources and remaining limits

- **Credential-free dataset demo.** All ten administrator pages open with the shared synthetic exports. Role cards change the view of those fixtures. Only the scoped in-memory shelter practice request can be submitted. Phase 4.5 already required a connected API for donation writes, facility and volunteer mutations, allocation approval and delivery/emergency actions.
- **Local FastAPI.** Disposable synthetic SQLite and the existing development credentials support the full v1 workflow with server permissions and ownership checks.
- **Deployed API.** The configured URL returned HTTP 200 with contract version 1.0.0 for health and HTTP 401 for the anonymous dashboard check. A connected credential-free workspace still requires the backend team to provide an isolated demo identity. No authenticated AWS account was available for this regression run.

## Implementation scope

Updated `src/App.tsx` and `src/NetworkAccess.tsx` for dataset navigation, expanded `test_network_browser.mjs`, and corrected dataset entry instructions in `README.md`. The landing page, truck animation, styling additions, API contracts, business operations and permissions remain as they were at the start of this audit.

## Verification results

- Headless Edge passed all ten Administrator navigation items and the assigned items for each of the five roles in both the dataset demo and local FastAPI. The dashboard counters and directory totals matched the dataset response. The browser also checked stock share, filmstrips, filtered donation bookmarks, role persistence on reload, and admin-only deep links.
- The browser submitted a donation, verified it as the assigned collection centre, and confirmed the backend stock increase. It submitted a shelter request, checked its backend priority, previewed and approved an allocation, located the resulting delivery marker, opened Analytics, and submitted an emergency from the delivery detail. It also submitted and approved a volunteer application. These writes used a disposable local SQLite database.
- Production build, lint, 27 frontend tests, 8 fixture tests, 6 shared contract tests, and 51 targeted backend tests passed. The build retained the existing winter journey chunk and its size advisory.
- All 127 protected file fingerprints and 39 landing and asset fingerprints matched the recorded baselines. HEAD remained at f314e0e.
