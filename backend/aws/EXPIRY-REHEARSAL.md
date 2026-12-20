# Step 8B isolated Sydney expiry rehearsal

This inventory is ready for review before creation. The existing
[expiry readiness runbook](EXPIRY-READINESS.md) defines the invariants.
Use AWS profile `blanket-run`, region `ap-southeast-2`, and the exact
temporary stack and table prefix `blanket-run-8b-expiry-race-synthetic`.
The reviewed Lambda artifact is the existing private S3 version
`b0RFpBV61xqoMXqcyYieBY6ayvuFRha8`, SHA-256
`6362ffeeec03594ff98e54f1fb5aa3cd1dd5377235dce827213f7ed21d9149ca`.
Use the existing pinned artifact parameters. The rehearsal creates no
artifact or public endpoint.

## Exact resource inventory

In this table, names beginning with `<prefix>` use the exact temporary
stack prefix above.

| Type | Count | Names and purpose |
| --- | ---: | --- |
| DynamoDB tables | 8 | `<prefix>-Centres`, `-Shelters`, `-Requests`, `-Volunteers`, `-Deliveries`, `-Reservations`, `-AuditEvents`, `-Idempotency`. Existing string key schema, on-demand, AWS-owned encryption |
| Lambda function, version and alias | 3 | `<prefix>-svc-expiry`, a checksum-pinned published version, and its `live` alias. Reviewed runtime, 256 MiB, 60-second timeout, shared concurrency and simulated routing |
| Lambda async configuration | 1 | On the temporary alias. One retry, 120-second maximum event age, one failure destination |
| IAM roles | 2 | Stack-generated expiry and Scheduler roles. Expiry policies point to the eight test tables, own log group and queue. Scheduler trust binds the account and test schedule group, and grants invocation only of the temporary alias |
| CloudWatch log group | 1 | `/aws/lambda/<prefix>-svc-expiry`, 14-day retention |
| SQS standard failure queue | 1 | `<prefix>-failures`, SSE-SQS and seven-day retention |
| CloudWatch alarm | 1 | `<prefix>-failures-visible`, threshold one visible message, 60-second period, no notification action |
| Scheduler group | 1 | `<prefix>-expiry` |
| One-time schedules | 3 | `successful-release`, `execution-failure`, `delivery-failure`. All start disabled, use UTC with the flexible window off, one retry and a 120-second maximum event age. Each is armed once at its reviewed time. Completed schedules are retained |
| **Total** | **21** | **Two new temporary roles and no changes to existing roles** |

The generated CloudFormation change set must contain only these additions.
The operator harness must reverify the account, stack ownership, exact
physical names and artifact checksum. Allowlist the eight rehearsal tables
for every writer call and assert that Lambda uses the rehearsal prefix.
Inventory fixtures use the existing record encoders and lifecycle logic.
No development records, Cognito accounts, permissions or existing API
resources are needed by the harness.

Render the proposal offline with
`python -m backend.scripts.expiry_rehearsal_template`. The template uses
the deployed expiry infrastructure as its source and omits Gateway,
Cognito resources and all unrelated tables.

## Test order and bounds

Use at most seven independent 100-blanket fixtures, with at most 30
blankets per hold and 80 initial items including fixture setup records.
Read all linked records consistently and record quantity, state, custody,
audit count and elapsed time after each scenario. Cap manual invocation
requests at eight, concurrency at two, and operator polling at one request
per minute per monitored service during the failure window. Scheduler
admission and Lambda execution retries are separate. Budget for up to
16 worker executions counting manual calls and retries.

1. Seed one expired hold and one well before its deadline. Invoke the
   alias twice. Expect one audited release, 100 available and zero reserved
   at the expired centre, and 70 available and 30 reserved at the valid
   centre. Verify shelter and request commitments and remaining demand,
   volunteer availability, both expired statuses and the replay record.
2. Pick up a separate fixture before its deadline and leave it in transit
   or handover pending. Invoke expiry once it is due. Confirm it stays
   in custody with 70 available, zero reserved and 30 in transit.
3. Run a bounded two-writer race on a separate hold. Use the existing
   centre pickup transaction with a controlled pre-deadline timestamp
   and release the two calls from a barrier at the deadline. If expiry
   wins, pickup rejects without collecting and all 100 are available.
   If pickup wins, 30 stay in transit and only 70 are available. Record
   the observed ordering and only claim a transaction conflict if AWS
   records one. Validate repeated or overlapping expiry against a separate
   due hold using the remaining invocation allowance.
4. Arm the healthy one-time schedule on a new due fixture. Require a
   terminal expired hold, exactly one expiry audit, a release log and
   complete conservation. No other probe is armed while it runs.
5. Arm `delivery-failure` with the temporary function's unqualified ARN.
   The Scheduler role grants the alias ARN only. Verify the rejected
   target delivery enters the queue, with no extra worker execution.
6. For `execution-failure`, seed a valid due hold and a deliberately
   conflicting expiry replay fingerprint under that reservation's temporary
   idempotency key. The worker should fail closed before any operational
   write. Invoke it by the one-time schedule through the permitted alias.
   Confirm the Lambda retry and terminal failure destination record.
   Verify the before/after inventory and custody ledger and the absence
   of an expiry audit for the blocked hold. Run this probe last and leave
   the fault fixture isolated.
7. Observe the SQS alarm transition and distinguish the Scheduler record
   from the Lambda invocation-failure record. Preserve sanitized counts,
   timings, AWS request IDs where available, and capacity units.
   Inspect messages without deleting them. Reconcile the development
   fingerprint and inventory again and confirm the original scheduler
   remains disabled.

Keep each schedule disabled until its fixture and state are ready. After
the one-time probes finish, park them in `DISABLED` and verify no pending
invocations. An unfinished or failed probe is reported as such. A second
probe attempt outside this plan requires approval.

## Estimated cost and cleanup

Budget below **USD $0.15** before credits and taxes, assuming up to
16 Lambda executions at the full 60-second timeout, three one-time
schedules plus bounded retries, up to 2,000 DynamoDB read units,
1,000 write units and 10 MB of logs. This includes a conservative full
month at $0.10 for the standard alarm. The usage estimate excludes
additional work after the rehearsal and any retained log retrieval.
AWS prices used for planning are $0.0000166667 per x86 GB-second for
Lambda, $1 per million Scheduler invocations before its allowance,
$0.1425 per million Sydney DynamoDB read units, $0.71 per million
write units and $0.67 per GB for Sydney CloudWatch log ingestion.
[Lambda pricing](https://aws.amazon.com/lambda/pricing/),
[Scheduler pricing](https://aws.amazon.com/eventbridge/pricing/),
[DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/) and
[CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/).

After the rehearsal and only under separate deletion approval, preserve
the evidence and verify that all three schedules are disabled and async
delivery has drained. Describe the exact rehearsal stack and compare its
21 resource types and physical names to the approved inventory. Then
delete only `blanket-run-8b-expiry-race-synthetic`, wait for
`DELETE_COMPLETE`, and verify the temporary resources are gone.
Recheck the development stack, its 17 tables and its disabled schedule.
The shared artifact bucket, object version, Cognito and API are external
to the rehearsal stack.
