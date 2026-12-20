# Local compatibility pass

- The development profile uses the labelled dataset demo without an API URL or Cognito. The existing hosted settings are in a separate ignored mode profile. No cloud calls, backend edits, or dataset writes were made.
- Compared the downloaded FastAPI router and shared OpenAPI. All 31 path, method, operation ID and role declarations matched. The backend exporter verified all nine dataset files in check-only mode.
- Corrected the demo map to return active deliveries only and filtered priority rows to shelters with eligible open requests. Historical delivery details now use their documented ID endpoint in the mock. The dashboard continues to count delivered history, and the volunteer profile displays the exported assignment ID.
- Added role- and state-specific delivery controls for the existing v1 actions. Delivery mutations go through the centralized client with idempotency keys. The seed history is read-only in the demo, and confirmation codes and routing decisions remain server responsibilities.
- Lint, production build, 23 Node checks, eight fixture checks and 25 local backend tests passed. Chrome verified the dataset workspace and local role-scoped navigation at widths from 320 to 1440 pixels. A separate browser run against disposable local FastAPI and SQLite verified donation receipt and inventory refresh, shelter request creation, allocation approval, delivery detail and a pre-pickup emergency submitted through the new control.

# Inventory refinement and backend integration

- Inspected remote `feature/backend` at `bfd8daeea4ba59916d1312ae77a40f09b8edda9e`. Application modules and all nine dataset exports matched the local files. Local deployment artifacts differ from the remote; no backend or dataset files were edited. The backend exporter passed in `--check` mode.
- Kept the Three.js road journey and truck transitions. The cargo doors now reveal stationary black wool stacks with subtle bump texture. Removed all flying blankets and the rolling box. The dashboard uses a static reference-derived relief image and shows stock, unmet demand and confirmed deliveries as separate API values.
- Added donation registration, verification and history using the generated v1 operations. Added the Cognito browser session adapter with code and PKCE, memory-only credentials, access-token refresh and logout. Hosted navigation uses authenticated or scoped reads because v1 supplies no authoritative role-discovery route.
- The real local FastAPI run used a newly initialized, disposable SQLite database. The shared datasets did not change. Deployed AWS initialization and hosted authentication still require approved public environment settings and an enrolled test identity.
- Chrome exercised development authentication, a donor registration and centre receipt, refreshed dashboard inventory, a shelter request, allocation and delivery reads, and mobile inventory layout against the real local API. The API returned the expected 401, 403 and 409 responses. Chrome also rendered the photographic inventory and the stationary black cargo with WebGL. All 25 selected backend management, allocation and delivery-lifecycle tests, 21 frontend Node tests and seven fixture tests passed. Lint, production build and whitespace checks passed. Vite still warns about the lazy Three.js bundle size.

# Operations workspace redesign

- Introduced a responsive operations sidebar, a stock-led dashboard using the existing winter artwork, and warm surfaces shared by directories, allocation and deliveries. Preserved the cinematic landing, shelter request and interactive inventory sample.
- Promoted the shelter and volunteer filmstrip to illustrated profiles using existing ID-based illustrations and the authorized directory responses. The list and search are still available. Filmstrip selection supports the arrow keys, and shelter profiles show the six population bands.
- Centre and shelter accounts can open their corresponding server-scoped directory. Route details identify their source using the v1 route field. The demo remains explicitly labeled. No backend files, generated contracts or dependencies changed.
- Production build, lint, 20 Node tests and seven Python fixture tests passed. Chrome covered the dashboard, stock share, directory search, thumbnail and keyboard selection, focus, age bands, contacts, delivery details and allocation at 320, 390, 768 and 1440 px. API interception verified the centre and shelter navigation and bearer-token reads. Live API behavior still needs integration verification.

# Phase 2A · Shelter request

