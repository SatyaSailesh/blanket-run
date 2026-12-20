# Frontend handoff

The operations workspace, illustrated directories, donation workflow and v1 delivery actions are implemented. Chrome verified the donor and centre receipt flow and shelter requests against the local FastAPI server. Continue frontend development in the default dataset demo. The team owns deployed integration separately.

Volunteer availability changes, registration and the administrative review screens still need frontend forms for their existing v1 endpoints. Backend capabilities outside v1 include authoritative role discovery, verification-code issuance, backup recommendations and delivery progress. Those require separate team coordination before adding UI that depends on them.

## Phase 2A follow-up

The shelter request slice is implemented on `feature/frontend`. Review the truck approach, cargo reveal, box roll and confirmed departure around the Delivery chapter on physical desktop and touch devices. Check the same form with reduced motion and WebGL disabled. The frontend can be tested locally with the demo. Coordinate live API verification with the backend owner using a scoped shelter JWT, CORS and the existing v1 contract.

Recommended reasoning is High for the remaining Phase 2B management flows. Keep the current winter journey and shared dataset integration.

**Continuation prompt** — Continue on `feature/frontend`. Preserve the winter journey, black cargo, static inventory photo and verified donation and request flows. Verify hosted integration with the approved configuration and enrolled identity. Use the existing v1 operations for subsequent management controls and coordinate any role-discovery contract change. Keep backend and generated contract files untouched.

# Original Phase 2A plan (historical)

**Stop until explicit approval.** Recommend VERY HIGH for the human operator because the checkpoint combines scene geometry, cinematic camera work, input, motion performance and server-confirmed transitions.

## Before starting

Read the exact prompt below. Use ../blanket-run-frontend-reference/FRONTEND_CREATIVE_SPEC.md, ART_DIRECTION.md, MOCK_API_AND_DYNAMIC_DATA.md, CHECKPOINTS.md and design-references/ alongside the frontend-owned handoff. Section 28 of frontend/FRONTEND_CREATIVE_SPEC.md supersedes the older seed and request counts. The supplied reference package is intact. The wave import and font are absent, and Filmstrip reuse terms remain unverified.

**Shared dataset** — Read ../datasets/README.md. The shared JSON in ../datasets/ is the sole mock source. At this checkpoint the directory is untracked locally and matches origin/feature/backend at be3586f after line-ending normalization. Coordinate inclusion through the shared team workflow before a fresh checkout. Do not regenerate or modify the fixtures. There are 110 requests and 100 historical deliveries in this export. The 200 need observations and 20 emergency exercises under reference/ are offline only. Preserve the unscored priority flag. Historical positions are for history, never live tracking.

Use mock/fixtures.ts, mock/server.ts and src/reads.ts. The local Vite mock simulates a synthetic admin on localhost only. The dashboard is computed from the shared records and checked against dashboard.json. Keep mock scenarios isolated. Never fall back to fixtures after an API error. Keep the ID-based thumbnail strip in src/Directory.tsx and procedural visuals in src/EntityArt.tsx. Reserve cinematic Filmstrip animation and profile expansion for Phase 2B.

Check the current state with the commands in README.md. Preserve the explicit production configuration guard. Use the demo build for an offline preview. Compare the desktop valley.webp approach view and mobile journey.webp trailing view with reference 03 before composing the real scene. Source PNGs live under artwork/.

Preserve dynamic data across all future checkpoints. Use src/useResource.ts for authorized reads, src/api.ts for typed requests and src/collections.ts for stable IDs, selection and result windows. Map screens must mount useMapMarkers only with admin access. Never count a rendered page as a global total. No server paging parameters exist in v1. Coordinate a reviewed API change if bandwidth requires server paging or new enum values. A changed ID represents a new entity unless the backend supplies an explicit relationship.

## Phase 2A only

1. Reuse src/scene.ts for rendering and resource cleanup, src/Viewer.tsx and src/blankets.ts for camera and textile patterns, and src/Motion.tsx and src/motionPreference.ts for motion preferences. Keep dashboard and directory routes usable. Build a real countryside scene with scroll chapters, spline road, natural vegetation, sky, atmospheric depth, animated environment and camera. Replace the illustrated truck in the signature scene with geometry.
2. Model branded green cargo, yellow cab, driver, rotating wheels, suspension and folded textiles. Provide raycast interaction and an equivalent HTML control, role-aware entry, flying blankets and rolling blanket box. Provide keyboard, reduced motion and non-WebGL alternatives.
3. Reuse the central post transport and add the scoped write to the current read-only mock adapter using generated Operations and operations metadata. POST /api/v1/requests accepts shelter_id, requested_quantity, urgency and reason. Require Idempotency-Key per intent, reuse on retry, show success only after 200. Read shelter and population details from authorized data. Never fabricate submission success or assign stock on the client.
4. Agree on JWT provider, identity-to-shelter mapping, backend permission checks and CORS with the backend owner. The current client accepts a token callback but login is unwired. For development use a labelled, scoped shelter role. Keep mock changes in memory over the shared seed, with no writes to the JSON exports. Do not invent identity endpoints. Set VITE_API_BASE_URL including /api/v1 and VITE_USE_MOCKS=false for integration.
5. Resolve asset size and performance risks through profiling. Test touch, keyboard, fallback, low-end performance, mobile layout, errors and retry. Update handoff records and stop before Phase 2B.

## Exact continuation prompt

I approve Phase 2A only on feature/frontend. Read AGENTS.md, shared docs and OpenAPI, datasets/README.md, the approved blanket-run-frontend-reference/ package and frontend/FRONTEND_CREATIVE_SPEC.md, PROGRESS.md, NEXT_STEPS.md and ASSET_REGISTRY.md. Preserve Phase 1 and use the shared datasets/ JSON as the sole mock data source. Keep fixtures read-only and use the typed API for real data. Build and test the genuine 3D countryside journey, interactive truck, driver, flying blankets, rolling box and accessible shelter request flow. Update the handoff files and stop before Phase 2B. Do not change backend files or shared contracts, commit, push, merge or deploy.
