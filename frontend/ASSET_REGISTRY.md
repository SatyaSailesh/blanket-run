# Asset registry • Phase 1

## Inventory refinement

- `public/inventory-relief.png` is a static reference-derived photo illustration prepared with the built-in image tool. The input is the user-approved winter relief composition. The image edit kept the right-hand handoff, black wool and cardboard boxes and removed the overlaid sample statistics and text. The dashboard supplies the actual values.
- `src/blankets.ts` uses original rounded cloth geometry and subtle, pattern-free black wool bump texture inside the truck. The inventory panel no longer mounts this geometry.

> Precise edit of the attached Blanket Inventory reference for a website's static inventory photograph. Use only the original right-hand photographic scene as the edit target, effectively cropping away the left 38% with the stats panel. Preserve the people, handoff, faces, poses, brown cardboard, neat black wool blanket stacks in the truck, quiet winter mountain environment and natural cinematic light as closely as possible to that portion of the source. Retain photographic realism and the original soft folds and black fabric. Remove all graphic overlay and all text and numbers, including any incidental sticker lettering on the boxes. No typography, watermark, icon, border, added objects or effects. Keep the open truck, cardboard boxes and folded black blankets prominent within the standalone photograph. Near-square vertical editorial framing.

## Alpine cargo checkpoint

