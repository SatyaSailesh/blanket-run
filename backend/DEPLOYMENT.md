# AWS deployment runbook for a synthetic review environment

For the DynamoDB-only Sydney proposal, use the [dedicated runbook](aws/DYNAMODB.md)
and [table template](aws/dynamodb.template.json). Its development and test
stacks must remain separate from any hosted Lambda deployment.

**Approval boundary.** Phase 5A ends with local validation. The following
cloud steps are a handoff for the AWS owner after explicit account, region,
cost and security approval. No account, deployment, schedule or paid route
is needed for local verification. The production controls below still serve
synthetic records. This version deliberately rejects operational data mode.

## 1. Offline preparation

From the repository root use Python 3.12 and uv. Install the backend developer
requirements as in the [README](README.md). The commands below print review
material, compile a local ZIP and run tests. They never create AWS resources.

```powershell
$python = ".\backend\.venv\Scripts\python.exe"
& $python -B -m backend.scripts.deployment_plan
& $python -B -m backend.scripts.import_seed plan
& $python -B -m backend.scripts.package_lambda
& $python -B -m unittest discover -s backend/tests -q
& $python -B -m unittest backend.tests.dynamodb_local -v
```

The last command requires the local emulator described in the README. Run the
shared contract tests in a disposable checkout. Their generator writes files.
Before enabling a deployment, compare the printed 31 routes and 17 string
partition keys with the selected commit and review the generated IAM statements.
The plan contains placeholders and no provisioning calls. Keep AWS resources
and infrastructure definitions under the AWS owner's control.

The Python 3.12 x86-64 package uses binary Linux wheels from
[requirements-lambda.txt](requirements-lambda.txt). Rebuild the lock only
after dependency review and rerun tests on the resolved versions.

```powershell
uv pip compile backend/requirements.txt --python $python --python-version 3.12 --python-platform x86_64-manylinux_2_34 --only-binary :all: --generate-hashes --no-emit-package uvicorn --no-emit-package click --no-header --output-file backend/requirements-lambda.txt --quiet
```

The output is `backend/.local/blanket-run-lambda.zip`. The build verifies
archive integrity, native modules and expanded size, excludes developer
commands and prints a SHA-256 checksum. Record the checksum of the exact
release artifact. ZIP timestamps can differ between builds. The locally
checked archive was 27,486,984 bytes compressed and 52,936,840 expanded.
A Linux x86-64 Python 3.12 smoke test used mocked AWS clients. Test again
on a matching Lambda runtime after approval. See [Python packaging](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html)
and [Lambda quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html).

## 2. Account, data and access preparation

1. Verify the target account with temporary operator credentials. Select a
   commercial AWS region that supports the chosen Cognito pool, HTTP API,
   Lambda, DynamoDB and Amazon Location Routes operations and travel modes.
   Check map coverage, privacy terms, allowed retention and pricing. Record
   owner, cost centre, approval, retention period and cleanup date. Configure
   cost alerts and usage limits before enabling any traffic.
2. Choose a distinct lowercase prefix ending in `-synthetic` (61 characters
   maximum, starting with a letter, using letters, digits and hyphens). Use that
   exact value everywhere. Create each table in the plan under
   `<prefix>-<name>` with its single string partition key and no sort key.
   Start with on-demand capacity, encryption and the approved backup policy.
   The current adapter reads base tables directly. No index or TTL process
   may release inventory. Reserve expiry is an explicit transaction.
3. Keep the API and schedules disabled during the initial import. Use the
   temporary import role and an empty dedicated prefix. No other writer may
   use that prefix until reconciliation passes. Never load frontend fixtures
   as database records.
4. Configure Cognito and create reviewed Users bindings separately from the
   seed. Never turn a synthetic volunteer profile directly into a login.

### Import and reconcile

The [importer](scripts/import_seed.py) runs the single authoritative
generator in memory and validates all relationships and the ledger. It uses
the same private metadata mapping as SQLite. The offline plan contains 1,100
model rows, including 200 needs and 20 emergency exercises, plus 170 normalized
contact guards. The measured encoded row manifest was 561,424 bytes. Compare
the SHA-256 manifest with the reviewed release before applying. The digest
covers private synthetic fields too. Do not print the rows.