- Preserved the sticky winter journey, chapter layout, dashboard handoff and existing operations screens. Kept the licensed off-white articulated cargo truck, distant alpine matte, wet road and atmospheric lighting for the supplied reference. Added a snow-covered alpine porch to the shelter and strengthened snowy verges near arrival.
- Clicking the truck or using the Delivery chapter button opens the request experience. The existing scene closes in, opens the truck doors, reveals cargo, launches folded wool blankets and rolls a 3D cardboard box into view. The cabin has a procedural volunteer driver. A confirmed receipt closes the box and doors and sends the truck onward. Keyboard, reduced-motion and static fallback access use the same form.
- The form reads the authenticated shelter's record and open requests, shows population and stock data, and submits the four contract fields. It refreshes on conflict, reuses the original intent for retries after an uncertain response and displays the returned ID and status after confirmation. A separate loopback-only Vite shelter demo uses the shared exports and holds practice writes in memory. The admin snapshot keeps its original behavior.
- Lint, production and demo builds, all 20 Node tests, all seven Python fixture tests and `git diff --check` passed. Headless Chrome verified the live canvas, truck raycast and keyboard activation, a demo receipt, Escape and focus return, a 360 px reduced-motion layout, forced WebGL failure and the dashboard handoff. An intercepted API run verified the scoped development connection, request payload, refresh on 409 and same-key retry after 503. The build still reports a 590 kB minified lazy Three.js chunk.
- All changes are frontend-owned. Production sign-in, a run against the team's live API, and physical-device visual and performance review remain pending.

# Photographic rendering checkpoint

The existing scroll distance, articulated wheels, camera tracking, chapter text and second-screen dashboard link remain in place. The browser preview now uses the same locally hosted PBR ground materials, textured woodland, HDR environment and atmospheric lighting from the opening to the shelter. The road has a gentle grade, blended snow shoulders and a connected forecourt at each stop. The commercial van retains its branding and gains a painted clearcoat finish.

- Before and after screenshots were captured from the running app at 1100 × 760 CSS pixels. The baseline used SwiftShader. The final screenshots used the hardware-rendered production preview. [Previous forest drive](artwork/winter-render-review/before-forest-drive.jpg), [upgraded forest drive](artwork/winter-render-review/after-forest-drive.jpg), [opening](artwork/winter-render-review/after-hero.jpg), [shelter](artwork/winter-render-review/after-shelter.jpg).
- The browser loaded 10.61 MB of journey scenery, decoder and van assets on a cold local run. The representative frame used 392 draw calls and 653,365 submitted triangles after merging the building mesh batches and culling woodland sectors. The initial version of this asset pass measured 531 draw calls and 851,187 triangles at the same chapter.
- The production preview in headless Chrome recorded 76 animation frames over 2.10 seconds on Intel Iris Xe through ANGLE/D3D11, approximately 36 fps. SwiftShader recorded two renderer frames over 2.50 seconds at a 629 × 440 adaptive canvas buffer. This is one desktop GPU sample. Other physical devices remain unverified.
- Production build, lint, the 19 Node tests and seven Python tests passed. Browser checks passed forward and reverse truck travel, wheel rotation, rear branding, a 360 px layout, reduced motion and the dashboard handoff.
- Asset sources, licenses and local files are recorded in [ASSET_REGISTRY.md](ASSET_REGISTRY.md). The forest and surface detail are improved. Shelter interiors remain textured approximations and wet-road highlights use HDR and local light reflections. This visual checkpoint is for review.

# Phase 1 • Foundation and architecture

Branch feature/frontend. Local changes only. Awaiting explicit Phase 2A approval.

**Current handoff** — The shared dataset integration below supersedes all earlier fixture generation and count decisions. The remaining entries are a history of intermediate builds.

## Phase 1 shared dataset integration

Inspected all ten files under datasets/ and compared them with origin/feature/backend at be3586f. Contents matched after normalizing line endings. No fixture was edited. The directory is currently untracked on feature/frontend. A fresh checkout needs the backend team's shared export at repository-root datasets/ for local demo mode.

- Removed the frontend operational record generator. mock/fixtures.ts reads only the seven API exports and derives the dashboard using the same status groups as the backend. The computed object matches dashboard.json exactly. The mock health response uses the OpenAPI version. The assembled admin map retains original locations, delivery positions and status, including completed history. Historical positions must never be shown as active trips.
- The current export has 20 centres, 50 shelters, 100 volunteers (80 available), 500 verified donations, 110 requests (100 fulfilled and 10 pending) and 100 delivered trips. There are 6,000 verified blankets, 1,000 picked up and received, 5,000 available and zero reserved. Open requests cover 150 of the 3,460 unallocated blankets. Priorities are unscored. No active deliveries or emergencies are reported. The 200 need observations and 20 exercises are offline references only.
- mock/server.ts and vite.config.ts restrict the local synthetic admin simulation to same-origin reads on loopback. The mock header identifies a local simulation and grants no production access. No exported JSON is bundled. The client requests the selected operation through src/api.ts and src/reads.ts. src/demo.ts now contains QA scenarios only. The previous independent examples are no longer imported. Real mode uses the configured API only.
- src/App.tsx, src/Directory.tsx and src/App.css label the admin demo, defer rendering contact details until opened and bind the volunteer and shelter Filmstrip thumbnails to stable record IDs. The visible window is bounded. Counts, names and selections follow authorized data. Existing artwork, motion and real 3D rendering are preserved. The full cinematic transitions and profile work remain in Phase 2B.
- Updated test_collections.mjs, test_demo.py, README.md, FRONTEND_CREATIVE_SPEC.md section 28, ASSET_REGISTRY.md, NEXT_STEPS.md and this checkpoint. Added test_mock_server.mjs. No dependency changes for this integration.