- `public/journey/models/relief-cargo-truck.glb` is the Refrigerated Truck by Vinish.dev, with an articulated three-axle chassis and hinged cargo doors. The runtime adds Blanket Run branding, off-white cargo finish, salt weathering and stronger rear lamps. CC BY 4.0. [Original truck and license](https://vinish.dev/free-3d-models/trucks)
- `public/journey/models/snowy-spruce-near.glb` is tevy's CC0 v1 Snowy Norway Spruce LOD 1. The near batches switch to the existing LOD 2 mesh farther down the road. [Snowy Norway Spruce](https://tevy.dev/models/snowy-spruce)
- `public/journey/alpine-distance.webp` is a 1672 × 941 distant mountain matte generated with the built-in image tool. It sits on a distant world-space plane behind the live 3D road, forest, vehicle and snowfall.
- `src/requestCargo.ts` adds an original procedural driver, cargo lining and cardboard box with flaps. Folded textiles reuse the rounded geometry and woven maps from `src/blankets.ts`. `src/reliefTruck.ts` opens the rear shell behind the model's original hinged doors. The shelter roof reuses the existing CC0 snow maps.

> Create one photoreal distant matte backdrop texture for a live Three.js winter road scene. Use the user’s reference solely for its blue-grey twilight alpine atmosphere, craggy snow-covered mountains, layered conifer-covered slopes and a handful of remote amber chalet windows. Wide 16:9 landscape, eye-level view across a deep alpine valley from its floor. Put the ridge at the upper third with a small soft cloud sky band, central and right mountains, atmospheric fog between forested ridges. Keep the entire lower third strictly distant haze and far wooded slopes so the live terrain can occlude it. Natural high-altitude dusk, snow on pine branches at distance, muted slate blues and soft silver, restrained filmic contrast, subtle valley mist, realistically detailed mountain textures. The scene contains only the far landscape. No road, vehicle, people, near trees, foreground geometry, title, logo, interface, border, or watermark. Compose as a game environment matte asset, not a concept screenshot.

## Textured continuous journey

The interactive scene loads the following files locally from `public/journey/`. The directories separate models, WebP surface maps, and the texture decoder. [Runtime asset credits](public/winter-credits.txt)

| Asset | Use and license |
| --- | --- |
| Asphalt 025 B | Wet pavement colour, OpenGL normal and packed occlusion/roughness maps. CC0. [ambientCG](https://ambientcg.com/view?id=Asphalt025B) |
| Forest Ground 03, Snow 02, Stone Wall | Forest-floor, snow and building masonry colour, normal and packed material maps. CC0. [Forest Ground 03](https://polyhaven.com/a/forrest_ground_03), [Snow 02](https://polyhaven.com/a/snow_02), [Stone Wall](https://polyhaven.com/a/stone_wall) |
| Winter Orchard | Photographic HDR sky and image-based specular lighting. Downsampled in linear light from the verified 2K HDR to 1024 × 512. CC0. [Poly Haven](https://polyhaven.com/a/winter_orchard) |
| tevy v1 vegetation and rocks | Norway spruce LOD 1/2, Scots pine LOD 2, snowy spruce LOD 2, granite boulder LOD 1, mossy rocks LOD 2 and wild grass LOD 1. Meshopt geometry and Basis Universal texture compression are retained in the GLBs. CC0. [tevy model library](https://tevy.dev/models) |
| Postal Van | Existing articulated commercial van and branded rear/side graphics. This pass adds clearcoat paint and adjusts the window finish. CC BY 4.0. [Vinish.dev](https://vinish.dev/free-3d-models/delivery-and-postal-vehicles) |

Three.js and Meshoptimizer are MIT licensed. The vendored Basis Universal decoder is Apache-2.0. Its upstream license is included alongside the decoder.

## Winter redesign assets

- `public/winter-pass.webp` is original generated winter pass artwork commissioned for this redesign. The 1672 × 941 WebP is approximately 123 KB and serves as both the landing photograph and static journey fallback. It depicts a fictional truck and route.
- `src/winterJourney.ts` builds the original truck, snow, terrain and flora from Three.js geometry, vertex colours and a local canvas decal. It uses the project's existing MIT-licensed Three.js dependency and its rounded-box geometry add-on. The scene has no third-party model, texture or font downloads.
- Legacy illustration entries below document earlier assets retained in the repository.

| Resource | Origin and usage |
| --- | --- |
| artwork/valley.png → public/valley.webp | Original AI-generated anime-style countryside panorama for this project, 549 kB on the site. Dashboard view of the approaching cab. Road and truck are painted, with no routing or tracking function. |
| artwork/journey.png → public/journey.webp | Original AI-generated portrait art, 363 kB on the site. Reference 03 inspired the trailing perspective, curved road, bright cargo, farm terraces and distant clouds. Shown up to 700 CSS pixels wide. |
| artwork/dawn.png → public/dawn.webp | Original AI-generated fictional volunteer and winter mountain illustration for directory banners, 449 kB on the site. No claim of real personnel or facilities. |
| public/mark.svg | In-house vector blanket inside a pin, adapted from the existing project mark. Navigation and favicon. |
| src/Icon.tsx, public/winter.svg | Existing project icons and retained legacy scenery. |
| src/blankets.ts | Original procedural layered rounded textile geometry and generated check textures. Hemisphere and directional light with shadow plane. Illustrative stack size is independent of stock counts. |
| src/Viewer.tsx, src/scene.ts | Lazy-loaded Three.js renderer, resize and visibility handling, frame scheduling, disposal, drag and button camera control, static mark fallback. |
| src/Motion.tsx, src/motionPreference.ts, src/index.css, src/App.css | Original counter, reveal and transition utilities with persisted motion controls and system preference support. Georgia and Segoe UI use system fonts. |
| three 0.187.0, @types/three 0.187.0 | npm packages, MIT. See installed package licences. RoundedBoxGeometry comes from Three.js addons. |
| src/EntityArt.tsx and src/collections.ts | Original illustrative SVG avatars and shelter scenes derived from type and stable ID. Available as fallbacks for any record. No portrait URLs, submitted documents or actual facility photos used. |
| src/Directory.tsx | The Phase 1 Filmstrip thumbnails and the selected illustration share the entity's API identifier. The shared synthetic JSON supplies data only. No mock artwork depends on a display name, coordinates or list order. |

## Supplied references reviewed

The approved reference bundle is under ../blanket-run-frontend-reference/. All 14 supplied SHA256SUMS entries matched when checked. Inspected all four WebP references and reviewed the Filmstrip text, including its React wrapper, animation, dependency paths and shared styles. None of these files are runtime dependencies. Original PNG art is retained outside Vite's public directory. The dashboard requests only the matching landscape or portrait WebP.

- design-references/01-cinematic-sunset.webp, 02-rainy-forest.webp, 03-countryside-journey.webp and 04-golden-fields.webp inform the visual direction. Reference 03 is primary.
- design-references/filmstrip-source.txt supplies the CharacterCarousel React wrapper, raw HTML Filmstrip deck and shared CSS. The bundle omits character-wave.html and fonts/fragment-mono.woff2. The iframe uses wildcard messaging and embeds static portraits and profile data. No licence for reusing that code or those portraits was established. Do not pass private data into it. Use original React rendering and stable IDs. Reserve the full cinematic Filmstrip for Phase 2B.

## Deferred assets

The Lottie truck remains a reference URL. Phase 2B can reuse the ID-based illustrations and original runtime assets for the cinematic directory transitions. The original reference images and embedded reference portraits stay outside the app.
