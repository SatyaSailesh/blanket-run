# Step 8A reservation expiry readiness

Review baseline `9f37913`, Sydney development deployment. The live schedule
`blanket-run-dev-synthetic-expiry/release-pre-pickup-holds` is disabled.
Activation should follow the isolated rehearsal below and explicit approval.

## Observed deployment

| Control | Read-only result |
| --- | --- |
| Schedule | Disabled, rate of one minute, flexible window off |
| Target | Expiry Lambda `live` alias, version 1, input `{}` |
| Function | Reviewed checksum, Python 3.12 x86-64, 256 MiB, 60 s timeout, regional shared concurrency |
| Scheduler delivery | One retry, maximum event age 120 s |
| Lambda asynchronous execution | One retry, maximum event age 120 s |
| Failures | Both layers send failures to the same SSE-SQS queue, seven-day retention |
| Monitoring | 14-day logs. Queue-visible-message alarm threshold one over one 60-second period. Alarm `OK`, no notification action |
| Reservation baseline | Zero stored rows and zero due holds. Empty strongly consistent count scan consumed 4 read units in this check |

The Scheduler trust is limited to the account and dedicated schedule group.
Its policy permits invocation of the specific expiry alias and sending to
the failure queue. The expiry role's DynamoDB policy permits scanning
Reservations, reading the six operational tables involved in expiry and
Idempotency, updating only those operational tables in transactions, and
transactional puts to AuditEvents and Idempotency. It also permits writing
to its own log group and sending to the specific failure queue. The live
policy documents matched the template. The empty-table read used operator
credentials. Worker transaction authorization on a scheduled live invocation
is a rehearsal objective.