### Verification of the shared export

| Check | Result |
| --- | --- |
| npm run build and npm run build -- --mode demo | Passed. Three.js lazy chunk warning remains at 533.35 kB minified, 131.91 kB gzip. |
| npm run lint | Passed. |
| node --test test_collections.mjs test_mock_server.mjs | 17/17 passed for changing record counts, stable selection, map coordinates, changing stock and delivery states, admin scope, excluded routes and missing fixtures. |
| ../.venv/Scripts/python.exe -B test_demo.py -v | 7/7 passed. All seven source payloads match their corresponding OpenAPI schemas. Nine mock reads and empty variants validate, including map and health. Checked IDs, relationships, demand, per-centre inventory and the two offline references. |
| Shared contract unittest selection | 5/5 read-only cases passed. Omitted test_generated_files_reproducible because it writes generated files. |
| Headless Chrome | Passed simulated admin and API mode tests. Compared all seven HTTP response bodies with the files, verified scoped access, directory thumbnails, search, paging, contact expansion, reference isolation, WebGL camera and fallback, reduced motion, responsive layouts and QA scenarios. Intercepted API tests covered 0, 1 and 10,001 volunteers, 301 shelters, changed positions, selection, deletion, inventory, 409, 503, 403 and polling. No fixture response in real mode. Checked built assets for exported contacts, names and delivery IDs. |

No schema incompatibilities found. The shared README marks GET /deliveries as specified but unavailable in that backend phase. The admin map is composed for mock use. Confirm live endpoint availability, identity, CORS and ownership with the backend owner. Live backend, authentication, cloud, physical devices and concurrency remain untested. No edits to shared contracts, generated types, the backend, original reference bundle or dataset. No commit, push, merge, deployment or Phase 2 work. Awaiting explicit approval.

## Checkpoint record

1. Inspected React 19, TS 6, Vite 8, Tailwind 4, existing hash navigation, typed client, directories and shared v1 API. The original implementation used independent response fixtures. The initial six offline contract checks passed.
2. Added Three.js and matching types. Located the master frontend specification in the pasted attachment after initial inspection and mock work. Preserved it verbatim and extracted sections 4–6 for art direction. The standalone reference bundle arrived later and was reviewed in the follow-up below.
3. An early independent demo snapshot was retired when the team supplied its shared export. See the current handoff above for authoritative data.
4. Added original identity and illustrations, responsive navigation, search, status filters, expandable contacts, animated statistics and a rotatable blanket inventory model. The landing image establishes direction only. The truck is painted, the inventory blankets use real WebGL geometry.
5. Verified Chrome rendering, fixed mobile hero overlap and rechecked. Preserved existing health, refresh, error and directory interactions. No Phase 2A implementation started.

## Files

Created FRONTEND_CREATIVE_SPEC.md, ART_DIRECTION.md, PROGRESS.md, NEXT_STEPS.md, ASSET_REGISTRY.md, public/valley.png, public/dawn.png, src/demo.ts, src/Overview.tsx, src/Viewer.tsx, src/blankets.ts, src/Motion.tsx and test_demo.py.
Modified package.json, package-lock.json, public/mark.svg, src/App.tsx, src/App.css, src/index.css and src/api.ts. All under frontend. Existing unrelated Microsoft/ left alone.

## Verification

- From frontend, npm run build and npm run lint passed. Vite warned about the lazy WebGL chunk at 532.69 kB minified, 131.66 kB gzip. The two source PNGs are about 6.3 MB combined. Optimize imagery and profile target devices before deployment.
- From root, .venv/Scripts/python.exe -B -m unittest discover -s tests -p test_blanket_contract.py -v passed 6/6. This shared suite includes a reproducibility check. No generated diffs.
- From frontend, ../.venv/Scripts/python.exe -B test_demo.py -v passed 4/4 including every generated response against OpenAPI. Uses Node 26 locally and shared requirements-contract.txt packages.
- Ad hoc Playwright checks in headless Chrome with software WebGL passed for the production preview. Tested navigation, counts, filters, search, clear, refresh, contact expansion and overflow at 1440, 768, 375 and 320 CSS pixels. Compared canvas screenshots before and after keyboard rotation and pointer drag. Checked reduced-motion mode, blocked WebGL fallback and subsequent navigation.
- Vite API mode with intercepted GETs verified /api/v1/health and /api/v1/volunteers, loading, 401, 403, 409, 422, 503, retry and empty list. No live API, Cognito, AWS, physical device or concurrency testing. Local dev dashboard verified in Chrome at http://localhost:5173.
- git diff --check passed. No commit, push, merge or deployment.

