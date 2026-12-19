# Proposed v1 additions for team review

**Status — awaiting agreement.** These operations are absent from the router,
shared OpenAPI document, generated clients and mocks. No change to `Delivery`
is proposed. Existing generated models reject additional properties, so even
adding optional fields to the old responses could break consumers.

All paths below start with `/api/v1/deliveries/{id}`. Keep bearer authentication,
the current path parameter, snake_case, 200 success and the existing `Error`
body. Recheck delivery scope at the server. Responses are private and
`Cache-Control: no-store`. Never accept a caller-supplied email, phone,
destination URL or provider credential.

## POST /verification-codes

Proposed operation `issueVerificationCode` requires `Idempotency-Key`. The
JSON input contains `purpose` (`receipt` or `handover`) and, only for a handover,
`backup_volunteer_id`. A successful response contains only `expires_at`
as a UTC date-time. Neither the code nor the recipient address appears in
the response, application logs, traces, audit history or replay record.

| Purpose | Valid state | Authorized requester | Private recipient | Existing confirmation |
| --- | --- | --- | --- | --- |
| Receipt | `in_transit` | Destination shelter or admin | Verified destination shelter contact | Shelter or admin via `/complete` |
| Handover | `handover_pending` | Current custodian or admin | Verified current custodian | Admin via `/handover` after witnessing the transfer |

Resolve the recipient through a verified server-managed directory. An admin
initiating issuance receives no code. Bind each challenge to the delivery,
purpose, custodian and intended backup when applicable. Recheck authorization,
state, quantity, availability and capacity on confirmation. Rotate the old
challenge on explicit reissue. Use five-minute validity, five failed attempts,
single use, per-recipient and actor throttles, and a cooldown on resend.
Requests with the same key must never trigger a second notification. Block
issuance when there is no verified private channel. Use a provider with
idempotent private delivery or a separately reviewed encrypted outbox with
short retention. Do not store plaintext codes for retries. Specify send-failure
and ambiguous-send reconciliation before enabling the feature.

Return 403 for a different owner, 404 for an unknown task, 409 for a stale
state, replay conflict or cooldown, 422 for mismatched fields and 503 for a
delivery-channel failure. Adding a public 429 response would need separate
agreement. The local terminal command is a development aid only.

## GET /backup-recommendations

Proposed operation `listBackupRecommendations` is admin-only. Return an array
of objects containing `volunteer_id`, `capacity_blankets`, `duration_minutes`,
`distance_km`, `route_source` and `calculated_at`. Reuse the route source enum
and UTC timestamps. Exclude names, contact details and exact volunteer
coordinates. Use the centre before pickup and the reported meeting point
afterwards. Rank by feasible total journey time and volunteer ID. Return an
empty array if nobody qualifies and 503 if routing is unavailable. No hold,
assignment or custody change occurs on this read. Revalidate at handover.

## GET /progress

Proposed operation `getDeliveryProgress` allows admin and the currently
assigned volunteer, origin centre and destination shelter. Return
`delivery_id`, `status`, `progress_percent` (0–100 or null), `tracking_mode`,
`route_source` and `updated_at`. Return null when there is no usable geometry
or the task was cancelled or expired. Project the latest position onto the
current route, including any changed route after handover. Reserve 100 for
confirmed delivery. Progress may decrease after a route change. Client-declared
GPS and simulated positions must retain distinct labels. No percentage
triggers a state transition.

## Approval sequence

1. Backend, frontend and data owners agree on authorization, field semantics,
   disclosure, failure handling and the private delivery provider.
2. In a separate shared PR, edit only the source generator and regenerate
   OpenAPI, Python and TypeScript models, operation metadata and examples.
3. Review the generated diff and run the shared suite, backwards-compatibility
   tests against existing responses, access tests and code-redaction tests.
4. Merge that PR before adding routes, notification wiring or frontend controls.
   Until then, leave unsupported controls disabled.