Scheduler delivery failures and Lambda execution failures occur at different
stages. The Scheduler DLQ covers failed delivery to Lambda. The Lambda async
failure destination covers work that Lambda accepts and then fails. Inspect
the record type before retrying. [AWS Scheduler and Lambda failure handling](https://docs.aws.amazon.com/scheduler/latest/UserGuide/migrate-from-cron.html)

## Transaction review

1. The worker takes a UTC timestamp at invocation. The scan selects active
   holds with `expires_at <= now`. The transaction rereads the hold and
   delivery, checks the same deadline and permits pending acceptance,
   reserved and en route to pickup. Pickup checks that its own timestamp
   is strictly before the deadline.
2. For a release of `q`, centre available increases by `q` and reserved
   decreases by `q` with physical stock unchanged. Shelter committed
   falls and unallocated demand rises. Request committed and remaining
   quantities and status are restored. The matching volunteer becomes
   available and loses the active assignment. The hold and delivery both
   become expired. The six operational updates, audit event and replay
   record are one DynamoDB transaction.
3. Matching IDs, quantities, counters, active assignment, deadline and
   absent custody are checked before release. A picked-up hold, in-transit
   or handover delivery, or recorded custodian prevents release. Pickup
   and release contend on versioned rows. The losing mutation must reread
   state and cannot both collect and restore the same stock.
4. A repeated sweep ignores terminal holds. If two sweeps read the same
   candidate, the stable expiry idempotency key and conditional transaction
   prevent duplicate restoration. The aggregate returned by an overlapping
   sweep may include a replay, so use the ledger and audit rows to count
   distinct releases.

The deployed template still matches the 31-route API contract. Expiry uses
a separate function and no new HTTP operation. No TTL is responsible for
release. See the [expiry implementation](../app/reservations.py), the
[DynamoDB transaction adapter](../app/dynamo_repository.py), and the
[deployment template](serverless.template.json).

## Isolated rehearsal

Use DynamoDB Local first. For an AWS rehearsal, separately approve a
disposable Sydney stack with its own prefix, empty synthetic tables,
dedicated expiry alias, scheduler and failure queue. Scope all writers and
the rehearsal function to that prefix. Copy neither the development
records nor user bindings. Verify that the worker cannot access development
tables. Reuse the existing stock and custody tests and the reviewed artifact
or an explicitly approved test build.

| Fixture or action | Expected result |
| --- | --- |
| Hold 30 out of 100 available with deadline in the future | No release. Balance stays 70 available and 30 reserved |
| Invoke at the exact deadline and replay the tick | One successful release and one audit/replay pair. Centre 100 available and zero reserved, shelter and request commitments restored, volunteer available |
| Pick up before the deadline, then sweep, including handover state | No release. Centre 70 available, zero reserved, 30 in custody. Volunteer still assigned until the delivery workflow releases them |
| Race a pre-deadline pickup against the due sweep with a two-party barrier | Exactly one transition wins. Reconcile both allowed custody outcomes and confirm no duplicate audit |
| Deliver duplicate or overlapping ticks | One restoration per reservation. No inventory drift |
| Inject a transient write error and retry | A failed transaction leaves all rows intact. Subsequent eligible release commits once |
| Inject target-delivery and handler-execution failures independently | Confirm bounded retries and both failure record types in the disposable DLQ, plus alarm transition |
| Increase expired, future and terminal rows to the expected demo volume | Measure scan duration, consumed capacity, timeout headroom and time-to-release. Reconcile after each batch |

Use a deterministic clock in local tests. For a scheduled AWS rehearsal,
choose deadline padding that accommodates Scheduler's minute precision.
Record start/end state, timings, consumed units and distinct audit events.
A one-minute schedule does not guarantee release on the exact deadline.
[Scheduler precision](https://docs.aws.amazon.com/scheduler/latest/UserGuide/schedule-types.html)

## Activation and rollback after approval

1. Confirm the approved account, region, stack, disabled state, current
   alias, both failure paths, queue baseline and a consistent read-only
   inventory reconciliation. Assign an operator to watch Scheduler
   invocation failures and drops, Lambda errors, throttles and duration,
   the failure queue and the age of due active holds. The existing alarm
   has no notification action.
2. Create a CloudFormation **UPDATE** change set using the deployed
   template with previous values for every input except
   `ExpiryState=ENABLED`. Verify the only resource action is an in-place
   update to `ExpirySchedule.State`. Keep all artifacts, roles, routes,
   data tables and aliases pinned. Inspect the change set before execution.
3. Verify `ENABLED` and observe several real ticks in Scheduler/Lambda
   metrics and aggregate logs. The development baseline has zero holds,
   so expect zero released and zero new expiry audits. Compare the
   inventory and original data fingerprint. Use the isolated rehearsal
   to demonstrate real release.
4. For rollback, apply a reviewed update with only
   `ExpiryState=DISABLED`. Verify the state and monitor queued/in-flight
   invocations and the failure queue. Do not assume disabling cancels
   already accepted work. Wait for the remaining async window and
   reconcile. Compensating for a committed release takes a new business
   transaction, never a manual restock or DynamoDB restore. Assign manual
   expiry coverage for any remaining eligible holds before resuming dispatch.

The worker currently makes a full consistent scan every minute, has no
per-run row cap and shares the account's ten concurrent executions with the
API. A failure in an active hold can stop the sweep before later candidates,
while an active hold with incompatible delivery status can be skipped.
Watch for overdue or inconsistent holds separately from DLQ depth. If
rehearsal shows insufficient headroom, review a bounded traversal and an
indexed due lookup before scaling. Neither is part of this activation.

## Expected incremental cost

At one tick per minute, a 30-day month has 43,200 scheduled invocations.
Illustrative USD pricing before free allowances, retries, log ingestion,
and transactions, using 100 ms per invocation and four measured
read units per empty scan:

| Component | Monthly estimate |
| --- | ---: |
| Scheduler at $1 per million | $0.0432 |
| Lambda requests plus x86 compute at 256 MiB | $0.0266 |
| DynamoDB at $0.1425 per million read units | $0.0246 |
| Approximate incremental subtotal | $0.0944 |

The existing alarm is part of the deployed baseline. With the schedule
disabled there are no scheduled execution charges. Scheduler publishes
a monthly free allowance of 14 million invocations. Actual shared
allowance, scan size, duration, logs and writes change the bill.
[Scheduler pricing](https://aws.amazon.com/eventbridge/pricing/),
[Lambda pricing](https://aws.amazon.com/lambda/pricing/), and
[DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/).