See NEXT_STEPS.md for outstanding coordination and ASSET_REGISTRY.md for reference review and remaining model needs.

## Phase 1 follow-up • dynamic records
The newly supplied blanket-run-frontend-reference folder was inspected. All 14 listed checksums matched. The existing backend v1 list responses are complete arrays with no paging parameters. Added client-side result windows, stable record selection, a basic API-backed carousel and procedural ID-based fallback art. Added refresh, polling, an authorized map-data selector and shared POST transport for future writes. The opening demo remains read-only. Browser scale checks passed with intercepted responses.

### Changes in this follow-up

- Added src/Directory.tsx, src/EntityArt.tsx, src/collections.ts, src/useResource.ts and test_collections.mjs. Updated src/App.tsx, src/App.css, src/Overview.tsx, src/Motion.tsx, src/api.ts, src/demo.ts, test_demo.py and the handoff records. No new packages.
- List mode renders up to 12 records at once. The optional carousel renders the selected record only. Counts and search cover the complete authorized array. IDs preserve selection across edits and reorderings, and deletion selects the closest remaining entry. No dataset size limit was added. Marker updates are prepared in the hook only. The geographic map and signature Filmstrip UI remain later checkpoints.
- API-mode GETs refetch after successful POSTs, when returning to the visible tab, and at 15-second intervals with bounded backoff. Refresh preserves the existing dashboard canvas and directory state. Failures show explicit errors. Permission failures clear records. Mock GETs never silently replace a failed real API call.
- npm run build and npm run lint passed. Vite retains its warning for the dynamically loaded Three.js chunk. node --test test_collections.mjs passed 11/11. ../.venv/Scripts/python.exe -B test_demo.py -v passed 5/5 with all eight mock read responses checked against the contract. Shared read-only tests passed 5/5. The generator test was skipped on this follow-up to avoid rewriting generated files.
- Ad hoc Chrome checks passed with 0, 1, 10,001 volunteer records and 301 shelters in intercepted API mode, plus the initial demo. Covered last page jumps, filtering, selection after edits, deletion, contact/position changes, long IDs, 409 versus 200 POST refetch, idempotency header, 503 stale display, 403 clearing, 15-second polling, inventory chart changes and preserving the 3D canvas. A temporary React probe verified changes, removal and access revocation with useMapMarkers. Production preview navigation, carousel, search, page controls and horizontal overflow passed at 320, 375, 768 and 1440 CSS pixels.
- All work is local. No live backend, identity service, AWS or physical-device tests. No changes to the backend, contracts or supplied reference folder. Stop before Phase 2A.

## Phase 1 reference package review

Reviewed the complete supplied package, all four images, Filmstrip source and shared project requirements against the existing implementation. All 14 checksums matched. The approved checkpoint places the cinematic countryside, animated truck and request journey in Phase 2A. The Phase 1 interactive 3D subject is the folded blanket stack with real meshes, procedural weaves, lighting, soft shadows and camera movement. The landscape and portrait truck illustrations establish art direction only.

### Final additions

- Added src/scene.ts and src/motionPreference.ts. Shared renderer handles resize, pixel density, bounded time steps, offscreen and hidden tab suspension, invalidation and resource disposal. Directory code and the model load on demand. Button and drag controls work with reduced motion. Device settings take priority over a saved local preference.
- Added artwork/journey.png and moved the earlier valley.png and dawn.png masters into artwork/. Added public/journey.webp, public/valley.webp and public/dawn.webp for delivery. The 8.97 MB of source PNGs stay outside the build. The portrait composition follows the rear view in reference 03. Adjusted tablet framing and small-screen contrast after browser review.
- Updated src/App.tsx, src/App.css, src/Icon.tsx, src/index.css, src/Viewer.tsx, src/blankets.ts, src/Motion.tsx and src/Overview.tsx. Added the motion control and switch between blanket counts and stock percentages. Preserved health, totals, links, directories and contact expansion.
- Updated src/api.ts, src/demo.ts and test_demo.py. Added repeatable slow, empty, conflict and service failure scenarios. Demo reads remain isolated and read-only. Updated README.md, ART_DIRECTION.md, ASSET_REGISTRY.md, NEXT_STEPS.md and PROGRESS.md. No dependency additions during this review. Phase 1 added three and @types/three 0.187.0 for rendering and TypeScript.

