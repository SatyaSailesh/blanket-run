# BLANKET RUN — FINAL MASTER FRONTEND DEVELOPMENT PROMPT

## 1. Your role

You are the lead frontend developer, creative director, UI/UX designer, 3D web developer and cinematic animation engineer for BLANKET RUN, an intelligent winter relief and blanket distribution platform being developed for an AWS hackathon.

You have complete creative freedom over the frontend UI/UX.

Our objective is to create an exceptional, professional, visually immersive, original and hackathon-winning website rather than a generic dashboard template.

The website must combine:

- Genuine interactive 3D environments.
- Cinematic anime-inspired artwork.
- Beautiful natural landscapes.
- Immersive storytelling.
- Smooth page animations.
- Interactive 3D objects.
- Professional humanitarian logistics management.
- Intelligent blanket allocation.
- Functional backend integration.

The final experience should feel like entering a beautiful interactive animated film while using a sophisticated real-world logistics platform.

Suggested tagline:

**BLANKET RUN — Every Mile. A Warmer Life.**

---

## 2. Mandatory repository inspection

Before writing any code, thoroughly inspect the existing repository.

Read AGENTS.md and all relevant files inside docs/, especially:

- MASTER_CODEX_PROMPT.md
- ORIGINAL_SPECIFICATION.txt
- PROJECT_SPEC.md
- ARCHITECTURE.md
- WORKFLOW.md
- openapi.yaml

Inspect:

- Current frontend structure.
- Existing dependencies.
- Current Git branch.
- Existing components.
- Authentication implementation.
- Generated TypeScript types.
- API service layer.
- Available assets.
- Existing backend integration.
- Previously implemented functionality.

The original project specification and shared OpenAPI contract remain authoritative for functional requirements.

This master prompt extends the frontend creative and interaction requirements without replacing the original backend specification.

Do not invent API endpoints or assume undocumented backend capabilities.

---

## 3. Strict development rules

- Work on the feature/frontend branch.
- Preserve the existing React project and compatible dependencies.
- Use React, TypeScript and Tailwind CSS.
- Never modify backend files.
- Never independently modify the shared OpenAPI contract.
- Preserve backend field names, data types, authentication requirements, statuses and business rules.
- Preserve all required project functionality.
- Create a centralized, typed API service layer.
- Use generated TypeScript API types where available.
- Use VITE_API_BASE_URL for backend communication.
- Use contract-compatible development mocks until the backend becomes available.
- Clearly identify mock functionality.
- Never expose private credentials or AWS secrets.
- Coordinate with the backend developer before introducing functionality requiring new APIs.
- Do not automatically commit, push, merge or deploy without explicit authorization.

Every implemented action must work through the appropriate backend API or a clearly labelled development mock.

Do not create fake functioning buttons.

---

## 4. CRITICAL ART DIRECTION — HIGHEST VISUAL PRIORITY

Study the four supplied reference images before making any visual design decisions.

These references define the primary artistic direction of BLANKET RUN and take precedence over generic dashboard and illustration references.

The mandatory aesthetic is:

**CINEMATIC ANIME-INSPIRED STYLIZED 3D.**

The website must combine the artistic beauty of hand-painted anime landscapes with genuine interactive three-dimensional rendering.

Do not interpret the references as instructions to simply display static background images.

Study their:

- Colour palettes.
- Composition.
- Atmospheric depth.
- Natural environments.
- Lighting.
- Shadows.
- Environmental details.
- Emotional storytelling.
- Cinematic camera perspectives.

### Reference 1 — Cinematic sunset

The first reference contains an orange sunset, deep navy shadows, flowers, distant city lights and a peaceful emotional atmosphere.

Use this direction for evening scenes, social impact storytelling and selected cinematic transitions.

Suggested approximate colours:

- Deep navy: #252C3B
- Atmospheric grey: #454553
- Sunset red: #A84C3A
- Warm orange: #EF7137
- Golden orange: #F69B45

### Reference 2 — Rainy forest

The second reference contains a lush green forest, rain, reflections, mist, rich vegetation and atmospheric lighting.

Use this direction for selected login, weather and environmental scenes.

Suggested approximate colours:

- Deep forest: #092C27
- Dark green: #174B3D
- Natural green: #326B55
- Leaf green: #689B4D
- Mist green: #A5C5B1

### Reference 3 — Countryside journey

This is the PRIMARY landing page reference.

It shows a yellow car travelling through a beautiful mountain countryside with winding roads, green hills, wildflowers, cottages, distant mountains and a vibrant blue sky.

Reimagine this scene as an original interactive 3D environment for BLANKET RUN.

Replace the yellow car with our signature green-and-yellow delivery truck containing colourful folded blankets and a volunteer driver.

Suggested approximate colours:

