# Sydney DynamoDB integration proposal

**Pending approval.** Only the offline commands and the read-only preflight
are appropriate now. The commands under provisioning, import, API access,
race tests and cleanup are instructions for separately authorized work.
Use PowerShell from the repository root. Stop on any failed command.

## Tables and access patterns

The [CloudFormation template](dynamodb.template.json) is generated under
`backend/` for the AWS owner to review. It creates exactly 17 regional
DynamoDB Standard tables per stack. Every name starts with the supplied
prefix and a hyphen. Use `blanket-run-dev-synthetic` for the development stack.
The optional race stack is isolated and disposable.

[Repository keys](../app/dynamo_repository.py) and the generated template
use a single string partition key per table. There are **no sort keys,
local secondary indexes or global secondary indexes**. The last column lists
potential future indexes from the [logical schema](../../docs/DATABASE_SCHEMA.md).
The repository currently uses consistent item reads, paginated base-table
scans and conditional transactions. Adding an unused index would replicate
data and increase write costs.

| Table suffix | Partition key (S) | Future index or purpose |
| --- | --- | --- |
| Users | user_id | Cognito subject binding, never seeded |
| Centres | centre_id | Status |
| Shelters | shelter_id | Population, commitments, weather |
| Volunteers | volunteer_id | Availability by status |
| Applications | application_id | Private pending profiles |
| Donations | donation_id | Centre and created_at |
| Requests | request_id | Shelter and status |
| Plans | plan_id | Preview and durable approval progress |
| Reservations | reservation_id | Status and expires_at |
| Deliveries | delivery_id | Volunteer and status, shelter and updated_at |
| AuditEvents | event_id | Entity and time would require a new projection |
| Idempotency | key | Request fingerprint and committed result |
| WeatherCache | location_key | Forecast observations |
| UniqueContacts | key | Contact and applicant uniqueness |
| VerificationCodes | delivery_id | Private verification state |
| Needs | need_id | Seeded population and need history |
| EmergencyScenarios | scenario_id | Seeded exercises |

The last two tables are required by the storage adapter and importer in
addition to the 15 tables in the shared schema. Audit changes can span
multiple entities. There is no single indexed top-level entity field.
Keep authoritative reservation checks on the base rows even if indexes
are added later. No TTL runs on holds or retry records. Reservation expiry
requires the existing conditional sweep.

Use on-demand billing, [default AWS-owned encryption](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/EncryptionAtRest.html)
and project, environment and synthetic-data tags. The template includes no
streams, replicas, PITR, customer-managed keys, IAM resources, functions,
notifications or schedules. Stack creation below enables
[termination protection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-protect-stacks.html).
Explicit stack deletion deletes its tables and contents. Replacement retains
the old table for manual review. Keep this disposable setup separate from
hosted or operational environments.

## Offline commands

