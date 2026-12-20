# Step 8D development reservation expiry activation

On 2026-12-20, CloudFormation applied the approved change set
`step8d-expiry-state-20261220-133419` to
`blanket-run-dev-synthetic-serverless` in `ap-southeast-2`. The preflight
confirmed that the only property change was `ExpirySchedule.State` from
`DISABLED` to `ENABLED`, with no replacement. All other stack parameters
retained their values. CloudFormation reached `UPDATE_COMPLETE` at
13:37:06 UTC. The update events listed only the stack and `ExpirySchedule`.

Scheduler invokes the existing expiry Lambda `live` alias once per minute.
The worker releases due pre-pickup reservations transactionally. Both
Scheduler delivery and Lambda asynchronous execution allow one retry and
an event age of up to 120 seconds. Both failure paths use the existing
SQS queue. See the [rehearsal results](STEP_8B_EVIDENCE.md) for tested custody,
concurrency, idempotency, and failure paths with isolated fixtures.

## Live verification

From activation through 13:42:00 UTC, CloudWatch counted five Scheduler
invocation attempts and five Lambda invocations. Worker completion logs at
13:37:47, 13:38:29, 13:39:29, 13:40:29, and 13:41:29 UTC each reported
`released=0`. Lambda reported zero errors, throttles, and dropped async
events. Scheduler published no target errors, throttles, dropped invocations,
or dead-letter deliveries in the window. The failure queue reported zero
visible, in-flight, and delayed messages. The queue alarm was `OK`.
The monitoring window covers the initial five ticks.

All 17 development DynamoDB tables were `ACTIVE`. Strongly consistent scans
matched the original 1,286-record fingerprint and the full 1,297-record
baseline, which includes five Cognito grants and six identity audit records.
The admin remained the only active grant. The Reservations table was empty,
and there were zero expiry audit additions. Inventory reconciled to 6,000
accepted blankets, of which 5,000 were available and 1,000 delivered, with
zero reserved and zero in transit.

The deployed `/api/v1/health` returned HTTP 200 and contract version `1.0.0`,
with the expected CORS allow-origin for `http://localhost:5173`. All 171
backend regression tests and four read-only shared contract checks passed.

## Rollback

1. In the expected Sydney account, prepare an `UPDATE` change set against
   `blanket-run-dev-synthetic-serverless`. Use the current template and
   previous values for every parameter except `ExpiryState=DISABLED`.
2. Inspect the change set. The only resource change should be an in-place
   edit of `ExpirySchedule.State` from `ENABLED` to `DISABLED`. Execute
   after rollback approval and wait for `UPDATE_COMPLETE`.
3. Confirm that `release-pre-pickup-holds` in
   `blanket-run-dev-synthetic-expiry` is `DISABLED`. Disabling the schedule
   stops new ticks. Already accepted work can still run. Observe both retry
   windows, check the failure queue and Lambda logs, and reconcile inventory
   and expiry audits after in-flight work drains.
4. Review any overdue pre-pickup holds with an operator. Any correction to
   committed stock or demand requires a separate audited business transaction.

During operation, watch Scheduler and Lambda failures, throttles, worker
duration, queue depth, and overdue holds. The queue alarm has no notification
action, and the worker scans the full Reservations table each minute. See
the [readiness runbook](EXPIRY-READINESS.md) for monitoring and cost assumptions.