- Sky blue: #237FA5
- Cloud blue: #B8DBE3
- Mountain teal: #244F56
- Meadow green: #56975B
- Grass green: #83B86A
- Warm yellow: #E5B849

### Reference 4 — Golden countryside

The fourth reference contains vibrant blue skies, golden fields, distant mountains, beautiful sunlight and rural architecture.

Use this direction for hopeful scenes, successful deliveries and humanitarian impact.

Suggested approximate colours:

- Vibrant blue: #1689CD
- Soft cloud white: #E0EDF1
- Golden yellow: #E7C44D
- Warm sunlight: #F4DE87
- Natural green: #547C3B
- Accent red: #C13C29

These colours are starting references, not rigid design restrictions.

Do not force the entire website to be green and yellow.

Green and yellow are mandatory signature colours for the delivery truck only.

Every page may have its own complementary artistic palette while maintaining consistent typography, navigation and visual identity.

---

## 5. Mandatory genuine 3D implementation

BLANKET RUN must be a genuine immersive 3D website.

The major signature experiences must use actual 3D geometry, lighting, materials, shadows, camera movement and spatial depth.

Do not substitute the following for core 3D experiences:

- Static background images.
- Sliding truck PNGs.
- Basic CSS scaling.
- Flat illustrations alone.
- Generic low-poly environments.
- Plastic-looking models.
- Simplistic cartoon houses.
- Ordinary dashboard animations.

Use appropriate technologies such as:

- Three.js.
- React Three Fiber.
- React Three Drei.
- GSAP and ScrollTrigger.
- Motion or Framer Motion.
- GLB/glTF models.
- CSS 3D transforms.
- SVG.
- Lottie.
- MapLibre GL JS.
- Appropriate charting libraries.

Inspect existing dependencies before installing additional packages.

Use real-time 3D rendering for major signature experiences and lightweight 2.5D, CSS or SVG animations for supporting interactions.

Prioritize:

- Painterly textures.
- Anime-inspired environmental art.
- Natural lighting.
- Soft realistic shadows.
- Atmospheric perspective.
- Beautiful sky rendering.
- Environmental depth.
- Cinematic camera composition.
- Natural object movement.
- Smooth interactive camera transitions.
- Optimized atmospheric effects.

The 3D truck, rolling blanket box and principal interactive countryside scene must contain genuine 3D geometry.

Do not claim that a static image or moving PNG is a genuine 3D implementation.

---

## 6. Branding and logo

Create an original, memorable and professional BLANKET RUN logo.

Explore concepts combining:

- A folded blanket.
- A location pin.
- A heart.
- A shelter.
- Humanitarian assistance.
- Delivery and warmth.

A location pin containing a folded blanket is a preferred starting concept, but you have creative freedom to improve it.

Create reusable branding assets for navigation, favicon, login, loading animations and delivery truck branding.

The signature truck should also act as the platform's recognizable mascot.

---

## 7. Cinematic 3D landing page

Create an immersive countryside environment inspired primarily by reference image 3.

The environment should contain:

- Natural green hills.
- Winding countryside roads.
- Beautiful individual cottages.
- Wildflowers.
- Trees and vegetation.
- Distant mountains.
- Vibrant blue skies.
- Soft sunlight.
- Moving clouds.
- Gentle mist.
- Flying birds.
- Swaying grass and flowers.
- Warm glowing cottage windows.

The environment must feel peaceful, hopeful, realistic and cinematic.

Do not cover the entire environment in snow simply because the project concerns winter relief.

Communicate winter relief through storytelling, weather information and humanitarian impact.

### Camera and movement

The camera should follow the signature truck as it travels through the countryside.

As the user scrolls:

- Move the camera naturally through the 3D environment.
- Reveal different parts of the landscape.
- Animate the truck along the winding road.
- Reveal individual shelters.
- Create meaningful depth and parallax.
- Introduce text through cinematic transitions.
- Maintain smooth, natural movement.

The environment must feel alive rather than appearing as a static wallpaper.

### Storytelling chapters

Chapter 1 — The Cold Reality

Introduce the challenges faced by vulnerable people without sufficient blankets.

Chapter 2 — People Who Care

Introduce volunteers, shelters, donors and collection centres.

Chapter 3 — The Journey of Warmth

Show the signature truck travelling through the countryside.

Chapter 4 — Every Mile. A Warmer Life.

Present humanitarian impact, platform statistics and clear calls to action.

Use beautiful typography, camera movement, scroll-triggered animation and environmental storytelling.

---

## 8. Giant interactive 3D truck

This is one of the most important signature features of BLANKET RUN.

Create a large, beautiful, genuine 3D delivery truck for the landing page, login experience and initial shelter dashboard.

The truck must include:

