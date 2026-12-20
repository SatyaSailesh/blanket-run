# AWS deployment runbook for a synthetic review environment

For deployment against the existing Sydney development tables and Cognito
client, use the [Step 7A serverless handoff](#step-7a--sydney-serverless-deployment-handoff).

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
| `CORS_ORIGINS` | Exact comma-separated HTTPS origins or `http://localhost:5173`, no trailing slash, on API |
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

# Step 7A | Sydney serverless deployment handoff

The [CloudFormation template](aws/serverless.template.json) deploys a regional
HTTP API, its Mangum Lambda, and a separate reservation-expiry Lambda. It
targets AWS region `ap-southeast-2`, the existing
`blanket-run-dev-synthetic` tables and the existing Cognito pool and public
client. The template takes the Cognito IDs from the deployed stack outputs.
It has no database, identity or artifact-bucket resources. Use the procedure
below for this populated environment. The general environment setup above
is for separate environments.

The Step 7B release is an independent HTTPS API for Vite at exactly
`http://localhost:5173`. It uses the existing Cognito callback
`http://localhost:5173/auth/callback` and logout URL
`http://localhost:5173/`. Leave `ProductionFrontendOrigin` empty and
`ExpiryState` set to `DISABLED` for this release.

## Offline release checks

```powershell
$python = ".\backend\.venv\Scripts\python.exe"
& $python -B -m backend.scripts.serverless_template --check
uvx --offline cfn-lint -r ap-southeast-2 -t backend/aws/serverless.template.json
& $python -B -m backend.scripts.package_lambda
& $python -B -m unittest discover -s backend/tests -q
& $python -B -m unittest backend.tests.dynamodb_local -q
```

The generator builds all 31 explicit routes from the frozen OpenAPI
contract. The sole public API operation is `GET /api/v1/health`. HTTP API
handles unauthenticated CORS preflights. The other 30 routes require the
existing issuer, public client ID and `blanket-run/access`. FastAPI verifies
the token independently and reads the current role and entity from the
existing Users table on each request. The Lambda role can only read Users
by key. Gateway authentication, throttling, and integration failures can
return AWS-native errors before FastAPI sees a request. Check their status
codes separately. The application response schemas are unchanged.

The template supplies separate Lambda roles from the existing permission
plan, confined to the development table ARNs and dedicated log groups.
Scheduler can invoke only the expiry alias and deliver failures to its SQS
queue. Each function has a published version and a `live` alias. The API
starts at 512 MiB and 28 seconds. Its stage
limits traffic to 10 requests per second with a burst of 20. The expiry
worker starts at 256 MiB and 60 seconds. Both functions use the shared
concurrency pool under the Sydney account quota of 10. Gateway rate and
burst limits remain in place. Monitor Lambda throttles and adjust polling
during authorized rollout if needed.

Gateway access logs record the request ID, status, integration status and
latency. They omit paths, headers, bodies, query strings and network identities.
Lambda has JSON logging with 14-day retention. Mangum access logging is
disabled and the expiry worker reports only aggregate counts or a generic
failure. The queue accepts scheduler and async Lambda failures separately
and retains them for seven days with SQS-managed encryption. Its CloudWatch
alarm is visible in the console. It has no notification destination.
Schedule activation should include an assigned operator to review alarms
and failed jobs. [AWS HTTP API log fields](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging-variables.html)
and [Scheduler failure handling](https://docs.aws.amazon.com/scheduler/latest/UserGuide/migrate-from-cron.html).

## Commands for the approved deployment window

The approval checkpoint comes before upload or change-set creation. Confirm
the independently approved account ID with STS, the exact Sydney stack
names, the 17 active table definitions and ledger, retained Cognito IDs and
admin mapping. No hosted frontend URL is needed. Use the
[artifact bucket runbook](aws/ARTIFACTS.md) before preparing the serverless
change set. The retained bucket is a separate Sydney stack.

Use `blanket-run-dev-synthetic-serverless` as the new stack name. Set
`$artifactBucket`, `$poolId`, `$clientId` and `$expectedAccount`
from the reviewed deployment inputs. The deployer needs CloudFormation
change-set inspection and execution, the scoped resource management and
role-passing permissions to create the listed resources, plus S3
`PutObject` and checksum/version read access on the release prefix.
The CloudFormation execution identity needs to read the specified artifact
version. The deployer or CloudFormation execution identity also needs the
HTTP API access-log delivery permissions, including log delivery and log
resource policy configuration. Read-only validation requires STS, Describe/Get/List permissions
for the target resources, and DynamoDB reads for reconciliation. Use SDK
credentials only through the approved operator profile and Lambda roles.
See [HTTP API logging permissions](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging.html).

```powershell
$profileName = 'blanket-run'
$regionName = 'ap-southeast-2'
$stackName = 'blanket-run-dev-synthetic-serverless'
$changeName = 'initial-reviewed-release'
$zip = 'backend/.local/blanket-run-lambda.zip'
$actual = aws sts get-caller-identity --profile $profileName --region $regionName --query Account --output text
if ($LASTEXITCODE -ne 0 -or $expectedAccount -notmatch '^[0-9]{12}$' -or $actual -ne $expectedAccount) { throw 'Unexpected AWS account' }
& $python -B -m backend.scripts.dynamo_check reconcile --profile $profileName --region $regionName --approved-account $expectedAccount --prefix blanket-run-dev-synthetic
if ($LASTEXITCODE -ne 0) { throw 'Verify development tables and inventory before deployment' }
$release = & $python -B -m backend.scripts.prepare_serverless --archive $zip --bucket $artifactBucket --pool $poolId --client $clientId | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Invalid release inputs' }
$upload = aws s3api put-object --profile $profileName --region $regionName --bucket $artifactBucket --expected-bucket-owner $expectedAccount --key $release.key --body $zip --checksum-algorithm SHA256 --checksum-sha256 ($release.parameters | Where-Object ParameterKey -EQ 'ArtifactSHA256').ParameterValue --if-none-match '*' | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $upload.VersionId -or $upload.VersionId -eq 'null') { throw 'Expected a new immutable object version. Inspect an existing release before reuse.' }
$parameters = & $python -B -m backend.scripts.prepare_serverless --archive $zip --bucket $artifactBucket --pool $poolId --client $clientId --version $upload.VersionId
if ($LASTEXITCODE -ne 0) { throw 'Parameter creation failed' }
[IO.File]::WriteAllText((Join-Path (Get-Location) 'backend/.local/serverless-parameters.json'), ($parameters -join "`n"))
aws cloudformation create-change-set --profile $profileName --region $regionName --stack-name $stackName --change-set-name $changeName --change-set-type CREATE --template-body file://backend/aws/serverless.template.json --parameters file://backend/.local/serverless-parameters.json --capabilities CAPABILITY_IAM
if ($LASTEXITCODE -ne 0) { throw 'Change-set creation failed' }
aws cloudformation wait change-set-create-complete --profile $profileName --region $regionName --stack-name $stackName --change-set-name $changeName
if ($LASTEXITCODE -ne 0) { throw 'Inspect change-set status' }
aws cloudformation describe-change-set --profile $profileName --region $regionName --stack-name $stackName --change-set-name $changeName
```

Inspect the generated template, artifact version and every change. For an
initial release, all actions should be Add for resources in this one stack.
The existing tables, pool, client, bucket and role bindings must be absent
from the change set. Execute the specific reviewed change set only within
the deployment approval, then wait for `CREATE_COMPLETE`.

```powershell
aws cloudformation execute-change-set --profile $profileName --region $regionName --stack-name $stackName --change-set-name $changeName
if ($LASTEXITCODE -ne 0) { throw 'Change-set execution failed' }
aws cloudformation wait stack-create-complete --profile $profileName --region $regionName --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw 'Inspect stack events' }
```

Use the `ApiBaseUrl` output for the smoke test and, after approval, the
frontend. Verify health, allowed and disallowed CORS, invalid credentials,
scope denial, role and ownership checks, and approved authenticated reads.
Keep tokens and request bodies out of shell history and logs. Record edge
errors and confirm original inventory and binding integrity before exposing
the URL to operators. Persistent routing stays simulated. The approved
synthetic verification-code workflow must exist before any dispatch demo.

## Add the production frontend later

API Gateway sets the browser CORS headers for the public API and handles
preflights. Its CORS configuration takes precedence over integration response
headers. Lambda keeps its localhost setting for application checks and
offline tests. [HTTP API CORS](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-cors.html)

1. Confirm the exact HTTPS origin with the frontend developer. Create an
   UPDATE change set for the existing serverless stack using the deployed
   template and the previous values of all parameters except
   `ProductionFrontendOrigin`. Set that parameter to the approved origin
   without a path or trailing slash. Expect only `HttpApi.CorsConfiguration`
   to change. Reject any replacement or change to routes, functions, aliases,
   roles or scheduling. The API base URL stays the same. [CloudFormation HTTP API update properties](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-apigatewayv2-api.html)
2. For hosted frontend login, separately review an in-place change to the
   existing Cognito client. Append the exact HTTPS callback and logout
   URLs while retaining the localhost URLs, issuer, client ID, scopes,
   code flow and token settings. Use the existing Cognito stack for this
   change. [Cognito client update properties](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cognito-userpoolclient.html)
3. Verify both configured origins and rejection of unlisted origins. Test
   hosted sign-in and a role-scoped API read. To roll back the CORS change,
   set `ProductionFrontendOrigin` to empty in an UPDATE change set. If
   Cognito URLs were also changed, remove only the newly added URLs through
   its own reviewed update.

After live validation the React developer can set `VITE_API_BASE_URL` to
the stack's `ApiBaseUrl` output and `VITE_USE_MOCKS=false`. Keep the exact Vite
origin and follow the [Cognito handoff](aws/COGNITO.md). Use the scope
`blanket-run/access` and send the Cognito access token on protected
requests. POST operations require `Idempotency-Key`.

## Expiry activation and rollback

Expiry starts **disabled**. Before a separate update to `ExpiryState`,
reconcile active reservations, the assigned volunteer and physical
custody. The handler scans the existing Reservations table for due active
holds and releases each candidate through the same conditional transaction
used locally. Version and state checks serialize release against pickup,
and retries reuse the reservation idempotency key. Picked-up blankets
stay with the recorded custodian. Plans, weather cache and route-data
retention use separate workflows. No TTL operation releases inventory.

Enable expiry only after checking live role permissions and the failure
queue, the scan duration for the expected table size and retry handling.
It runs once a minute. Scheduler delivery and Lambda execution each have
one retry and a 120-second event age limit. A 60-second worker timeout
keeps individual runs bounded. A later schedule activation must review
overlap in the shared concurrency pool. Alert on failure
backlog, throttling and overdue active reservations. Review the ledger
before retrying any failed or timed-out job. The next scheduled invocation
can process still-eligible holds with the same safety checks.

For rollback, stop new mutation traffic and assess outstanding holds.
Disable Scheduler through a reviewed update when necessary after assigning
manual expiry coverage for active holds. Reapply the last known-good
S3 key, version and digest with an UPDATE change set. This republishes
compatible versions and repoints the aliases through the stack. Keep a
copy of the prior parameter file. Lambda rollback changes code and
configuration. Confirm data compatibility and reconcile custody separately.
For teardown, review the serverless stack resource list, stop and drain
the schedule, capture audit and failure evidence under the approved
retention policy, then remove only the serverless stack after deletion
approval. Preserve the external DynamoDB and Cognito stacks, the admin
mapping and the shared release bucket.

## Sydney estimate

Illustrative monthly on-demand cost in USD, before free allowances, tax,
storage, egress and retries. Assume 100,000 HTTP calls at 200 ms, 43,200
scheduled calls at 100 ms over 30 days, 0.1 GB of log ingestion, one standard
alarm, one million DynamoDB read request units and 10,000 write request units.

| Component | Estimate |
| --- | ---: |
| HTTP API at $1.29 per million | $0.129 |
| Lambda x86 at $0.0000166667 per GB-second and $0.20 per million calls | $0.213 |
| Scheduler at $1 per million | $0.043 |
| CloudWatch log ingestion at $0.67 per GB plus one alarm | $0.167 |
| DynamoDB at $0.1425 per million read units and $0.71 per million write units | $0.150 |
| **Illustrative subtotal** | **$0.70** |

With expiry disabled, the illustration is about **$0.63 per month** before
additional charges, with zero scheduled calls.

Full-table scans and transaction activity are the main unknowns. Budget
against measured bytes and consumed units after approved testing. S3
versions, CloudWatch storage, DLQ activity and Cognito usage are additional.
[Gateway pricing](https://aws.amazon.com/api-gateway/pricing/),
[Lambda pricing](https://aws.amazon.com/lambda/pricing/),
[Scheduler pricing](https://aws.amazon.com/eventbridge/pricing/),
[CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/), and
[DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/).