### Final checks

| Command or check | Result |
| --- | --- |
| npm run build | Passed TypeScript and production Vite build. Verified in Chrome that unconfigured production shows a configuration error and does not load the mock dataset. |
| npm run build -- --mode demo | Passed. The lazy Three.js chunk triggered Vite's size warning at 533.35 kB minified, 131.91 kB gzip. |
| npm run lint | Passed. |
| node --test test_collections.mjs | Passed 11/11, including 0, 1, 3, 100, 150, 250 and 10,001 volunteers, changed IDs, marker updates and pagination. |
| ../.venv/Scripts/python.exe -B test_demo.py -v | Passed 5/5. Checked seeded and empty responses for all eight mock GET operations against shared OpenAPI, linked data, demand and stock. |
| Read-only unittest selection from tests/test_blanket_contract.py | Passed 5/5, excluding test_generated_files_reproducible to avoid rewriting generated files. |
| Headless Chrome with Playwright and software WebGL | Passed desktop and mobile layout checks from 320 to 1440 CSS pixels, including both sides of the 700px breakpoint. Verified keyboard and drag rotation by comparing canvas pixels, saved/system reduced motion, WebGL fallback, stock share, demo scenarios and retries, paging, search, carousel and navigation. Network checks confirmed deferred model and directory downloads and portrait-only art on mobile. Confirmed development demo and retry at localhost:5173. |
| Intercepted API mode in Chrome | Passed change tests with empty, single and 10,001 volunteer records and 301 shelters. Checked filtering, stable selection, deletion, long IDs, changed locations, successful and rejected writes, Idempotency-Key, 503, 403, polling, inventory chart and canvas persistence. All HTTP traffic for these tests was intercepted locally. |

### Limits and handoff

Use npm run dev for local development or npm run build -- --mode demo followed by npm run preview for a local preview without environment overrides. See README.md for configuration, QA query strings and commands. A configured VITE_API_BASE_URL selects the API unless VITE_USE_MOCKS=true. Set VITE_USE_MOCKS=false for integration. No fallback to mocks after backend errors.

Still pending are real API, identity, ownership, concurrency, end-to-end operations, AWS and physical-device verification. The backend must provide the base URL, CORS, token and identity mapping. Large v1 lists are transferred as full arrays. The demo offers no simulated writes or login in Phase 1. See ASSET_REGISTRY.md for model needs and Filmstrip dependencies. No changes to backend, shared contract, generated models or the reference bundle. No commit, push, merge or deployment. Wait for approval using NEXT_STEPS.md.
# Continuous winter journey checkpoint

- The public route now uses a single sticky Three.js stage behind the opening, road, collection, shelter and operations chapters. Scroll position controls the camera and vehicle. The final chapter links to the existing dashboard.
- Replaced the original truck with Vinish.dev's Postal Van GLB (CC BY 4.0). Adapted paint, decals, emissive lamps and articulated wheels at runtime. Credits ship in `public/winter-credits.txt`. The locally served source GLB is loaded on demand.
- Added original branching woodland, patchy terrain, wet-road materials, sparse snow and illuminated collection and shelter façades. The original winter artwork remains the static fallback. Tree and building detail still need visual approval on a physical device.
- Stage is offscreen- and visibility-aware and lowers render scale after sustained slow frames. The 3.10 MB van loads locally on demand. Road highlights use physical materials, an environment map and a reused streetlight. The lazy renderer is approximately 142 KB gzip, with a Vite chunk-size warning for its minified size.
- Production build, lint and all 26 existing frontend tests passed. Headless Chrome verified the shared canvas, 320 px width, reduced motion, forced WebGL loss fallback and dashboard handoff. A short 1024 × 720 SwiftShader sample saw one animation frame over 1.52 seconds. Smooth performance on physical devices remains unverified.
- The procedural woodland, façades and asphalt treatment still fall short of the supplied photographic benchmark. Final visual fidelity needs textured foliage and building assets with mobile LODs and a wet asphalt PBR set with more detailed roughness and local reflections.
- Preserved the operational workspace and its data sources. This checkpoint does not add missing operational interactions. Hold for visual approval before extending the redesign.