- Green cargo body.
- Warm yellow cabin.
- BLANKET RUN branding.
- Folded blanket symbol.
- Visible colourful folded blankets in the cargo area.
- Friendly volunteer driving the truck.
- Rotating wheels.
- Gentle suspension movement.
- Natural lighting and shadows.
- Interactive camera perspective.
- Hover and click interactions.

The truck must be visually prominent.

The volunteer driver may occasionally wave or perform subtle idle animations.

The truck should appear to travel naturally through the cinematic environment.

Provide an accessible interaction such as:

“Need warmth? Tap the truck.”

The truck itself should act as an interactive entry point to requesting blankets, subject to authentication and authorization.

Provide an accessible HTML button alternative to the 3D interaction.

---

## 9. Cinematic blanket request experience

Do not use only a conventional Request Blankets button and ordinary popup form.

Create an original interactive experience for shelter heads.

### Stage 1 — Click the giant truck

When an authorized shelter head clicks the truck:

- The truck responds naturally.
- The camera moves closer.
- The cargo area becomes visually prominent.
- Begin the blanket request animation.

### Stage 2 — Flying blankets

Colourful folded blankets must emerge from the truck like celebratory confetti.

The blankets should:

- Fly outward.
- Rotate naturally.
- Flutter.
- Move through genuine 3D space.
- Have varied colours and textures.
- Gradually settle or disappear.

These must look like actual folded blankets rather than paper confetti.

### Stage 3 — Rolling blanket box

Introduce a small, cute, genuine 3D cardboard donation box containing colourful folded blankets.

The box must:

- Roll into the scene.
- Rotate naturally.
- Bounce gently.
- Settle beside the form.
- Optionally open its flaps.

Reuse this model for donations, loading animations and successful delivery interactions where appropriate.

### Stage 4 — Animated shelter request form

Reveal a beautiful, functional form through a smooth unfolding, sliding or expanding animation.

Support relevant information defined by the existing backend contract, including:

- Shelter identity.
- Shelter location.
- Coordinator information.
- Total population.
- Age-wise population.
- Existing blankets.
- Required blankets.
- Additional requirements where supported.

Automatically populate existing shelter information for registered shelter heads.

Include validation, loading states, error handling and conflict handling.

### Stage 5 — Successful request

Only after backend confirmation:

- Show a satisfying success animation.
- Animate the blanket box closing or being loaded.
- Allow the truck to drive away.
- Display the actual request status.
- Provide access to allocation and delivery tracking when available.

Do not show successful submission when an API request fails.

A blanket request is a humanitarian relief request, not an ordinary shopping order.

If the existing API does not support this functionality, use a clearly labelled development mock and report the required backend coordination.

---

## 10. Login and role-based access

Create a cinematic login and registration experience.

Use the signature truck, countryside environment, atmospheric forest, volunteer driver and blanket box where appropriate.

The truck interaction must adapt to the user's role:

- Unauthenticated visitor: open login or registration.
- Authorized shelter head: open the blanket request experience.
- Other authenticated roles: expose relevant permitted actions.

Implement all roles defined by the shared backend contract.

Preserve protected routes and authentication requirements.

Do not rely on frontend visibility alone for authorization.

Support registration for:

- Volunteers.
- Shelters.
- Collection centres.

Include animated form transitions, validation, supported document uploads and approval status.

Sensitive identity documents, private contact information and precise volunteer locations must only be available to authorized users.

---

## 11. Home dashboard

Create a professional, interactive operational dashboard.

Include applicable backend-supported statistics:

- Total blankets distributed.
- Physical inventory.
- Available blankets.
- Reserved blankets.
- Active deliveries.
- Registered shelters.
- Registered volunteers.
- Available volunteers.
- Volunteers currently on service.
- Urgent shelter requirements.
- Completed deliveries.
- Donation statistics.
- Emergency situations.
- Weather alerts.

Use animated counters, interactive charts, contextual illustrations, smooth progress indicators and meaningful 3D elements.

Avoid generic repetitive dashboard templates.

Maintain readability and operational efficiency.

---

## 12. Volunteer management — cinematic Filmstrip

Use the previously supplied Character Carousel — Filmstrip source from DesignCode ThreeUI as the implementation reference.

Inspect the supplied code, compatibility and licensing before reuse.

If the source is missing, report it and request the file.

Preserve its distinctive cinematic animation:

- 3D perspective.
- Filmstrip movement.
- Depth.
- Portrait cards.
- Hover interactions.
- Clickable volunteer selection.
- Smooth profile expansion.
- Touch and keyboard navigation.

Display the actual number of:

- Registered volunteers.
- Available volunteers.
- Volunteers currently on service.
- Assigned volunteers.
- Unavailable volunteers.

