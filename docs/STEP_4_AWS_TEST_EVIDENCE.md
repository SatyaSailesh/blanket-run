# BLANKET RUN | Live DynamoDB concurrency tests

**12 of 12 required scenarios passed.** When two writers each tried to reserve 30 blankets from a stock of 50, one succeeded. The other received a conflict. The centre still held 50 blankets, with 30 reserved and 20 available.

The team tested the FastAPI backend against Amazon DynamoDB in Sydney (`ap-southeast-2`) on 19 December 2026, from 19:34 to 19:36 UTC. All records represented synthetic operations. The live run took **153.038 seconds** across 23 stages, including fixture setup and reconciliation. There were no unexpected failures.

## What the tests established

| # | Scenario | Observed result |
|---|---|---|
| 1 | Two reservations against the same stock | One 30-blanket commitment succeeded. The other failed the centre and volunteer conditions. The service returned a 409 conflict. |
| 2 | Two requests for the same shelter | The plans used different centres and drivers. Only the shelter condition failed on the losing write. The shelter committed exactly 30 and had zero demand left. |
| 3 | Two assignments for one volunteer | Separate centres and shelters competed for one driver. Only the volunteer condition failed on the losing write. The API returned one 200 and one 409. |
| 4 | Duplicate approval | A new key for an approved plan returned 409. Reusing the original key with a different plan also returned 409. Neither created another task. |
| 5 | Idempotent retries | Repeating a preview returned the original plan. Two simultaneous approvals with one key and a later retry all returned the same three deliveries. |
| 6 | Multi-centre allocation | Three centres reserved 100, 70 and 30 blankets for a request of 200. The allocator assigned a different driver to each centre. |
| 7 | Insufficient inventory | A stale plan for 30 returned 409. A fresh plan offered 20 and left 10 pending. With no stock left, approval returned 409. |
| 8 | Reservation expiry | The hold remained valid one millisecond before its deadline. At the deadline the expiry service released 30. A second sweep left all 50 available. |
| 9 | Pickup racing expiry | Pickup committed first. DynamoDB cancelled the release. All 20 moved into custody and zero returned to available stock. |
| 10 | Verified receipt and replay | The first receipt increased the shelter's holdings from 20 to 50. The same key replayed the original 200 response. Reusing the code with a fresh key returned 409. |
| 11 | Emergency handover | A vehicle breakdown left 30 in the original driver's custody until verified transfer. The backup then held all 30. Duplicate transfer with a fresh key returned 409. |
| 12 | Atomic rollback and conservation | An injected stale volunteer version caused three transaction cancellations and a 409. Every row matched the pre-attempt snapshot after excluding the single expected rejection audit. The original key then succeeded. |

An additional race used two independent plans for the **same request**. With 60 blankets of shelter demand and a request for 30, the API returned one 200 and one 409. The request committed 30 and the shelter retained 30 of unmet demand.

## Inventory reconciliation

The [reconciliation check](../backend/scripts/dynamo_check.py) compared opening balances with centre stock, reservation states, driver custody, request commitments and shelter receipts. The harness added small fixtures between scenarios, so opening stock increased as the tests progressed. There were no incoming donations in the race tables.

| Checkpoint | Opening | Available | Reserved | In transit | Delivered |
|---|---:|---:|---:|---:|---:|
| First competing approvals | 50 | 20 | 30 | 0 | 0 |
| First expiry | 50 | 50 | 0 | 0 | 0 |
| Pickup and handover | 50 | 20 | 0 | 30 | 0 |
| First verified receipt | 50 | 20 | 0 | 0 | 30 |
| Pickup won against expiry | 50 | 0 | 0 | 20 | 30 |
| Second verified receipt | 50 | 0 | 0 | 0 | 50 |
| Three-centre approval | 250 | 0 | 200 | 0 | 50 |
| Before final expiry sweep | 430 | 90 | 290 | 0 | 50 |
| After final expiry sweep | 430 | 380 | 0 | 0 | 50 |

**All 430 blankets were accounted for.** The final sweep released six outstanding holds totalling 290. The delivery history contained two confirmed deliveries and seven expired assignments. No driver remained assigned.

