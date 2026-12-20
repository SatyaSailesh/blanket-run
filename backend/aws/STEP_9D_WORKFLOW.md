# Step 9D live AWS workflow rehearsal

## Approval scope

Proposed Sydney stack `blanket-run-9d-c41f90ad-race-synthetic-db` uses
table prefix `blanket-run-9d-c41f90ad-race-synthetic` and the existing
[17-table CloudFormation template](dynamodb.template.json). All additions
are standard on-demand DynamoDB tables with the repository's existing keys,
AWS-owned encryption, and project/environment/data-mode tags. There is no
new API Gateway, Lambda, IAM role, Cognito client, bucket, schedule or queue.
The deployed frontend and development backend are separate from the rehearsal.

| Tables | Purpose |
| --- | --- |
| Centres, Shelters, Volunteers, Applications | Operational actors and onboarding |
| Donations, Requests, Plans, Reservations, Deliveries | Inventory and delivery state |
| AuditEvents, Idempotency, VerificationCodes, UniqueContacts | Transaction, replay and verification records |
| Users, Needs, EmergencyScenarios, WeatherCache | Required repository tables, initially empty |

Verify the exact account and Sydney region. Confirm the unique prefix has
no collisions. After provisioning approval, create a CREATE change set from
the existing template with only `TablePrefix` set to the approved prefix.
Inspect its entire resource list against the table inventory before
execution. Enable stack termination protection. Confirm `CREATE_COMPLETE`
and all 17 tables active before any writes. Use a separate teardown
approval for this exact stack, after evidence is retained.

## Executable workflow

From the repository root, after the approved stack exists and all its
tables are empty:

```powershell
$python = '.\backend\.venv\Scripts\python.exe'
$approvedAccount = $env:BLANKET_RUN_EXPECTED_ACCOUNT
& $python -B -m backend.tests.aws_workflow --profile blanket-run --approved-account $approvedAccount --prefix blanket-run-9d-c41f90ad-race-synthetic --allow-test-writes
```

The runner verifies STS identity, the exact CloudFormation stack, all
physical table names, schemas and empty contents. The DynamoDB client
accepts reads, permitted transaction actions and conditional conflict
audit appends only against those names. Its separate development client accepts scans only. It compares
strongly consistent snapshots of all 17 development tables before and
after the run. Separate scans cannot provide a single cross-table snapshot.
Use an exclusive test window and coordinate a quiet development window.

The tested path is in-process FastAPI with ephemeral local role tokens
and actual Sydney DynamoDB. Routing is simulated. Receipt and handover
codes are issued through the existing local helper and held in memory.
This proves the backend workflow against AWS storage. The deployed
Gateway, Cognito and Scheduler are not in the write path. Earlier
authenticated reads and live scheduler invocation evidence are documented
in their respective [serverless](STEP_7F_EVIDENCE.md) and
[expiry](STEP_8B_EVIDENCE.md) reports.

The workflow creates one centre, one shelter and two approved volunteers.
A donor submits 30 blankets, the centre verifies the donation once, and
the shelter requests 30. Preview leaves inventory untouched. Approval
reserves 30 and assigns one volunteer. That volunteer accepts and starts
pickup. The centre confirms pickup. An emergency leaves 30 in custody
until verified handover to the backup. Shelter confirmation moves the
30 into delivered inventory. The same idempotency key replays, and the
used code with a new key must return 409.

A second 50-blanket donation exercises unauthorized verification and
two competing verification calls. Expect one 200 and one 409 with
exactly 50 added. Two approval calls with different plans for the same
30-blanket request must return one 200 and one 409. At the deadline, a
controlled worker sweep releases the 30 once. A repeated sweep is a
no-op. Reconciliation independently checks receipts, commitments,
volunteer custody and the inventory ledger at each checkpoint. The target
ending ledger is 80 accepted, 50 available, 30 delivered, zero reserved
and zero in transit.

This run uses two concurrent calls at most and one explicit test pass.
It does not force a specific database transaction order. Previous bounded
AWS tests covered stock, shelter and volunteer races, pickup versus
expiry, and forced rollback. See the
[live transaction evidence](../../docs/STEP_4_AWS_TEST_EVIDENCE.md).
The current runner validates HTTP bodies against OpenAPI and reports
status counts, AWS response counts, measured capacity, elapsed time,
fingerprint comparison and inventory. It does not print request IDs,
auth tokens, codes, contact values, or raw records.

## Estimated cost and stop conditions

The runner caps isolated DynamoDB calls at 1,800 and transactional API
calls at 90, with SDK retries disabled. Budget 20,000 read and 20,000
write units conservatively, plus up to 1 MiB retained for a month.
Using the [Sydney DynamoDB estimate](DYNAMODB.md#estimated-dynamodb-costs-in-sydney),
this is about **USD $0.018** before credits and taxes. Request units are
assumptions, not enforced dollar caps. Rejected writes can still consume
capacity. No backup, export or paid routing is planned.
[DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/)

Proposed approval ceiling **USD $0.05** for one run. Stop immediately if
ownership, schema, counts, contract responses, request bounds, expected
race outcomes or inventory diverge. Save sanitized evidence and report
partial outcomes. Keep the existing development tables and expiry
schedule in service. Do not rerun on dirty test tables or delete the
temporary stack without separate approval.

## Preflight evidence

The Sydney read-only check found no Amplify app named `blanket-run` and
no stack or tables using the proposed rehearsal prefix. All 31 deployed
routes matched OpenAPI and 30 required the JWT authorizer. The development
expiry schedule was enabled. All 17 development tables passed the schema
and active-state checks. The full 1,297-record fingerprint matched
`39d0eb948bc8d4507bbc811f2abaed0cdeb8df099969841bc98f4f33cbd924f3`,
including the original dataset and approved identity additions. Inventory
was 6,000 accepted, 5,000 available and 1,000 delivered, with zero reserved
and zero in transit.

The guarded workflow passed on DynamoDB Local. It initially rejected the
backend's standalone conflict-audit append. A narrow allowlist entry now
accepts only a conditional `blockedConflict` audit record in the isolated
audit table. The production application and its API contract did not
change. CloudFormation template generation check and offline lint passed.