On an existing local emulator with the planned tables, use a loopback port.

```powershell
& $python -m backend.scripts.import_seed apply --local-port 8000 --prefix review-synthetic
& $python -m backend.scripts.import_seed verify --local-port 8000 --prefix review-synthetic
```

Choose the emulator's port, separate from Uvicorn. The opt-in emulator test
creates its own in-memory tables on a random port. For the **future authorized
cloud import only**, substitute the approved account, region and prefix.
These commands make real service calls and may incur charges.

```powershell
& $python -m backend.scripts.import_seed apply --profile $profileName --approved-account $account --region $region --prefix $prefix --expected-sha256 $reviewedHash
& $python -m backend.scripts.import_seed verify --profile $profileName --approved-account $account --region $region --prefix $prefix
```

Use the independently approved account and offline plan digest. The cloud
path checks the caller via STS and all table definitions via DescribeTable.
Combine the metadata policy with the appropriate data policy. Each of 16 transactions
uses up to 80 conditional creates and an atomic audit marker. Restart the
same apply command after an interruption. Complete matching chunks are skipped.
Modified records, unexpected keys, missing parts of a recorded transaction
and prior application activity stop the import. Never bypass a mismatch with
an overwrite. Reconcile exact records before opening traffic. Verification
scans all managed tables except Users and compares the stored values with the
validated seed. The expected opening balance is 6,000 verified, 1,000
historically received, 5,000 available and zero reserved or in transit.
After traffic begins the seed comparison is intentionally no longer valid.
For ongoing checks reconcile opening balances, later accepted quantities,
physical stock, current custody and confirmed receipts against audit events.

## 3. Identity and configuration

Review the [Step 6 Cognito runbook](aws/COGNITO.md) and its separate template
before provisioning. Create a public Cognito app client without a client secret. Use authorization
code flow with PKCE, approved HTTPS callbacks and sign-out URLs, a resource
server scope `blanket-run/access`, short token lifetimes and MFA for privileged
operators. Require administrator review for role and ownership assignments.
Set the access token's client ID to the configured client. If an audience
claim is present this implementation also requires it to equal the client ID.
Use the standard regional issuer. Resource-bound tokens with another audience
require a separately reviewed configuration change.

Provision each Users row through an independent trusted administrative path.
Its string `user_id` equals the verified Cognito `sub`. Its string `issuer`
must equal the exact configured regional issuer URL. Its `approved` value
is a DynamoDB Boolean. Its `role` is one of `admin`, `centre`, `shelter`,
`volunteer` or `donor`. A centre, shelter or volunteer requires an exact string
`entity_id`. Confirm that the intended facility or volunteer owns that ID.
Donor ownership uses the subject. Disable the binding to revoke API access.
A consistent lookup occurs on every protected request. Neither frontend
claims nor an editable user profile grants authorization.
See [Cognito token verification](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html).

| Setting | Value and function |
| --- | --- |
| `APP_ENV` | `production` on all three functions |
| `AUTH_MODE`, `REPOSITORY_BACKEND` | `cognito`, `dynamodb` on the API |
| `DATA_MODE` | `synthetic` on all three |
| `AWS_REGION` | Supplied by the Lambda runtime, matching the pool and tables |
| `TABLE_PREFIX` | Identical approved prefix, for example `review-synthetic` |
| `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID` | Regional pool and public client ID on API |
| `COGNITO_SCOPE` | `blanket-run/access` on API |
| `CORS_ORIGINS` | Exact comma-separated HTTPS origins, no trailing slash, on API |
| `ROUTING_MODE`, `ROUTING_FALLBACK` | `simulated`, `disabled` for Step 6 |
| `WEATHER_MODE` | `open_meteo` on the weather function only after approval |
| `PLAN_SECONDS`, `RESERVATION_SECONDS` | Default 300 and 900 on API |
| `PRIORITY_POLICY`, `WEATHER_POLICY` | Optional reviewed JSON policy overrides from the README |