When a volunteer is selected, show all relevant authorized API-supported information:

- Name.
- Volunteer ID.
- Photograph or clearly identified illustrative avatar.
- Contact information.
- Verification status.
- Current or last reported location.
- Vehicle type.
- Vehicle capacity.
- Availability.
- Current service status.
- Current assignment.
- Assigned collection centre.
- Destination shelter.
- Blanket quantity.
- Delivery progress.
- Route and ETA.
- Previous service history.
- Emergency reassignment information.

The user must be able to clearly identify whether a volunteer is currently on service.

Provide search, filters and an accessible list or table view.

Adapt the supplied Filmstrip implementation safely to React state and backend data.

Do not retain unrelated hardcoded character information.

---

## 13. Shelter management — unique animated shelters

Use the same cinematic Filmstrip animation system for shelters and volunteers.

However, shelters must have their own distinct artistic identity.

Every shelter should look individually designed.

Do not create identical houses with different roof colours.

Create semi-realistic, cute, natural and detailed shelter environments.

Possible designs include:

- Stone cottages.
- Traditional Indian village houses.
- Wooden cabins.
- Riverside shelters.
- Hillside houses.
- Community relief halls.
- Rural courtyard buildings.
- Brick shelters.
- Garden cottages.
- Urban community centres.
- Larger residential shelters.

Vary architecture, size, materials, roofs, windows, doors, vegetation, surroundings, lighting and environmental details.

The shelters should feel like miniature living worlds.

Use genuine 3D models for selected interactive shelter experiences and optimized illustrated or rendered assets for larger collections.

### Shelter animations

Use appropriate environmental animations:

- Smoke rising from chimneys.
- Trees swaying.
- Grass moving.
- Curtains fluttering.
- Birds flying.
- Warm window lights.
- Flowing water.
- Moving flowers.
- Subtle camera movement.

Do not apply every effect to every shelter.

Clicking a shelter should smoothly reveal its detailed profile.

### Shelter details

Display relevant API-supported information:

- Shelter name and ID.
- Address and map location.
- Authorized coordinator information.
- Total population.
- Age-wise population.
- Existing blankets.
- Required blankets.
- Blanket deficit.
- Blanket coverage.
- Current temperature.
- Weather conditions.
- Explainable urgency score.
- Current allocation.
- Assigned volunteers.
- Active deliveries.
- Delivery history.
- Estimated arrival times.

Preserve the original age groups:

- Children: 0–7.
- Adults: 8–59.
- Elderly: 60–69.
- Elderly: 70–79.
- Elderly: 80–89.
- Elderly: 90+.

Do not replace age-wise vulnerability information with average age.

Provide search, filters and an accessible list view.

Do not falsely present illustrative shelter assets as verified photographs of actual facilities.

---

## 14. Shared Filmstrip animation architecture

Implement one reusable animation engine for volunteers and shelters.

Suggested components:

- AnimatedFilmstrip.
- VolunteerCard.
- ShelterCard.
- VolunteerDetails.
- ShelterDetails.
- CarouselNavigation.
- ProfileTransition.
- StatusIndicator.

Reuse animation logic while maintaining distinct visual content.

This is important for reducing code duplication, development time and token consumption.

---

## 15. Collection centre management

Implement collection centre management with:

- Identity and location.
- Physical inventory.
- Available inventory.
- Reserved inventory.
- Incoming donations.
- Assigned pickups.
- Collection history.
- Availability.
- Registration and approval information.

Use creative visualizations such as miniature warehouses, animated blanket stacks, storage boxes and inventory capacity indicators.

All inventory values must originate from the backend or contract-compatible mocks.

Preserve backend inventory rules, atomic reservations and conflict handling.

Do not independently modify inventory business logic.

---

## 16. Donation management

Create an engaging donation experience using:

- Folded blanket illustrations.
- Animated blanket stacks.
- The reusable rolling donation box.
- Box opening and closing animations.
- Donation confirmation effects.

Display supported donation records, collection centres, donation history and social impact.

Successful donation animations must occur only after confirmed API success.

---

## 17. Intelligent allocation control centre

Create a visually distinctive interface explaining the intelligent allocation system.

Display applicable priority factors:

- Blanket deficit.
- Temperature.
- Weather.
- Vulnerable age groups.
- Location.
- Distance.
- Available inventory.
- Volunteer availability.
- Vehicle capacity.

Use backend-provided priority scores and explanations.

Do not independently invent or override the allocation algorithm.

Create interactive visualizations for:

- Shelter prioritization.
- Multi-centre allocation.
- Inventory reservations.
- Volunteer assignments.
- Vehicle capacity.
- Allocation conflicts.
- Alternative collection centres.

Show how multiple collection centres can contribute blankets to fulfil one shelter's requirements.