Use Python 3.12, AWS CLI v2 and a local virtual environment. The development
requirements include `botocore[crt]` for `aws login` session credentials.
Let pip resolve `awscrt` with Botocore. The [Botocore login provider](https://github.com/boto/botocore/blob/develop/botocore/credentials.py)
uses the CRT library. Use the named profile only on a trusted workstation.
Keep login caches, credentials and the local JWT secret outside Git and the
frontend. The Lambda lock remains separate.

```powershell
$python = ".\backend\.venv\Scripts\python.exe"
& $python -m pip install -r backend/requirements-dev.txt
& $python -m pip check
& $python -B -m backend.scripts.dynamo_template
& $python -B -m backend.scripts.import_seed plan
& $python -B -m backend.scripts.deployment_plan
& $python -B -m unittest discover -s backend/tests -q
& $python -B -m unittest backend.tests.dynamodb_local -q
```

The last command requires Java and the local JAR described in the
[README](../README.md). The tests create ephemeral emulator tables with
the template's key definitions. To regenerate the template after a reviewed
repository change, run `& $python -m backend.scripts.dynamo_template --write`,
check the diff, then lint locally with
`uvx cfn-lint --regions ap-southeast-2 --template backend/aws/dynamodb.template.json`.
The linter may download dependencies.

## Read-only preflight

Authenticate with the existing `blanket-run` profile. If the login expires,
renew it through the approved AWS login workflow. The expected account must
come from an independently reviewed account ID. Never automatically trust
the account that happened to answer an STS request.

```powershell
$profileName = "blanket-run"
$region = "ap-southeast-2"
$prefix = "blanket-run-dev-synthetic"
$stack = "$prefix-db"
$account = Read-Host "Expected 12-digit AWS account ID"
$awsArgs = @("--profile", $profileName, "--region", $region, "--no-cli-pager")
function Assert-BlanketRunTarget {
    if ($region -ne "ap-southeast-2" -or $profileName -ne "blanket-run" -or $account -notmatch '^[0-9]{12}$') { throw "Unexpected AWS target" }
    $caller = aws sts get-caller-identity @awsArgs --query Account --output text
    if ($LASTEXITCODE -ne 0 -or $caller -ne $account) { throw "AWS account mismatch" }
}
Assert-BlanketRunTarget
aws dynamodb list-tables @awsArgs --query "length(TableNames)" --output json
aws cloudformation validate-template @awsArgs --template-body file://backend/aws/dynamodb.template.json
$targetArgs = @("--profile", $profileName, "--region", $region, "--approved-account", $account, "--prefix", $prefix)
```

The read-only check for this proposal authenticated, found zero DynamoDB
tables and passed CloudFormation template validation in Sydney. Validation
does not prove deployment permissions or transaction behavior.

Local verification passed 106 backend tests, 6 shared contract tests and
34 DynamoDB Local executions. The emulator exercised all five race scenarios
and detected deliberate balance drift. A separate Chrome check against
Uvicorn and the emulator returned 401 without credentials and showed the
5,000 available, 1,000 delivered and zero reserved balances after login.
These results cover synthetic records only. No AWS table was created,
seeded or used for a write test.

## Required permissions

Use separate temporary grants. Scope data access to the approved region,
account and exact table ARNs. The [policy generator](../scripts/deployment_plan.py)
prints reviewable statements with `<region>`, `<account-id>` and `<prefix>`
placeholders. Substitute the actual target before IAM review. No command in
this preparation attaches a policy.

| Operator | Permissions |
| --- | --- |
| Preflight | STS GetCallerIdentity, `dynamodb:ListTables` and `cloudformation:ValidateTemplate`. Listing and validation are separate from data access. |
| CloudFormation operator | `cloudformation:CreateStack`, `DescribeStacks`, `DescribeStackEvents`, `ListStackResources` and `UpdateTerminationProtection`. Reserve `DeleteStack` for approved teardown. Use `iam:PassRole` only for a specifically approved execution role if one is supplied. |
| Stack execution | Scope DynamoDB `CreateTable`, `TagResource` and `DeleteTable` for rollback or teardown to the stack's names. The regional read handler lists `DescribeTable`, `DescribeTimeToLive`, `DescribeContinuousBackups`, `DescribeContributorInsights`, `DescribeKinesisStreamingDestination`, `GetResourcePolicy` and `ListTagsOfResource`. No application role needs table administration. |
| Metadata | `metadata` permits `DescribeTable` on all 17 tables. Combine it with the relevant data role for profile-based tools. |
| Import | `import` permits scans outside Users and transactional puts for seed rows and audit markers. Revoke it after verification. |
| Read-only verification | `verify` permits scans outside Users and point reads for smoke checks. It can access private synthetic fields. Restrict this to trusted operators. |
| Development API | `development` allows the business reads and transactional writes plus standalone conflict audits. No Cognito Users access or Amazon Location grant. |
| Step 6 development API | `cognito_development` adds only `GetItem` on Users to the business policy. Review [Cognito configuration](COGNITO.md) before switching. |
| Isolated tests | `race` grants test fixture writes, reservations, read checks and a count-only Users scan on a dedicated race prefix. Never grant it on development tables. |

DynamoDB checks the underlying item actions for
[transactional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html).
The policies restrict those writes with `dynamodb:EnclosingOperation`.
CloudFormation permissions and IAM enforcement still require live testing.
The Sydney `AWS::DynamoDB::Table` handler metadata also lists actions for
optional features. This template omits those features. Review the applicable
subset with the AWS owner before allowing a deployment. Use
`cloudformation:DescribeType` to inspect the published handler metadata.

## After provisioning approval only

Confirm the account, budget, prefix, rollback policy and expiration date.
The following creates a new stack. An existing stack with the same name
causes creation to fail. Keep the API and all other writers stopped.

```powershell
function New-BlanketRunSyntheticStack([string]$TablePrefix) {
    Assert-BlanketRunTarget
    if ($TablePrefix -notmatch '^blanket-run-(dev|[a-z0-9-]+-race)-synthetic$') { throw "Unexpected prefix" }
    $name = "$TablePrefix-db"
    aws cloudformation create-stack @awsArgs --stack-name $name --template-body file://backend/aws/dynamodb.template.json --parameters "ParameterKey=TablePrefix,ParameterValue=$TablePrefix" --enable-termination-protection
    if ($LASTEXITCODE -ne 0) { throw "Stack creation failed" }
    aws cloudformation wait stack-create-complete @awsArgs --stack-name $name
    if ($LASTEXITCODE -ne 0) { throw "Inspect stack events before continuing" }
}
New-BlanketRunSyntheticStack $prefix
aws cloudformation list-stack-resources @awsArgs --stack-name $stack --query "StackResourceSummaries[].PhysicalResourceId"
& $python -B -m backend.scripts.dynamo_check schema @targetArgs
```

Record the stack ID. Before using a table, profile-based tools check the
STS account, region-specific ARN, ACTIVE state, key type and shape, index
absence and on-demand mode for all 17 tables. They ignore configured service
endpoint overrides. The metadata checks do not seed the database.

### Import only after separate data-write approval

The [importer](../scripts/import_seed.py) uses the [authoritative generator](../scripts/generate_dataset.py)
in memory. It writes 1,100 model rows and 170 contact guards, plus 16 audit
markers. Compare the offline plan to the digest below before authorizing
this version. Keep the prefix exclusive until all checks succeed.

```powershell
$reviewedHash = "037e502c80a231905206c03b942d43abc513ee36801cbe5d95294d92a92e2553"
Assert-BlanketRunTarget
& $python -B -m backend.scripts.import_seed apply @targetArgs --expected-sha256 $reviewedHash
if ($LASTEXITCODE -ne 0) { throw "Inspect the interrupted import before retry" }
& $python -B -m backend.scripts.import_seed verify @targetArgs
if ($LASTEXITCODE -ne 0) { throw "Seed mismatch" }
& $python -B -m backend.scripts.dynamo_check smoke @targetArgs
if ($LASTEXITCODE -ne 0) { throw "Smoke check failed" }
& $python -B -m backend.scripts.dynamo_check reconcile @targetArgs
if ($LASTEXITCODE -ne 0) { throw "Inventory mismatch" }
```

Each transaction inserts up to 80 conditionally absent data rows and its
marker. A retry skips intact chunks. Drift, partial chunks and unexpected
application records halt the import. The entire seed spans 16 transactions,
so interrupted imports must finish before opening traffic. Users are managed
independently. Never overwrite data to fix a failed verification.

Expected initial totals are 6,000 verified, 1,000 received, 5,000 available,
zero reserved and zero in transit. The exact seed comparison applies only
before activity. After activity, pause writes and use `reconcile`. It checks
accepted donation quantities, facility opening balances, active reservations,
custody, request and shelter commitments, receipts and driver assignments.
[Strongly consistent scans](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Scan.html)
do not give a single snapshot across tables.

### Enable the local API only after verification and write approval

Use an isolated shell, the existing ignored local JWT secret and the approved
development role. Run only on a trusted machine bound to loopback. Keep
`APP_ENV=development` and `DATA_MODE=synthetic`. Profile authentication
controls AWS access. The local JWT controls application access and is never
a production identity. A successful POST can now change cloud records.

```powershell
$env:AWS_PROFILE = $profileName
$env:AWS_REGION = $region
$env:AWS_EXPECTED_ACCOUNT_ID = $account
$env:TABLE_PREFIX = $prefix
$env:APP_ENV = "development"
$env:AUTH_MODE = "local"
$env:DATA_MODE = "synthetic"
$env:ROUTING_MODE = "simulated"
$env:REPOSITORY_BACKEND = "dynamodb"
& $python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The server never provisions or auto-seeds DynamoDB. Invalid configuration
or failed AWS checks abort startup. Use the README login steps and check the
authenticated dashboard. Stop the server and close this shell or explicitly
set `$env:REPOSITORY_BACKEND = "sqlite"` to resume local storage.
The local expiry, demo-code and weather commands are SQLite-only. This stack
has no automatic expiry job or private code delivery. Do not use it for live
dispatch. The separate Lambda entry point requires Cognito and its execution
role. No production identity or routing setup is included here.

### Optional concurrency tests require separate approval

The [AWS race runner](../tests/aws_reservations.py) is outside automatic
test discovery. It uses the same conditional reservation cases exercised by
SQLite and the emulator, with synthetic fixtures, simulated routing and a
fixed test clock. Use an exclusive empty stack per scenario. Each adds 17
temporary tables. Never seed it. A nonempty table stops the test before
fixture writes. No rows are automatically deleted.

```powershell
$case = "stock"
$racePrefix = "blanket-run-$case-race-synthetic"
New-BlanketRunSyntheticStack $racePrefix
$raceArgs = @("--profile", $profileName, "--region", $region, "--approved-account", $account, "--prefix", $racePrefix)
& $python -B -m backend.tests.aws_reservations @raceArgs --case $case --allow-test-writes
if ($LASTEXITCODE -ne 0) { throw "Inspect the test stack" }
& $python -B -m backend.scripts.dynamo_check reconcile @raceArgs
```

The `stock` case races two requests of 30 against 50. Expect one success,
one conflict, 20 available and 30 reserved. The other choices are `demand`,
`volunteer`, `request` and `retry`. For each approved case, change `$case`
and recompute the prefix and arguments. The retry case checks identical
concurrent approvals of a split plan. Archive aggregate results only.

## Estimated DynamoDB costs in Sydney

The [regional AWS price file](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/ap-southeast-2/index.json)
published 2026-12-10 lists Standard on-demand writes at USD 0.71 per million
write request units and reads at USD 0.1425 per million read request units.
The paid storage rate is USD 0.285 per GB-month. The estimate assumes no
credits or free allowance. See [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/)
for transaction multipliers and billing increments.

| Illustrative workload | Estimated USD |
| --- | ---: |
| One import of 1,286 items, assuming 1 to 2 KiB billed per item and double transactional writes, 2,572 to 5,144 units | 0.00183 to 0.00365 |
| 1,000 strong read request units budgeted for initial verification and smoke checks | 0.0001425 |
| 1 MiB stored for a month, rounded using 0.001 GB | 0.000285 |
| 10,000 dashboard refreshes at an assumed 80 strong read units each | 0.114 |

The encoded offline manifest measures 561,424 bytes. DynamoDB billing uses
stored item sizes. These figures are planning assumptions. They provide no
spending cap. The initial import and checks should cost
under one US cent with these assumptions. Scans grow with table history.
Retries, more traffic, other stacks, retained data, transfers, optional
backups, logs, other services and taxes are additional. Check regional rates
again and approve a budget before running any write command.

## Cleanup only after explicit teardown approval

Stop all writers. Check for active reservations and goods in custody, save
the required evidence, and confirm the account, region, stack ID and all 17
physical table names. Use the exact ID recorded at creation. Perform this
review separately for every stack, including each disposable test stack.
Do not grant deletion permissions to the API or importer.

```powershell
Assert-BlanketRunTarget
$deletePrefix = Read-Host "Reviewed prefix for this teardown"
$deleteId = Read-Host "Approved full stack ARN recorded at creation"
if ($deletePrefix -notmatch '^blanket-run-(dev|[a-z0-9-]+-race)-synthetic$') { throw "Unexpected prefix" }
$expectedArn = "arn:aws:cloudformation:$($region):$($account):stack/$deletePrefix-db/"
if (-not $deleteId.StartsWith($expectedArn)) { throw "Unexpected stack ARN" }
$liveId = aws cloudformation describe-stacks @awsArgs --stack-name "$deletePrefix-db" --query "Stacks[0].StackId" --output text
if ($LASTEXITCODE -ne 0 -or $liveId -ne $deleteId) { throw "Stack identity mismatch" }
$resources = aws cloudformation list-stack-resources @awsArgs --stack-name $deleteId --output json
if ($LASTEXITCODE -ne 0) { throw "Resource lookup failed" }
$rows = ($resources | ConvertFrom-Json).StackResourceSummaries
$expected = (Get-Content -Raw backend/aws/dynamodb.template.json | ConvertFrom-Json).Resources.PSObject.Properties.Name | ForEach-Object { "$deletePrefix-$_" }
if ($rows.Count -ne 17 -or ($rows | Where-Object { $_.ResourceType -ne "AWS::DynamoDB::Table" }) -or (Compare-Object $expected $rows.PhysicalResourceId)) { throw "Resource list mismatch" }
$rows | Select-Object ResourceType, PhysicalResourceId
```

Only after reviewing that output and receiving deletion approval, use the
same shell to disable protection and [delete the selected stack](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/delete-stack.html).
This destroys its table contents.

```powershell
Assert-BlanketRunTarget
aws cloudformation update-termination-protection @awsArgs --stack-name $deleteId --no-enable-termination-protection
if ($LASTEXITCODE -ne 0) { throw "Protection change failed" }
aws cloudformation delete-stack @awsArgs --stack-name $deleteId
if ($LASTEXITCODE -ne 0) { throw "Delete request failed" }
aws cloudformation wait stack-delete-complete @awsArgs --stack-name $deleteId
if ($LASTEXITCODE -ne 0) { throw "Inspect stack events" }
aws dynamodb list-tables @awsArgs --query "TableNames[?starts_with(@, '$deletePrefix-')]"
```

Review retained replacements, backups, permissions and billing separately.
Leave unrelated resources, credentials, the authoritative dataset and the
local SQLite database untouched.
