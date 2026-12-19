# System architecture
```mermaid
flowchart TD
  U[Donor / Centre / Shelter / Volunteer / Admin] --> UI[React + TypeScript + Tailwind]
  UI -->|login| C[Cognito]
  C -->|JWT| UI
  UI -->|HTTPS JSON + bearer token| G[API Gateway]
  G --> L[Lambda + FastAPI adapter]
  L --> B[Business services and policy engines]
  B --> D[DynamoDB transactional repositories]
  B --> R[Amazon Location routing]
  B --> W[Open-Meteo]
  E[EventBridge] --> L
  B --> N[SNS notifications]
  B --> S[S3 private objects]
  L --> CW[CloudWatch]
  Seed[Local synthetic data generator] --> D
```
Frontend hosted on Amplify in final deployment. Cognito authenticates; Gateway validates JWT; backend enforces role and ownership. Lambda runs FastAPI through ASGI adapter (e.g. Mangum); no persistent in-process state or background timers. Start locally with Uvicorn. Backend integration adapters: repository, routing, weather, notification, identity. Use dependency injection to swap local test implementations and AWS implementations. All mutations through backend, never frontend direct DynamoDB access. Poll GET endpoints every 5–15 seconds with backoff; do not claim push/GPS if simulated.
## Repo ownership
- backend/app/api, services, algorithms, repositories, integrations, security, tests: backend developer.
- frontend/src/pages, components, services, hooks: frontend developer.
- infrastructure: AWS teammate (no provision until approval), datasets/scripts generation and QA: data teammate.
- shared contracts/docs: reviewed together. UI types and API paths generated from one source. Shared schema update before feature changes.
## Deployment design
Amplify env VITE_API_BASE_URL includes /api/v1; API Gateway configured so incoming path is /api/v1, validation and CORS for deployed origin. Lambda uses least privilege role; local developers use individual temporary credentials/profile. DynamoDB on-demand with environment-specific table names; CloudWatch logs without secrets; SNS optional; EventBridge scheduled expiry and weather checks. S3 private, retention and restricted signed URLs if enabled. Review service availability, pricing, rules, permissions and budget before actual deployment. No cloud resources created by this starter.
## Local development
React on localhost:5173, Uvicorn on localhost:8000; CORS allow exact origin. Shared API mocks are development contract fixtures, not a working API. Implement local in-memory or DynamoDB Local repository for testing; in-memory lock is not proof of distributed concurrency. Use AWS integration test separately before demo. Frontend centralized client sends JWT and idempotency key; no secrets in VITE variables.