Animate the distribution flow using moving blanket icons, connecting paths or appropriate 3D objects.

Make the allocation process understandable to operational users and hackathon judges.

---

## 18. Interactive live map

Implement a functional map displaying:

- Collection centres.
- Shelters.
- Volunteers.
- Active deliveries.
- Weather alerts.
- Emergency locations.
- Assigned routes.

Use Amazon Location Service and the documented routing integration.

MapLibre may be used for compatible map rendering.

Support:

- Zoom and pan.
- Interactive markers.
- Marker details.
- Route visualization.
- Tilted or 3D perspective.
- Distance and ETA.
- Filtering.
- Active delivery selection.

Use actual geographic coordinates and backend-provided road routes.

Do not replace real routes with arbitrary straight lines.

Do not expose restricted AWS credentials.

---

## 19. Animated delivery tracking

Reuse the signature green-and-yellow truck in the delivery tracking experience.

The truck must:

- Move along the actual displayed road route.
- Rotate according to travel direction.
- Move smoothly between received positions.
- Reflect delivery progress.
- Stop and resume when appropriate.
- Arrive at the destination shelter.

Display:

- Assigned volunteer.
- Collection centre.
- Destination shelter.
- Blanket quantity.
- Delivery status.
- Current or last reported location.
- Remaining distance.
- Estimated arrival time.
- Delivery progress.

Preserve the complete journey:

Volunteer → Collection Centre → Shelter.

Use WebSockets, polling or another documented tracking mechanism.

If real-time GPS is unavailable, provide a clearly labelled simulated demonstration mode.

Never present simulated movement as verified live GPS tracking.

---

## 20. Emergency management

Implement documented emergency workflows, including:

- Volunteer breakdown.
- Vehicle problems.
- Road blockage.
- Delivery interruption.
- Backup volunteer assignment.
- Reassignment.
- Alternative routing.

Visualize the process:

- Original truck stops.
- Emergency marker appears.
- Available backup volunteers are highlighted.
- Replacement volunteer is selected.
- Updated route appears.
- Delivery continues after backend confirmation.

Preserve existing inventory reservations and blanket custody rules.

Do not release or duplicate reservations through frontend-only actions.

---

## 21. OTP delivery confirmation

Implement the documented OTP confirmation workflow.

Include:

- Accessible OTP input.
- Validation.
- Loading state.
- Incorrect OTP feedback.
- Expired OTP feedback where supported.
- Successful delivery confirmation.

After backend confirmation, show a cinematic success animation using the shelter, truck, blanket box or another appropriate visual.

Refresh relevant delivery, inventory and impact information.

---

## 22. Administrator panel

Implement all documented administrative functionality, including applicable:

- Volunteer approvals.
- Shelter approvals.
- Collection centre approvals.
- User management.
- Verification.
- Inventory oversight.
- Delivery monitoring.
- Emergency oversight.
- Allocation monitoring.
- Analytics.
- Audit information.

Use professional layouts and subtle animations.

Prioritize efficiency, accessibility and readability over decorative effects.

---

## 23. Analytics and social impact

Create meaningful interactive visualizations for:

- Blankets distributed.
- Shelters served.
- Vulnerable populations supported.
- Donation trends.
- Inventory utilization.
- Delivery performance.
- Allocation effectiveness.
- Emergency recovery.
- Benchmark results.

Use real backend values or clearly labelled demonstration data.

Do not fabricate benchmark results or humanitarian impact claims.

Use cinematic sunset and golden countryside artistic elements where appropriate.

---

## 24. Mandatory animation system

Every major page must have intentional motion.

Include:

- Smooth page transitions.
- Animated page entrances.
- Cinematic scroll reveals.
- Perspective-based cards.
- Interactive hover effects.
- Animated typography.
- Staggered component entrances.
- Smooth chart transitions.
- Interactive loading indicators.
- Animated status changes.
- Environmental movement.
- Success and error feedback.
- Subtle micro-interactions.

Different pages should have different animation personalities.

### Suggested animation intensity

Very high:

- Landing page.
- Giant truck.
- Blanket request experience.

High:

- Login.
- Volunteers.
- Shelters.
- Live map.
- Delivery tracking.

Medium:

- Dashboard.
- Collection centres.
- Donations.
- Allocation centre.
- Emergency management.

Subtle:

- Administrator panel.
- Management tables.
- Critical operational forms.

Animations must not obstruct essential functionality.

Provide reduced-motion support and accessible alternatives.

---

## 25. Reusable 3D and animation architecture

Create modular reusable components.

Suggested components:

