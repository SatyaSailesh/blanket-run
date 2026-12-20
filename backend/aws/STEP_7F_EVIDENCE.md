# BLANKET RUN live serverless verification

## Release and scope

The synthetic sandbox runs FastAPI through Mangum on x86-64 Lambda in
Sydney. API Gateway exposes the 31 operations in the shared BLANKET RUN v1
contract. The development frontend can use
`https://4z8rortib7.execute-api.ap-southeast-2.amazonaws.com/api/v1`
from `http://localhost:5173`. The deployed release was built from
`bfd8dae` and verified against the pinned S3 artifact checksum.

## Verified infrastructure and storage

- The stack was `CREATE_COMPLETE` with 53 resources. Both Lambda aliases
  resolved to version 1. The code checksums, runtime settings, scoped roles
  and the Gateway-to-Lambda invocation permission matched the reviewed
  template.
- The public health operation uses no authorizer. Every other operation
  requires a Cognito JWT and the `blanket-run/access` scope at Gateway.
  FastAPI additionally checks the current Users grant and resource ownership.
- CloudWatch delivered actual Gateway access logs. The bounded sample
  contained only request ID, status, response latency and integration
  status. A later read correlated 23 test requests, including the ID-token
  denial. Individual request IDs are omitted from this report.
- Reservation expiry was disabled and routing used the simulated provider.
  No inventory mutations were part of the verification.
- Strongly consistent reads matched the fingerprint of all 1,286 original
  records across 17 tables. The ledger reconciled 6,000 accepted blankets
  to 5,000 available, 1,000 delivered, zero reserved and zero in transit.
  The five existing role mappings and six audit additions matched the
  reviewed baseline.

## Bounded latency measurement

Six sequential, successful HTTPS health requests used one client and a
300 ms pause between requests. All six returned the exact v1 health
response. Timings include client and network overhead.

| Sample | End-to-end time |
| --- | ---: |
| First request | 622.85 ms |
| Five follow-up requests | 185.00–214.27 ms |
| Follow-up median | 196.67 ms |
| First authenticated dashboard request | 1,003.63 ms |
| Five authenticated dashboard follow-ups | 449.91–516.75 ms |
| Authenticated dashboard follow-up median | 510.75 ms |

Lambda initialization timing was absent from the sampled logs. The first
response cannot be classified as a measured Lambda cold start. The follow-up
sample describes sequential requests with connection reuse and does not
prove that every request ran on the same execution environment.

## Authorization coverage

The preflight deployment checks returned 401 on all 30 protected routes
without credentials. During Step 7F, the deployed dashboard returned 401
for missing credentials, a malformed token and a development JWT.
The localhost POST preflight returned 204 and the unlisted origin received
no CORS grant. Twenty-three targeted offline regression tests passed
during this verification, including Cognito token validation and the
centre, shelter, volunteer and donor ownership matrix using DynamoDB Local.
Only the verified demo admin has an active application grant, so any
non-admin denial observed offline remains separate from live role coverage.

## Authenticated HTTPS results

The account holder completed MFA in Cognito. The PKCE exchange returned
200, and the runner verified both signed tokens, the ID-token nonce,
verified email and the expected active admin grant. All 13 documented
GET operations returned 200 and matched their OpenAPI response schemas.
The delivery detail operation was exercised against both DEL001 and
DEL002, for 14 validated success responses in total. Admin-only volunteer
listing, volunteer applications, map and analytics reads were included.

| Dashboard credential | HTTP status |
| --- | ---: |
| Cognito access token | 200 |
| Cognito ID token | 403 |
| Missing token | 401 |
| Malformed token | 401 |
| Development JWT | 401 |
| Same Cognito access token just before expiry | 200 |
| Same Cognito access token after expiry | 401 |

Cognito accepted refresh-token revocation with HTTP 200 and the browser
returned from hosted sign-out. The before-and-after check kept the same
signed access token in memory until its real expiry. The runner exited
successfully. The first browser attempt stopped before capturing an API
response. These results come from the second run with sanitized diagnostics.
