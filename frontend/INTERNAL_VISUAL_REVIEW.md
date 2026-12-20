# Internal visual enhancement review

The internal workspaces use a frost-blue palette, dimensional cards and a darker navigation rail. Forms, record lists, filters, loading states, validation feedback and confirmations share the same visual language. Role cards use layered CSS perspective with native radio selection and visible keyboard focus.

| Area | Visual change |
| --- | --- |
| Administrator and inventory | A CSS 3D relief-network illustration traces the relationships between centres, deliveries and shelters. The dashboard retains backend-driven counts and its original inventory photograph. |
| Donor and donations | The original folded-blanket artwork is used in the donor header. Donation records, form fields and confirmation receipts use a brighter surface treatment. |
| Volunteer and deliveries | The winter road header introduces the delivery workspace. Selected records show a route outline drawn from their existing geometry, with the route source retained and simulated routes distinguished in gold. The existing lifecycle marks the current step. |
| Shelter and requests | An original shelter backdrop uses warm practical lighting and a finite snowfall reveal. Shelter profiles, registration groups, demand displays and request history use the same scoped styling. |
| Collection centre | An original warehouse backdrop frames facility stock, donations and pickup records. |
| Allocation, map and analytics | Allocation connectors and delivery routes have more depth. The map has a cooler grid and layered inspector. Analytics tiles enter in short staggered groups. |
| Emergency and handover | The existing delivery custody banner, lifecycle marker and map inspector received visual updates. The application presents emergency workflows within Deliveries and Operations Map. |

The dashboard network is an identified illustration. Route traces use existing coordinates and carry their existing source labels. The trace depicts route shape and the lifecycle depicts recorded status. The two original fictional facility backdrops are WebP images, loaded for their corresponding internal headers. The new motion uses finite CSS transitions with reduced-motion support and adds no runtime dependency or continuous 3D render loop.

## Browser review

Headless Edge exercised the sign-in screens and all five dataset and local FastAPI workspaces. The internal dataset routes were checked for horizontal overflow at 1440, 820 and 390 pixels. The browser exercised delivery detail and its record-backed geometry, restricted navigation, local logout and refresh, and volunteer application and administrator review. The static network remained visible while its transition was disabled under reduced motion.

- [Desktop sign-in](artwork/internal-sign-in.png) and [mobile sign-in](artwork/internal-sign-in-mobile.png)
- [Desktop dashboard](artwork/internal-dashboard.png) and [mobile dashboard](artwork/internal-dashboard-mobile.png)
- [Shelter workspace and profile](artwork/internal-shelter.png)

## Protection and verification

The before/after SHA-256 audit covered 216 existing frontend source, frontend asset and protected project files. The four changed files in that audit were `App.tsx`, `Deliveries.tsx`, `NetworkAccess.css` and `Overview.tsx`. Landing source, shared landing styles and components, the original vehicle and inventory assets, and protected backend and contract files matched. The production build emitted the same `winterJourney-BCy4M6V1.js` chunk as the pre-change build. The new selectors are scoped to the access screen or the operations workspace.

Frontend lint, production build, 27 Node tests, 8 fixture tests and 6 delivery lifecycle and dispatch API tests passed. The existing winter journey chunk still triggers Vite's size advisory. Device GPU frame rates and deployed Cognito were outside the local verification.

## Files

- Updated presentation in `src/App.tsx`, `src/Deliveries.tsx`, `src/NetworkAccess.css` and `src/Overview.tsx`.
- Added `src/NetworkScene.tsx`, `public/workspace-shelter.webp` and `public/workspace-centre.webp`. The Vite import fix consolidated the internal workspace rules into `src/WorkspaceCinema.css`.
- Expanded `test_network_browser.mjs` and captured the five review screenshots linked above.
