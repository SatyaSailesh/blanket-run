# Step 8B live reservation-expiry evidence

The Sydney rehearsal ran against the 21-resource
`blanket-run-8b-expiry-race-synthetic` stack. CloudFormation reached
`CREATE_COMPLETE`. The worker ran the existing pinned release on the
temporary `live` alias. Its role policy was scoped to the eight temporary
tables, its log group, and the failure queue. The fixture writer enforced a
separate table allowlist. The worker used simulated routing.

| Check | Live result |
| --- | --- |
| Due and unexpired holds | Worker released one expired 30-blanket hold. The future hold remained at 70 available and 30 reserved. |
| Release accounting | Centre returned to 100 available and zero reserved. Shelter and request commitments fell to zero, demand returned to 30, volunteer became available, and both hold and delivery became expired. |
| Replay | The subsequent invocation released zero. The original audit and replay markers remained unique. |
| Already picked up | Expiry released zero. Centre stayed at 70 available with 30 in physical custody. |
| Concurrent pickup and expiry | Two operations started at the deadline with a controlled pre-deadline pickup timestamp. Expiry released one hold and pickup returned the application's 409. A DynamoDB conflict count was not captured. |
| Overlapping expiry | Two invocations returned one release and zero releases, with one distinct expiry audit. |
| Scheduled success | The one-time Scheduler invocation released one due hold. CloudWatch recorded the successful aggregate release and the audit matched. |
| Scheduler delivery failure | The unqualified target was denied with `AccessDeniedException`. A Scheduler failure record reached SQS and the probe did not execute the worker. |
| Lambda execution failure | The isolated replay-fingerprint fault failed closed. CloudWatch recorded two worker failure messages. The Lambda destination delivered a `RetriesExhausted` record. Inventory and custody stayed intact and no expiry audit was created for that hold. |
| Monitoring | Queue alarm moved from `OK` to `ALARM`. Final queue attributes showed approximately two visible, zero in-flight and zero delayed messages. Zero-visibility receipts may repeat messages, so receipt count is not a unique delivery count. |

Six synchronous Lambda API requests returned HTTP 200. End-to-end timings
were 3,424.22 ms for the first expiry, 191.11 ms for replay, 181.27 ms for
the custody check, 307.06 ms in the pickup race, and 282.23 and 1,580.99 ms
for the two overlapping invocations. These client timings include network
overhead. The seven fixture setup transactions consumed 84 write capacity
units in total. This is setup consumption only.

All seven fixtures reconciled independently. The final ledger was
**610 available + 60 reserved + 30 in custody = 700 blankets**. There
were four distinct expiry audits. The three one-time schedules were each
armed once and were verified disabled after the probes. The read-only
development recheck matched all 1,286 original records across 17 tables.
Development inventory stayed at 5,000 available, 1,000 delivered, zero
reserved and zero in transit. The admin remained the only active role
binding. The deployed API health endpoint returned 200 and development
expiry remained disabled.

The AWS usage estimate is approximately **USD $0.11** before credits and
taxes, including a conservative full month of the alarm. It uses the
approved bounded usage assumptions and is not an invoice measurement.
Pricing and the full bounds are documented in the
[rehearsal plan](EXPIRY-REHEARSAL.md).

## Cleanup result

The approved cleanup was completed on 2026-12-20 in `ap-southeast-2`.
The exact rehearsal stack reached `DELETE_COMPLETE` at
`2026-12-20T11:24:19Z`. Termination protection was already disabled, so no
other stack setting was changed. CloudFormation reported all 21 resources
as `DELETE_COMPLETE`, and independent checks found no remaining temporary
tables, schedules or schedule group, Lambda function or versions, event
configuration, log group, SQS failure queue, IAM roles, or CloudWatch alarm.

The failure-queue diagnostics and CloudWatch evidence were preserved before
deletion in the local ignored evidence files. The intentional fault probes
left two visible queue messages and an `ALARM` state at the time of capture.
Those messages belonged only to the temporary stack and were removed with
that stack. The sanitized results above are the committed record.

Post-cleanup read-only verification found the development database unchanged:
17 tables were `ACTIVE`, the original 1,286-record fingerprint remained
`39f5b17468d7a306841c4737f0ba71d1c2b3cf30bbb1cdc5aefb2d04412181a0`, and
the five authorized Cognito mappings plus six audit records were the only
additions outside that original fingerprint. The reconciled ledger is 5,000
available, 1,000 delivered, zero reserved and zero in transit. The deployed
health endpoint returned HTTP 200 with the expected contract response, and
the development `release-pre-pickup-holds` schedule remains `DISABLED`.

The development serverless, Cognito, artifact and DynamoDB stacks remain in
place. No Step 8D activation was performed.

## Cleanup commands after separate approval

Verify the expected account independently. Confirm the three schedules
are disabled and async delivery has drained. Preserve the sanitized
evidence. Compare the listed resources with the reviewed 21-resource
inventory before running deletion.

```powershell
$profileName = 'blanket-run'
$regionName = 'ap-southeast-2'
$stackName = 'blanket-run-8b-expiry-race-synthetic'
$expectedAccount = $env:BLANKET_RUN_EXPECTED_ACCOUNT
$actualAccount = aws sts get-caller-identity --profile $profileName --region $regionName --query Account --output text
if ($LASTEXITCODE -ne 0 -or $expectedAccount -notmatch '^[0-9]{12}$' -or $actualAccount -ne $expectedAccount) { throw 'Unexpected AWS account' }
aws cloudformation list-stack-resources --profile $profileName --region $regionName --stack-name $stackName
if ($LASTEXITCODE -ne 0) { throw 'Unable to inspect rehearsal inventory' }
```

After confirming the output and obtaining deletion approval, delete the
exact verified temporary stack ARN.

```powershell
$stackId = aws cloudformation describe-stacks --profile $profileName --region $regionName --stack-name $stackName --query 'Stacks[0].StackId' --output text
if ($LASTEXITCODE -ne 0 -or -not $stackId.StartsWith("arn:aws:cloudformation:${regionName}:${expectedAccount}:stack/$stackName/")) { throw 'Unexpected stack ARN' }
aws cloudformation delete-stack --profile $profileName --region $regionName --stack-name $stackId
if ($LASTEXITCODE -ne 0) { throw 'Delete request failed' }
aws cloudformation wait stack-delete-complete --profile $profileName --region $regionName --stack-name $stackId
if ($LASTEXITCODE -ne 0) { throw 'Inspect CloudFormation events' }
```

Verify temporary tables, schedules, role resources, function and queue are
removed. Recheck the development ledger, API health and disabled schedule.
The existing S3 artifact version is shared and outside the temporary
stack. This cleanup has now been completed; the commands above remain as a
reproducible, bounded procedure for a future isolated rehearsal.
