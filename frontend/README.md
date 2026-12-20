# Blanket Run frontend

Blanket Run includes the cinematic winter journey, the Phase 2A shelter request flow and the existing operations workspace. See [progress](PROGRESS.md), [assets](ASSET_REGISTRY.md) and [the next checkpoint](NEXT_STEPS.md). The [approved reference package](../blanket-run-frontend-reference/) defines the cinematic direction and the boundaries for later phases.

## Local demo

Run from `frontend/` with Node 24 or newer. On Windows, use `npm.cmd` if PowerShell restricts scripts.

```sh
npm ci
npm run dev
```

Open the localhost URL printed by Vite. With no environment settings, open **Explore Dataset Demo** and continue with the preselected **Administrator** role for the complete operations view. Pick another role for its scoped workspace. For an explicit development-only override use `VITE_USE_MOCKS=true` in ignored `.env.development.local`. AWS and Cognito settings are optional and can live separately in ignored `.env.hosted.local` for team integration via `--mode hosted`. The demo needs the [shared export](../datasets/README.md) at repository-root `datasets/`, supplied by the backend team on `feature/backend`. The files currently exist locally but are untracked on `feature/frontend`. A fresh clone needs that directory for the demo. Leave the original JSON unchanged.

Vite serves the selected response on each same-origin, loopback demo read. It never packages fixture records in the browser build. Use Vite preview on the same machine for the optimized demo. Standalone static hosting cannot read the fixtures. The admin simulation is for local fictional records only and provides no production authentication. Never use personal data. The two offline reference files are excluded.

The selected dataset role survives reloads in the current tab. **Change demo role** clears it. A page reload resets scenario state. Appending the following query strings before the route exercises the same reader as ordinary navigation.

| Demo path | Expected behaviour |
| --- | --- |
| `/?scenario=empty#shelters` | Empty directory and zero dashboard totals |
| `/?scenario=slow#volunteers` | Visible loading for 1.5 seconds |
| `/?scenario=conflict#centres` | One simulated HTTP 409 per operation, then Retry succeeds |
| `/?scenario=error#dashboard` | One simulated HTTP 503 per operation, then Retry succeeds |

For an optimized demo preview without environment settings, run `npm run build -- --mode demo` followed by `npm run preview`. For the ordinary production build use `npm run build`. Unconfigured production shows a configuration error. Explicit settings take precedence over defaults in all modes.

## Shelter requests

On the winter journey, click the truck or use **Try a shelter request** in the Delivery chapter. The form works with reduced motion or an unavailable WebGL renderer. The local demo gives the form one fictional shelter and its scoped request history. The same-origin Vite demo adapter confirms practice requests in memory. They survive a page reload, reset when the server restarts and stay separate from the admin snapshot and shared JSON files.

In API mode use **Request blankets** and connect with a shelter account. During local development the journey accepts the same development JWT as the operations workspace. The form reads the account's shelter and existing requests and submits the documented `POST /api/v1/requests` with an idempotency key. On a conflict it refreshes demand. If confirmation is unavailable, **Retry submission** reuses the original payload and key. The confirmation displays the returned request ID and status.

## Operations workspace

Open **Explore Dataset Demo** from the journey or go to `#dashboard` and select a demo role. A bookmarked page and its filters are preserved if the selected role can access it. The workspace shows current stock and relief activity from the selected data source. In the shelter and volunteer directories, **Show filmstrip** opens illustrated profiles for the current filtered results. Select a thumbnail or use the left and right arrow keys in the filmstrip. The illustrations represent records by ID and are fictional.

The delivery demo loads detail from the same synthetic history as the list. The map projection contains active deliveries only. The priorities demo applies the backend’s open-request eligibility but retains the exported scores because the public export omits private urgency inputs. Donation, allocation and delivery actions require a local API session. The historical seed contains no active deliveries to mutate. Only the scoped shelter demo accepts in-memory practice requests.

In local API mode, eligible delivery details expose claim, start, pickup, manually recorded simulated position, emergency, verified handover, receipt and pre-pickup cancellation. The API validates role, ownership, active reservations and confirmation codes. The frozen contract supplies confirmation endpoints but no issuance, backup-recommendation or delivery-progress endpoint. The frontend therefore never creates confirmation codes or guesses backups or progress.

## API integration

Set `VITE_USE_MOCKS=false` and `VITE_API_BASE_URL` to the backend URL including `/api/v1`, then restart Vite or rebuild. A configured API URL selects the API. For the dataset demo, leave the API URL unset and use the explicit demo setting. Never put secrets in Vite variables. In local API development, paste the short-lived JWT from the backend dev_token command into the connection form. The token stays in memory until reload. The decoded role only controls navigation. The server enforces authentication, role and ownership.

### Local FastAPI and SQLite

Follow [backend setup](../backend/README.md) once to install its environment and create the ignored signing secret. From the repo root in PowerShell, run:

```powershell
$env:APP_ENV = 'development'
$env:AUTH_MODE = 'local'
$env:REPOSITORY_BACKEND = 'sqlite'
.\backend\.venv\Scripts\python.exe -B -m backend.app.dev_token admin
.\backend\.venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The backend initializes its configured SQLite store only when empty. To use a shelter account, supply its actual ID to `backend.app.dev_token shelter`. In a separate terminal:

```powershell
cd frontend
$env:VITE_USE_MOCKS = 'false'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open `http://localhost:5173/#dashboard`. Enter the development token in the local connection screen.

### Hosted Cognito

For the Cognito browser client, set the approved public issuer, hosted base URL, client ID, redirect URI, logout URI and scopes using [the env example](blanket-run.env.example) and [the backend handoff](../backend/aws/COGNITO.md). Vite and any deployment host must serve `/auth/callback` at the exact registered origin. The hosted flow uses authorization code with PKCE, sends access tokens through the central client, and keeps the session in memory. The backend has no role-discovery endpoint. Hosted navigation checks existing protected reads to determine available workspaces, with every operation still authorized by the API. An account with one assigned shelter can request blankets from the journey. Local development JWTs continue to expose the existing role-specific tools.

Open `#donations` in a local API session with a donor, centre or admin identity. Register using the collection centre's backend ID. A centre or admin can verify a pending donation against the quantity physically received. The dashboard changes after verification. The demo lists synthetic donations with explicit read-only labeling.

Open #allocations to inspect shelter priorities and open requests. Admins can preview a request and approve the proposed reservations. Check the returned task count and unallocated quantity after approval. On conflict, review refreshed demand and preview again. Open #deliveries for scoped tasks and details. Routing is simulated. The read-only demo ranks the exported shelters by their supplied scores and uses exported delivery records for details. All list endpoints currently return complete authorized arrays, so search, filtering and pagination run in the browser. Real requests never switch to fixtures on failure.

## Local checks

Run `npm run lint`, `npm run build` and `node --test test_allocation.mjs test_collections.mjs test_mock_server.mjs`. Run `python -B test_demo.py -v` with the workspace contract dependencies installed to validate all seven exported responses, the assembled map, health, empty state, relationships and dashboard reconciliation. Re-run after any shared export update. No running backend is required for those checks.

## React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
