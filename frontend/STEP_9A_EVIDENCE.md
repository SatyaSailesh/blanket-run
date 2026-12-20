# Step 9A local frontend and AWS API integration

## Setup and source of data

The integration checkout contains frontend `f314e0e` and backend `0674eef`
at merge commit `d11bfc4`. The existing React workspace runs on
`http://localhost:5173` in Vite integration mode. Inspection of the served
API client confirmed `VITE_USE_MOCKS=false`, `VITE_READ_ONLY=true` and the
deployed API Gateway HTTPS base URL. In this mode the client constructs
requests against API Gateway and bypasses the fixture adapter. Only GET
operations are available from the application transport.

The account holder reported that the dashboard displayed after signing in
as the existing Cognito administrator. An independent Chrome run verified
the signed-out landing page and sign-in gate, with zero application errors
in the captured console output for those two routes. Hosted login and MFA are
handled by Cognito. The application uses its in-memory token session and
the backend still checks the current grant on protected requests.

## Independent live checks

On 2026-12-20, API Gateway health returned HTTP 200 with contract version
`1.0.0`. The exact localhost origin received HTTP 204 on the dashboard
preflight with Authorization allowed. An unlisted origin received no CORS
grant. All 12 protected GET operations returned HTTP 401 without
credentials, including delivery detail. The dashboard also returned HTTP
401 for the malformed-token probe.

Strongly consistent scans at 14:00 UTC found all 17 development tables
active and 1,297 records in total, matching the expected aggregate
baseline. Five application grants were present and only admin was active.
The Reservations table was empty and the AuditEvents count was 22.

| Dashboard field | Independently computed from DynamoDB |
| --- | ---: |
| Collection centres | 20 |
| Shelters | 50 |
| Volunteers | 100 |
| Available blankets | 5,000 |
| Reserved blankets | 0 |
| Blankets in transit | 0 |
| Blankets delivered | 1,000 |
| Pending requests | 10 |
| Unmet blanket demand | 3,460 |
| Active deliveries / emergency requests | 0 / 0 |

The centre stock counters reconciled individually. The overall ledger
reconciled 6,000 accepted blankets to 5,000 available and 1,000 delivered.
These are independent database values for comparison with the signed-in
browser. Counts and conservation checks cover the ledger and do not amount
to a new byte-for-byte dataset fingerprint.

## Test scope and readiness

The intended integration diff is confined to the frontend. It exposes the
admin read-only links after a successful applications read, restores links
from the dashboard and centre directory, and suppresses write forms in
read-only mode while leaving the corresponding histories visible.
The shared transport blocks POST before looking up a token or sending a
request. The ignored environment file contains the local mode and public
Cognito configuration. Frontend styles, the shared contract and backend
code are outside the integration diff.

The [integration handoff](LOCAL_AWS_INTEGRATION.md) maps all 31 operations
to the existing workspace, records the read-only controls, and lists
proposed contract additions for joint review. The local test suite covers
request construction, one retry on 401, no refresh on 403, all 18 POST
blocks with the read-only setting, fixture isolation, directories, map
data and analytics projections. All 26 tests, ESLint, TypeScript and the
Vite integration build passed. Vite reported a size warning for the winter
journey asset chunk.

Code review found that failed 401/403 reads clear previously loaded records,
and that transient read errors can retain previously loaded data with a
warning. The workspace provides loading, empty and retry states. The
generated operation catalogue covers the GET paths. Signed-in visual and
response checks still require the authenticated browser; the existing
[serverless verification](../backend/aws/STEP_7F_EVIDENCE.md) records the
earlier live API schema run.

## Automated authenticated browser run

The account holder completed the Cognito admin login in an isolated
Chrome window. The passing run took place from 14:11:26 to 14:12:33 UTC
on 2026-12-20. All ten workspace pages passed navigation, loading state,
and response checks, with zero visible alerts. All 13 documented GET
operations returned HTTP 200 with OpenAPI-valid responses, including
health and historical delivery detail. The dashboard API payload matched
all 11 DynamoDB-derived metrics. The four visible dashboard counters
matched the independently computed inventory and directory counts.

The first run's visual assertion combined each visible counter with its
screen-reader copy. The passing rerun targeted only the visible counter
within each card. The raw sanitized summaries for both runs remain in the
ignored local evidence folder.

One browser-local 401 exercised the client's refresh path. A genuine
Cognito token endpoint success and a schema-valid dashboard retry followed.
The passing run recorded zero application console errors and zero
attempted operational POSTs.
The report captures status codes, schema results, and counters. It omits
authorization headers, cookies, Cognito payloads, and record bodies.

Hosted logout and non-admin role sessions were outside this recorded
browser run. Centre, shelter, volunteer and donor approval remains
disabled in the development environment.

## Design preservation review

The fetched frontend tip, `f314e0e`, contained the same generic hosted
sign-in card as the integration checkout. The public winter experience
and the authenticated workspace were separate render paths. A visitor
who selected Operations left the winter landing and went directly to the
unstyled auth card. The audit found no separate finished login layout
in that branch and no deleted public artwork or journey assets.

The hosted gate now uses the existing winter header, scenic stage,
typography, motion toggle and action styles. Loading and callback failures
stay within that view, with the retry action available after a failure.
The branded entry calls the existing Cognito redirect. Dashboard
authorization checks and the read-only API guard are unchanged.

The desktop public landing captures matched byte for byte. The mobile
landing showed the same content, navigation and artwork. Mobile viewport
checks found no horizontal overflow at 390 px, including the invalid
callback retry state, or at 320 px for the retry state. Browser checks
also exercised Operations and Back navigation, heading focus, keeping
the same winter stage, and the reduced-motion control. A throttled
invalid callback verified the disabled sign-in button during processing
and the enabled retry after failure. Screenshots are
kept locally in the ignored `.visual-audit.local` directory. They contain
the local UI rather than the Cognito login or callback URL.

The post-change authenticated screenshot run timed out waiting for the
admin workspace. The earlier authenticated Step 9A results remain the
live authorization evidence. The current visual change did not edit the
dashboard component, session adapter, API client, or workspace styles.
An isolated preview labelled Dataset demo exercised the current dashboard
layout at 1440×900 and 390×844. Neither viewport had horizontal
overflow. The corresponding captures are named
`fixture-dashboard-desktop.png` and `fixture-dashboard-mobile.png` so
they cannot be mistaken for live sign-in evidence.

This step uses the authoritative development records for read-only
verification. A controlled workflow test needs isolated writable
fixtures and separately approved actions. The read-only environment
remains appropriate for navigation and display testing.