- CountrysideScene.
- AnimatedTruck.
- TruckDriver.
- BlanketModel.
- BlanketParticles.
- RollingBlanketBox.
- AnimatedShelter.
- AnimatedFilmstrip.
- PageTransition.
- ScrollReveal.
- AnimatedCounter.
- DeliverySuccess.
- LoadingTruck.
- AnimatedRoute.
- DeliveryMarker.
- WeatherEffects.
- Interactive3DCard.

Suggested organizational areas:

- components/three/
- components/animations/
- components/illustrations/
- components/maps/
- components/carousel/
- components/ui/
- assets/models/
- assets/textures/
- assets/illustrations/
- services/
- hooks/
- types/

Adapt this structure to the existing repository.

Do not unnecessarily restructure working code.

Reuse models, textures, materials, geometry and animation utilities wherever practical.

---

## 26. Asset references and licensing

Previously supplied resources include:

- Four primary cinematic anime landscape reference images.
- Character Carousel — Filmstrip source from DesignCode ThreeUI.
- LottieFiles delivery truck animation:
  https://lottiefiles.com/free-animation/delivery-truck-yOHs0zvOJK
- Earlier painterly countryside and interactive storybook website references.

The four primary images define the visual direction.

Use original assets or appropriately licensed assets.

Verify compatibility and licensing before incorporating third-party assets.

If an essential high-quality 3D asset is unavailable:

- Create an original or procedural alternative where feasible.
- Use a clearly identified temporary asset if necessary.
- Document the missing asset.
- Explain the required replacement.

Do not falsely claim that an external asset has been downloaded or integrated.

Do not directly copy proprietary artwork or website layouts.

---

## 27. Performance and accessibility

The website must remain functional on desktops, laptops, tablets and mobile devices.

Optimize through:

- Lazy-loading heavy scenes.
- Route-based code splitting.
- Optimized GLB/glTF models.
- Compressed textures.
- Shared geometry and materials.
- Instancing repeated objects.
- Pausing off-screen animations.
- Pausing inactive-tab animations.
- Limiting unnecessary WebGL canvases.
- Adaptive rendering quality.
- Lightweight mobile alternatives.
- Proper disposal of 3D resources.
- Efficient API requests.

Do not load all shelter models simultaneously.

Load selected and nearby carousel items when practical.

Ensure:

- Keyboard navigation.
- Accessible forms.
- Visible focus states.
- Readable text.
- Appropriate contrast.
- Reduced-motion support.
- Functional alternatives when WebGL is unavailable.

Do not sacrifice usability for visual effects.

---

## 28. Mock data and API integration

**Shared dataset decision, 19 December 2026.** This section supersedes earlier count and generator guidance in the creative references. Use the backend team's validated JSON exports under `../datasets/` as the sole source of mock operational records. Keep all IDs, associations, quantities, statuses, coordinates and unscored priority values intact. Treat the files as read-only. Use the generated types, operation metadata and shared OpenAPI contract.

- 20 collection centres.
- 50 shelters.
- 100 volunteers.
- 5,000 available blankets after 6,000 blankets received and 1,000 picked up for historical deliveries.
- 500 donation records.
- 110 shelter requests, of which 100 are fulfilled and 10 await allocation.
- 100 historical deliveries.

These counts describe the current export. All UI totals and selections must adapt to changing records. Check computed totals against dashboard.json. The 200 observations in reference/needs.json and 20 exercises in reference/emergencies.json stay offline. They have no API routes.

Use the labelled local admin mock only for synthetic records. Expose only the authorized response for the current operation. In API mode, use the configured backend exclusively and respect role and ownership restrictions on every request. A backend failure must stay visible.

Use authorized records for volunteer and shelter Filmstrips. Derive illustrative fallbacks from entity type and stable ID, keep all animation and 3D assets independent of operational data, and source marker positions from the authorized map response. Preserve the approved reference 03 countryside, truck, flying blankets and rolling box requirements.

All mock responses must conform to the shared OpenAPI contract.

Centralize mock functionality.

Do not scatter hardcoded mock data across individual components.

Ensure the frontend can switch to the actual backend through configuration.

Handle:

- Loading states.
- Empty states.
- API errors.
- Authentication failures.
- Permission failures.
- Validation errors.
- Inventory conflicts.
- Network interruptions.
- Retryable failures.

---

# 29. CONTROLLED DEVELOPMENT ROADMAP

This is a visually ambitious project.

Do not attempt to implement the entire website in one uncontrolled operation.

Divide development into the following phases and checkpoints.

The recommended reasoning levels are guidance for the human operator. Do not claim to change your own reasoning setting.

At the end of each checkpoint, stop and recommend the appropriate reasoning level for the next task.

Wait for explicit approval before starting the next checkpoint.

---

## Phase 1 — Foundation and architecture

Recommended reasoning: VERY HIGH.

Tasks:

