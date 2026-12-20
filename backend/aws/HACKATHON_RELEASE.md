# BLANKET RUN hackathon release handoff

## Submission release

Use GitHub `integration/local-test` at
`ca2b664e5f90d5f67fcfc5496bde40b9835b7805` as the frozen frontend source.
The browser demo needs no account and supports administrator, donor,
collection centre, shelter and volunteer. They share a synthetic ledger
within the same document. A second session starts at the baseline. The
demo covers donation, receipt verification, allocation, pickup and
confirmed delivery. Reset is local and requires confirmation.

There is no deployed Step 9F anonymous demo API. The public demo uses the
reviewed browser-only adapter. An AWS write-backed demo would need a
separate session and tenant model, storage, bounded traffic and expiry,
API integration, and proof that visitors cannot reach operations data.
That work is outside the submission path and should wait for a coordinated
review. Anonymous `401` from the operations API is expected.

## Architecture

```text
Public visitor ──> React Public Demo ──> in-browser synthetic ledger
Operator ────────> React Secure Operations ──> Cognito hosted sign-in with MFA
                   └─ access token ──> API Gateway ──> Lambda / FastAPI ──> DynamoDB
EventBridge Scheduler ──────────────> expiry Lambda ────────────────────> DynamoDB
                                               failures ──> SQS / CloudWatch
```

| Service | Role in the release |
| --- | --- |
| Amplify Hosting | Proposed static HTTPS host for the React release, pending rollout authorization |
| API Gateway HTTP API | Existing Sydney HTTPS API, exact CORS origins and JWT protection on 30 of 31 routes |
| Cognito | Existing public browser client, Authorization Code with PKCE, mandatory TOTP MFA, and refresh rotation |
| Lambda and FastAPI | Contract-validated API and separate reservation expiry worker |
| DynamoDB | 17 on-demand tables. Conditional transactions enforce inventory, demand, and custody |
| EventBridge Scheduler | Existing enabled one-minute pre-pickup expiry sweep |
| CloudWatch and SQS | Operational logs and alarm, and the failure queue for asynchronous expiry |
| S3 | Existing private, versioned deployment artifact storage for Lambda |

Routes and public-demo weather are labelled simulated. The standalone
Amazon Location routing probe is separate from the deployed behavior.

## Evidence and live write scope

- Release preflight passed 175 backend regression tests, 44 DynamoDB Local
  tests and six shared contract tests. CloudFormation lint passed for the
  Cognito, DynamoDB and serverless templates. A read-only AWS reconciliation
  verified all 17 tables and 5,000 available blankets, 1,000 delivered, and
  zero reserved or in transit. Public API health returned HTTP 200 and
  anonymous dashboard access returned HTTP 401.
- [Authenticated live API verification](STEP_7F_EVIDENCE.md) records the
  13 deployed GET operations and protected route checks.
- [Live DynamoDB contention evidence](../../docs/STEP_4_AWS_TEST_EVIDENCE.md)
  records the earlier 12 isolated concurrency and lifecycle scenarios.
- [Scheduler rehearsal and cleanup](STEP_8B_EVIDENCE.md) and
  [development activation](STEP_8D_EVIDENCE.md) document the expiry worker.
- [Step 9D](STEP_9D_WORKFLOW.md) is tested locally and awaits approval for
  `blanket-run-9d-c41f90ad-race-synthetic-db` in `ap-southeast-2`.
  One pass, 17 on-demand tables, at most two concurrent requests, an
  estimated USD $0.018, and a proposed USD $0.05 approval ceiling.
  Deletion requires separate approval. The submission does not depend on this run.
- The frozen frontend branch contains its own `frontend/STEP_9A_EVIDENCE.md`
  and `frontend/STEP_9C_PUBLIC_DEMO.md`. The public browser pass exercised
  all five roles, donation through verified receipt, and reset with zero
  requests to the live API during the demo.

## Manual Amplify release after resumption

1. Recheck the expected AWS account and `ap-southeast-2`, the frozen
   local and remote commit, and the absence of conflicting Amplify apps.
   Create only the manual static app `blanket-run` and a hosting branch
   such as `submission`. This branch name is an Amplify label for the ZIP
   and does not change Git. Use the assigned default HTTPS hostname.
2. Start with the frozen checkout in `D:\blanket-run-integration\frontend`
   and use Node 22 with the lockfile. Use a new ignored output location.
   Set `VITE_USE_MOCKS=false`, `VITE_READ_ONLY=true` and
   `VITE_API_BASE_URL` to the deployed stack's `ApiBaseUrl`. Set
   `VITE_COGNITO_ISSUER`, `VITE_COGNITO_CLIENT_ID` and
   `VITE_COGNITO_BASE_URL` to the existing public client outputs.
   Set `VITE_COGNITO_REDIRECT_URI` to the exact HTTPS origin plus
   `/auth/callback`, `VITE_COGNITO_LOGOUT_URI` to the origin plus
   `/`, and `VITE_COGNITO_SCOPES` to `openid email blanket-run/access`.
   Use fresh session environment values for the build. Avoid overriding
   the approved public settings with a developer-specific environment file.
3. Run `npm ci` and `npm run build -- --outDir .step10a.local/submission`.
   Validate that directory for unexpected files and credential patterns.
   ZIP its contents with `index.html` at the archive root and record the
   SHA-256. Configure a 200 rewrite of `/auth/callback` to `/index.html`.
   Use Amplify CreateDeployment, upload the prebuilt ZIP to its returned
   presigned URL without logging it, then StartDeployment with the job ID.
   Verify the job reaches `SUCCEED`. Keep the approved artifact for rollback.
4. Inspect a separate Cognito CloudFormation UPDATE change set that adds
   the exact HTTPS callback/logout pair and retains both localhost URLs.
   Use the [additive client template](cognito.template.yaml), keep
   `FrontendOrigin` at its deployed value, and set its optional
   `ProductionFrontendOrigin` to the new HTTPS origin. Its blank
   default keeps the localhost-only behavior and supports rollback. Separately
   set the serverless stack's `ProductionFrontendOrigin` parameter to the
   exact new origin while retaining the current expiry state and all other
   parameters. Confirm only the client URL lists and the HTTP API CORS
   properties change, with no replacement.
5. Verify anonymous public demo from the HTTPS origin before distributing
   the URL. Check mobile, refresh, the complete demo workflow, reset and
   network isolation. Confirm the callback rewrite and CORS independently.
   Cognito admin MFA and the authenticated read smoke can be recorded
   separately from the public walkthrough. Roll back by restoring a
   prior approved ZIP or pausing the new site, then remove only the
   newly added Cognito and CORS entries through reviewed updates.

The hosting assumptions from the [Amplify plan](https://github.com/SatyaSailesh/blanket-run/blob/ca2b664e5f90d5f67fcfc5496bde40b9835b7805/frontend/AMPLIFY_HOSTING_PLAN.md)
give about USD $1.06/month before credits and taxes. A prebuilt upload
avoids the assumed 30 hosted build minutes, reducing the illustrative
storage and transfer subtotal to about USD $0.76/month. Confirm account
pricing and the actual hostname at rollout.
[Manual Amplify deployments](https://docs.aws.amazon.com/amplify/latest/userguide/manual-deploys.html)
· [Amplify Hosting pricing](https://aws.amazon.com/amplify/amplifyhosting/)