## Measured transaction results

| Measurement | Live result |
|---|---:|
| DynamoDB data requests | 795 |
| Successful `TransactWriteItems` calls | 57 |
| Expected transaction cancellations | 9 |
| FastAPI POST responses | 47 |
| Successful HTTP 200 responses | 35 |
| Expected HTTP 409 conflicts | 12 |
| Reported read units on test tables | 1,718 |
| Reported write units on test tables | 866 |

Six cancellations came from synchronized races and three from the rollback test. DynamoDB returned HTTP 400 with `TransactionCanceledException` for each cancellation. The application could reject a stale plan before writing or recover a saved result after a concurrent retry. This explains why the database cancellation count differs from the API conflict count. The nine cancellations omitted capacity data.

### Timings for the six synchronized races

The two transaction columns show elapsed time from the client's release of each competing write to its AWS response. The pair column covers both concurrent application calls, including reads and retries. The stock runner recorded only the full stage time of 16.748 seconds, including setup, checks and reconciliation.

| Contested operation | Committed write (ms) | Cancelled write (ms) | Pair elapsed (s) |
|---|---:|---:|---:|
| Stock | 228.87 | 246.01 | Unavailable |
| Pickup and expiry | 233.95 | 265.24 | 2.576 |
| Concurrent approval retry, first task | 207.09 | 212.54 | 6.317 |
| Volunteer | 252.42 | 270.22 | 4.920 |
| Shelter demand | 235.29 | 252.84 | 4.695 |
| Same request | 242.73 | 250.11 | 4.852 |

## Method and limits

- **Isolation.** The [AWS runner](../backend/tests/aws_reservations.py) checked that all 17 dedicated on-demand tables were empty before the stock race. A local harness continued on those tables. It restricted database calls to their verified names and used the existing [DynamoDB repository](../backend/app/dynamo_repository.py).
- **Concurrency.** A barrier held two writers immediately before their first transaction submissions. Each had already read the competing state. The stock test invoked the service directly, so its 409 is a domain result. HTTP measurements came from FastAPI exercised in process with HTTPX.
- **Atomicity.** Each allocation task committed stock, demand, request quantity, assignment, reservation, delivery, audit and retry state together. The [allocator](../backend/app/allocation.py) committed a multi-task plan one task at a time and stored the final response separately.
- **Scope.** The database was live. Routing was simulated. The harness used development identities, private test codes and a controlled clock for the expiry boundary. The run did not exercise deployed API Gateway, Lambda, Cognito, GPS or scheduled jobs. A separate DynamoDB Local rehearsal passed 23 stages in 16.761 seconds and is excluded from the AWS measurements.
- **Interpretation.** Each timing is one observation with two competing writers. These results establish the observed outcomes for this run. Throughput, tail latency, other race orderings and production readiness remain untested.

## Evidence and isolation checks

Strongly consistent scans of all 17 development tables produced identical fingerprints before and after testing. The 1,286 records accounted for 6,000 verified donated blankets. Historical deliveries accounted for 1,000 blankets, leaving 5,000 available and zero reserved. Ten requests remained pending and total unmet shelter demand was 3,460 blankets. Separate table scans do not provide a single cross-table snapshot.

Before cleanup, a fresh scan of all 219 temporary records matched the final test fingerprint, including all 69 audit events. Another scan confirmed the original development fingerprint.

The retained local evidence includes per-call durations, AWS request IDs, cancellation reasons, capacity, inventory checkpoints and the full run report. These SHA-256 digests let a reviewer compare the original evidence with this summary without publishing private operational details.

| Evidence | SHA-256 |
|---|---|
| Live event log, original file bytes | `7f01989ec6e85bd1b70c04345151ff93695755eddfd9ef508a6f5665b4d142f4` |
| Final test records, sorted by table and primary key | `51440934b32385e5eab6e2bc55d975091abbb401cc958a4f29c34e99c09c9e5b` |
| Development records, same ordering | `39f5b17468d7a306841c4737f0ba71d1c2b3cf30bbb1cdc5aefb2d04412181a0` |