- Inspect repository and documentation.
- Verify Git branch.
- Inspect the OpenAPI contract.
- Identify existing frontend functionality.
- Establish design system.
- Establish branding and navigation.
- Establish reusable animation architecture.
- Establish genuine 3D rendering architecture.
- Create centralized typed API client.
- Configure contract-compatible mocks.
- Build initial dashboard foundations.
- Establish landing page visual direction.
- Identify required 3D assets.
- Verify dependencies.
- Establish persistent project documentation.

Deliver a stable, runnable foundation.

Do not attempt to complete every cinematic scene in this phase.

STOP after Phase 1.

---

## Phase 2A — Signature cinematic 3D experience

Recommended reasoning: VERY HIGH.

Tasks:

- Create the primary countryside environment.
- Implement genuine 3D camera movement.
- Implement cinematic scroll storytelling.
- Create the green-and-yellow 3D truck.
- Add volunteer driver.
- Add visible folded blankets.
- Animate wheels and truck movement.
- Implement interactive truck selection.
- Implement flying 3D blankets.
- Implement rolling 3D blanket box.
- Implement animated blanket request form.
- Implement successful request animation.
- Establish optimized reusable 3D assets.

Test the entire signature experience.

STOP after Phase 2A.

---

## Phase 2B — Management pages and Filmstrip

Recommended reasoning: HIGH.

Tasks:

- Implement login and registration.
- Implement role-based frontend experience.
- Implement shared Filmstrip carousel.
- Implement volunteer profiles.
- Implement individually distinct shelter visuals.
- Implement shelter profiles.
- Implement collection centre management.
- Implement donation management.
- Complete dashboard interactions.

If a specific 3D or Filmstrip problem requires deeper reasoning, isolate that problem into a separate checkpoint and recommend VERY HIGH.

STOP after Phase 2B.

---

## Phase 3 — Intelligent allocation and maps

Recommended reasoning: VERY HIGH.

Tasks:

- Implement intelligent allocation control centre.
- Implement explainable priority visualization.
- Implement multi-centre allocation.
- Implement inventory and reservation visualization.
- Implement volunteer assignment visualization.
- Implement interactive maps.
- Integrate documented route data.
- Implement route and ETA visualization.
- Handle allocation conflicts.

STOP after Phase 3.

---

## Phase 4A — Delivery tracking and emergency recovery

Recommended reasoning: VERY HIGH.

Tasks:

- Implement animated delivery tracking.
- Move the signature truck along actual road routes.
- Integrate supported tracking updates.
- Implement emergency recovery.
- Implement backup volunteer visualization.
- Implement reassignment and alternative routes.
- Preserve inventory and custody rules.
- Implement OTP confirmation.

STOP after Phase 4A.

---

## Phase 4B — Analytics and administration

Recommended reasoning: HIGH.

Tasks:

- Implement analytics.
- Implement social impact visualization.
- Complete administrator functionality.
- Complete approval workflows.
- Complete benchmark visualization.
- Complete relevant loading, error and empty states.

STOP after Phase 4B.

---

## Phase 5 — Real backend integration and testing

Recommended reasoning: HIGH.

Tasks:

- Connect the actual backend.
- Disable mock mode.
- Verify authentication.
- Verify authorization.
- Verify API compatibility.
- Test complete user journeys.
- Test error and conflict scenarios.
- Verify inventory consistency.
- Test responsiveness.
- Verify accessibility.
- Fix build and runtime errors.
- Test rendering performance.

For complex integration or architecture problems, recommend a separate VERY HIGH debugging checkpoint.

STOP after Phase 5.

---

## Phase 6 — Final cinematic polish

Recommended reasoning: MEDIUM or HIGH, depending on complexity.

Tasks:

- Refine typography.
- Refine colours.
- Improve spacing.
- Improve visual consistency.
- Polish page transitions.
- Refine animation timing.
- Optimize loading.
- Improve mobile layouts.
- Remove unnecessary visual clutter.
- Prepare final hackathon demonstration.

Use VERY HIGH only for substantial unresolved 3D or architectural problems.

Do not introduce unnecessary major changes during final polishing.

---

# 30. MANDATORY TOKEN AND CONTEXT MANAGEMENT

Manage context, execution time and usage efficiently throughout development.

The project must be resumable even if the coding session is interrupted.

Maintain the following frontend-owned documentation files in an appropriate repository location:

### FRONTEND_CREATIVE_SPEC.md

Store the complete approved frontend specification.

### ART_DIRECTION.md

Record the four reference images, colour palettes, cinematic style, genuine 3D requirements and artistic decisions.

### PROGRESS.md

Record:

- Current phase.
- Completed checkpoints.
- Completed features.
- Files created.
- Files modified.
- Tests performed.
- Known problems.
- Remaining tasks.