Keep `LOCAL_JWT_SECRET`, `LOCAL_DB_PATH`, endpoint overrides, AWS profiles and
static AWS credentials out of the deployment. The handler reads the runtime
environment directly, with no developer dotenv loading. Use Lambda roles.
Never put a secret in Vite configuration. Any future private provider secret
belongs in a dedicated managed secret with narrowly scoped access and rotation.
Do not log request bodies, query strings, headers, codes, tokens, raw location
reports, contacts or document references. Use IDs, operation, status, latency
and aggregate counters. Restrict access and set log retention.

## 4. Runtime and least privilege

Create separate execution roles and log groups for `<prefix>-api`,
`<prefix>-expiry` and `<prefix>-weather`. Grant the Lambda service trust on
each execution role. Apply the matching output of
[deployment_plan.py](scripts/deployment_plan.py) after substituting region,
account and prefix. Validate permissions using IAM Access Analyzer and a
staging smoke test. Keep the temporary import role independent of the functions.

- The API can read approved Users records and transactionally modify business
  data. It can only update an existing verification challenge. It cannot issue
  one or administer Users. The Step 6 plan excludes paid routing permissions.
- Expiry scans Reservations and updates only linked holds, deliveries, centres,
  shelters, requests and volunteers. Weather scans Shelters and writes forecasts
  and cache records. Both need audit and idempotency access.
- The importer can scan application tables and conditionally put seed rows and
  audit markers. It cannot provision, modify or delete tables. Remove the role
  assignment immediately after reconciliation.
- Transaction permissions apply to underlying item operations and condition
  checks. See [DynamoDB transaction IAM](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html).
  No Lambda role needs general table administration, IAM administration or
  a notification-provider grant for this phase.

Use the same ZIP with the three distinct handler names in the plan.
Start the API at 512 MiB and 28 seconds, expiry at 256 MiB and 60 seconds,
and weather at 512 MiB and 600 seconds. These are sizing assumptions.
Load-test and adjust. Configure conservative concurrency limits and alarms.
Allow HTTPS egress for JWKS, AWS services and approved weather requests.
Check VPC egress and NAT charges before adding network components.

## 5. HTTP API and schedules

1. Configure a regional HTTP API with the `$default` stage and Lambda proxy
   [payload format 2.0](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html).
   Keep `/api/v1` in the forwarded path. Use the plan's explicit method/path
   pairs. Do not expose a catch-all privileged integration or a public Lambda URL.
   Limit the Lambda resource policy to the approved API Gateway source ARN.
2. Configure the [JWT authorizer](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html)
   using the exact issuer and client ID, with Authorization as the source.
   Require the scope for all 30 protected operations. Only `GET /api/v1/health`
   is public. Keep browser preflight unauthenticated. Mirror the exact FastAPI
   origin and header allowlist in [Gateway CORS](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-cors.html).
   Gateway controls the returned CORS headers when configured. Check blocked
   and allowed origins. Validate edge rejection bodies separately because
   Gateway-generated 401, 403 and throttling errors can bypass FastAPI's Error
   handler. Do not assume full edge conformance before testing.
3. Use the same idempotency key for retries and never combine multiple
   authorization or idempotency headers. The v2 adapter rejects ambiguous
   comma-merged values. Apply route-specific throttles and avoid caching
   authenticated responses. Keep development docs disabled.