### NEXT_STEPS.md

Record:

- Exact next checkpoint.
- Next implementation tasks.
- Required files.
- Outstanding errors.
- Dependencies.
- Backend coordination requirements.
- Recommended reasoning level.

### ASSET_REGISTRY.md

Record:

- Available 3D models.
- Textures.
- Illustrations.
- Animation components.
- Asset sources.
- Licensing information.
- Missing assets.
- Reusable resources.

Update progress documentation after every major completed feature.

Save completed code regularly.

Do not rely entirely on conversation history.

Reuse existing components and assets.

Avoid unnecessary full-file rewrites.

Avoid duplicate animation engines.

Avoid repeatedly generating large source files.

Avoid installing unnecessary dependencies.

Complete and test individual features before starting unrelated tasks.

Do not sacrifice the mandatory cinematic quality or genuine 3D requirements merely to save tokens.

If approaching a known context or execution limit, prioritize a stable checkpoint and update the progress documentation.

If execution is interrupted, another coding session must be able to resume without rebuilding completed work.

---

# 31. REASONING LEVEL SWITCHING PROTOCOL

The human operator will manually control the reasoning setting.

Do not attempt to change your own reasoning level.

Do not assume that the reasoning setting can be changed during an active execution.

At the end of every checkpoint:

1. Finish the current implementation task.
2. Save all modified files.
3. Run relevant tests.
4. Update PROGRESS.md.
5. Update NEXT_STEPS.md.
6. Report completed work.
7. Report unresolved problems.
8. Recommend the reasoning level for the next checkpoint.
9. Provide the exact continuation prompt.
10. Stop and wait for approval.

Use the following reporting format:

CHECKPOINT COMPLETED:

CURRENT PHASE:

FEATURES COMPLETED:

FILES CREATED:

FILES MODIFIED:

DEPENDENCIES ADDED:

BUILD AND TEST RESULTS:

WEBSITE LAUNCH COMMANDS:

MISSING ASSETS:

BACKEND COORDINATION REQUIRED:

KNOWN ISSUES:

NEXT CHECKPOINT:

RECOMMENDED NEXT REASONING LEVEL:

REASON FOR RECOMMENDATION:

EXACT CONTINUATION PROMPT:

STATUS: WAITING FOR USER APPROVAL.

Do not automatically begin the next checkpoint.

This allows the human operator to switch between Very High, High and Medium reasoning safely without interrupting active implementation.

---

# 32. QUALITY ACCEPTANCE CRITERIA

The final website must include:

- An original visual identity.
- Genuine interactive 3D environments.
- Cinematic anime-inspired art direction.
- Colour palettes inspired by the four supplied references.
- Beautiful natural countryside.
- Smooth cinematic camera movement.
- Signature green-and-yellow truck.
- Visible folded blankets.
- Volunteer driver.
- Interactive truck-based blanket request.
- Flying folded blanket animation.
- Rolling 3D blanket box.
- Animated request form.
- Cinematic volunteer Filmstrip.
- Cinematic shelter Filmstrip.
- Individually distinct shelter designs.
- Functional dashboards.
- Intelligent allocation visualization.
- Interactive geographical maps.
- Animated delivery tracking.
- Emergency management.
- OTP confirmation.
- Administration.
- Analytics.
- Backend compatibility.
- Responsive layouts.
- Accessibility.
- Meaningful animations across major pages.

Do not present an unfinished static prototype as a completed functional application.

Do not claim successful API integration without verification.

Do not claim tests passed unless they were actually executed.

Do not claim high-quality 3D assets exist when they are only placeholders.

---

# 33. IMMEDIATE EXECUTION INSTRUCTION

The human operator will initially select VERY HIGH reasoning.

START WITH PHASE 1 ONLY.

Before implementation, inspect the repository and report:

- Current frontend structure.
- Current Git branch.
- Existing dependencies.
- Available documentation.
- Existing backend contract.
- Existing frontend functionality.
- Available reference images.
- Available Filmstrip source.
- Available 3D assets.
- Missing assets.
- Proposed technical architecture.
- Proposed artistic approach.
- Backend coordination requirements.
- Performance considerations.

Then implement Phase 1 only.

Create the persistent project documentation required for future sessions.

Do not modify backend files.

Do not independently change the OpenAPI contract.

Do not automatically commit, push, merge or deploy.

After completing Phase 1, test the implementation, update the checkpoint documentation and provide the complete checkpoint report.

Recommend the reasoning level for Phase 2A.

STOP and wait for explicit approval.

The objective is to create an exceptional, genuinely 3D, cinematic, anime-inspired and fully functional humanitarian logistics platform.

Creative freedom over the frontend.

Strict discipline over backend integration.

Efficient implementation without compromising artistic quality.