4. Configure a separate EventBridge Scheduler execution role with
   `lambda:InvokeFunction` on the two job aliases only. Restrict trust by
   source account and schedule group. Use a one-minute expiry interval and
   a 30-minute weather interval as initial proposals. Set weather target input to
   `{"id":"<aws.scheduler.schedule-arn>/<aws.scheduler.scheduled-time>"}`.
   This preserves the replay key across retries of a scheduled occurrence.
   Expiry accepts `{}`. Configure bounded retries, failure alarms and an approved
   dead-letter destination before activation. See [Scheduler execution roles](https://docs.aws.amazon.com/scheduler/latest/UserGuide/setting-up.html)
   and [target input attributes](https://docs.aws.amazon.com/scheduler/latest/UserGuide/managing-schedule-context-attributes.html).
5. Step 6 uses the simulated routing provider. A future Amazon Location rollout
   would use a centre or handover waypoint. Real cache hits retain their
   original calculation timestamp. There is no automatic simulated fallback.
   The Step 5B application guard prevents paid SDK sends. Keep it in place.
   The [routing rollout checks](aws/ROUTING.md) require provider and overlay
   clearance, isolated disposable storage, verified expiry monitoring and
   separate approval. The 17-table deployment plan excludes the proposed
   RouteData table, its cleanup worker and browser Maps permissions.
   A route call limit or time budget
   can leave a request partially planned. Only evaluated journeys can appear.
   With no usable route before budget exhaustion, the preview returns 503.
   Test with realistic latency and avoid automatic retry storms. Local
   tests use synthetic journeys.

## 6. Usage assumptions and rollout gates

| Workload | Estimated resources |
| --- | --- |
| One seed | 1,270 data and contact puts plus 16 audit puts, 16 write transactions. Initial apply uses two reconciliation passes. A separate verify adds one. |
| One reservation | Nine item actions in the child transaction, plus preview and final replay transactions, reads and any contention retries |
| 30-day schedules | 43,200 expiry and 1,440 weather invocations. Fifty distinct sites refreshed every interval imply up to 72,000 forecast requests before retries and 144,000 at two attempts. |
| Ten operators polling three endpoints every 15 seconds for eight hours | 57,600 HTTP invocations per day and up to that many user binding reads. At an assumed 200 ms and 512 MiB, about 5,760 GB-seconds per day for the API alone. |
| 100 allocation previews | Up to 5,000 routing calls at the default cap, including attempts. Cache hits can reduce that. Recovery and replanning can add calls on other invocations. |

The estimates exclude monitoring, provider charges, backup storage, egress
and extra retries. Item sizes, transactional billing, scans and retention
determine actual consumption. Recalculate using the approved region's
[DynamoDB](https://aws.amazon.com/dynamodb/pricing/), [Gateway](https://aws.amazon.com/api-gateway/pricing/),
[Lambda](https://aws.amazon.com/lambda/pricing/) and [Location](https://aws.amazon.com/location/pricing/)
rates. Confirm the external weather service's terms and quotas. No free tier
or dollar savings are assumed.

Before any traffic, exercise JWT rejection, cross-entity denial, duplicate
headers, CORS preflight, wrong codes, stale weather, real route throttling,
concurrent stock and demand, expiry races, rollback, replay after timeout and
recovery after redeployment. Verify service limits against [DynamoDB item size](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Constraints.html)
and [HTTP API integration limits](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-quotas.html).
Watch duration, 409 and 503 rates, conditional conflicts, scan consumption,
delayed expiry, failed refreshes, custody mismatches and delivery discrepancies.
The synthetic role has no production code issuer. Do not start live dispatch
until the separately approved private delivery mechanism works end to end.

## 7. Rollback and cleanup after an authorized deployment

1. Stop new mutations, pause weather schedules and let active transactions
   settle. Reconcile every open hold and physical custodian before stopping
   expiry. Never restock goods already collected based solely on elapsed time.
2. For rollback, move aliases back to the last compatible build. Preserve
   records, code-attempt state, replay keys and audit history. Do not rerun
   the seed importer over an active environment.
3. For teardown, verify account, region, prefix, owner and the list of
   resources created for this deployment. Take the approved export or backup
   and verify restoration. Obtain explicit destructive-action approval.
4. Remove only the confirmed environment's schedules, invoke permissions,
   API mappings, functions and obsolete versions. Revoke role bindings and
   dedicated clients. Keep shared identity pools, domains, keys and storage.
5. After retention and recovery sign-off, remove dedicated tables, backups,
   deployment objects, log groups, alarms, dead-letter queues and IAM roles.
   Check for retained snapshots, network charges, orphaned endpoints and
   ongoing billing. Record the final reconciliation and cleanup owner.
