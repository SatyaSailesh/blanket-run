# Step 6 | Cognito backend and browser handoff

**Step 6A development infrastructure.** The Sydney stack uses an Essentials
pool. The recovery created no users or directory grants. Application activation
and onboarding require separate approval. Keep routing in `simulated` mode.
The test suite uses offline authentication fixtures.

## Architecture and decisions

The [separate CloudFormation template](cognito.template.yaml) targets the
`blanket-run` profile in `ap-southeast-2`. The profile is a local operator
setting. The stack has four resources and no IAM roles, triggers, users,
identity pool, new DynamoDB tables or changes to the 17-table data stack.

| Resource | Purpose |
|---|---|
| UserPool | Essentials, original regional issuer, case-insensitive email sign-in, verified email recovery, invitations only, required software-token MFA, deletion protection and retention on stack removal or replacement |
| BrowserClient | Public client without a secret, authorization code grant, exactly one callback and logout URL, 10-minute access and ID tokens, one-day refresh token lifetime and rotation with five seconds of retry grace |
| ApiScope | Resource server `blanket-run` with scope `access` |
| HostedDomain | Cognito prefix domain, classic hosted UI version 1, unique lowercase hexadecimal suffix |

I chose invite-only enrollment and mandatory authenticator-app MFA for this
synthetic operator pilot. Even an invited or email-verified account has no API
rights by default. The volunteer application is a separate business operation
for an authorized account. Enabling public signup later requires review of
abuse controls, email capacity and onboarding. The template has no self-service
role attributes or automatic user-directory writes.

[AWS user pools](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cognito-userpool.html),
[public client configuration](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cognito-userpoolclient.html),
[hosted domain versions](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cognito-userpooldomain.html)
and [TOTP setup](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html)
describe the configured settings.

[Refresh-token rotation requires Essentials or Plus](https://aws.amazon.com/about-aws/whats-new/2025/04/amazon-cognito-refresh-token-rotation/).
Keep the browser client on the OAuth token endpoint for refresh. The
`ALLOW_REFRESH_TOKEN_AUTH` flow conflicts with rotation and is enabled by
default if `ExplicitAuthFlows` is omitted. Run the template tests before
deployment. CloudFormation validation alone accepted the incompatible Lite
configuration that failed during client creation.

### Token and role checks

1. All 30 protected FastAPI operations accept one Bearer access token.
   Only `GET /api/v1/health` is public. The future Gateway JWT authorizer
   must use the exact issuer, app client ID as audience and
   `blanket-run/access` on every protected route. Leave CORS preflight public.
2. FastAPI independently checks RS256 against the pool's HTTPS JWKS. It
   constructs the URL from trusted configuration, requires the exact issuer,
   rejects token-directed key URLs, checks the access-token purpose, client,
   exact API scope, subject, issue time, expiration and optional `nbf`.
   If present, `aud` must equal the single configured app client ID. Do not
   request a separate OAuth resource audience. PyJWT caches the public key
   set for five minutes, with a two-second fetch timeout and 30-second
   refresh cooldown. A new key can briefly be unavailable during rotation.
   See [AWS verification guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html).
3. Each verified request performs a strongly consistent `GetItem` on
   `blanket-run-dev-synthetic-Users`. User-controlled fields, email, groups
   and role claims grant no permissions. An invalid binding denies access.
   No sign-in writes, auto-provisions or promotes a user.
4. Existing server-side role and ownership checks run against that binding.
   A volunteer also needs a strongly consistent matching approved Volunteers
   record. Where the record came from an application, its stored owner must
   match the authenticated subject. A synthetic seeded volunteer without an
   application owner requires an independently reviewed assignment.
5. Revocation at the application layer means setting the approved binding to
   false using an authorized operator path. The next request rechecks it.
   This does not cancel an already authorized operation. [AWS token revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)
   blocks Cognito reuse but a locally verified JWT may remain valid until
   expiry. On compromise, disable the Users grant immediately as well as
   revoking sessions. Revoke and wait out old access tokens before granting
   an account new privileges. Never change roles from browser input.

### Users directory handoff

The existing partition key is string `user_id`. The following are the
DynamoDB types for a prospective binding. No index or schema migration is
needed. The new issuer attribute prevents a pool change from reusing a
different pool's bindings. Legacy rows without it are denied.

| Attribute | Type and trusted source |
|---|---|
| `user_id` | S, exact Cognito `sub` from the approved pool |
| `issuer` | S, exact stack output `Issuer` with no trailing slash |
| `approved` | BOOL, only literal true grants access |
| `role` | S, exactly one of `admin`, `donor`, `centre`, `shelter`, `volunteer` |
| `entity_id` | S, required only for centre, shelter and volunteer. Exact ID of the scoped entity, 1–80 letters, digits, underscores or hyphens. Omit for admin and donor. |

After **separate onboarding and database-write approval**, an independent
operator verifies the pool, subject, email, assigned role, intended ownership
and approval evidence. Require two-person review for an admin. Confirm an
existing facility or volunteer by ID. A new shelter can instead be assigned a
reviewed unused ID to submit its own pending registration. Donors own their
donations by subject. A donor can submit a volunteer application. An admin
reviews it via the existing endpoint, then a directory operator independently
checks the created volunteer and its application owner before changing the
binding. Review one-to-one volunteer assignments to avoid shared accounts.

An initial binding must use a conditional insert with
`attribute_not_exists(user_id)`. For changes, compare the expected issuer,
previous role, entity and approval state, record the reviewer and action in
the administrative audit trail, then verify the new mapping consistently.
No grant-management endpoint is added. With zero grants all signed-in accounts
receive 403. Each approved binding is an additional record beyond the original
1,286 seeded items. No such change was made during infrastructure recovery.

## Frontend integration handoff

The browser uses the Cognito hosted UI directly. The existing
`createClient(token?: () => Promise<string>)` adapter in the locally available
frontend branch can receive a function returning the current access token.
The frontend owner should connect all reads and future writes through the
centralized client. The existing API has no login, refresh, registration,
role lookup or `/me` operation. Do not invent any. Read the public values
from the existing stack without creating a new change set.

```powershell
aws cloudformation describe-stacks --profile blanket-run --region ap-southeast-2 --stack-name blanket-run-dev-synthetic-cognito --query 'Stacks[0].Outputs[].{Name:OutputKey,Value:OutputValue}' --output table
```

| Frontend setting | Source |
|---|---|
| `VITE_API_BASE_URL` | Approved FastAPI origin including `/api/v1`, development example `http://localhost:8000/api/v1` |
| `VITE_USE_MOCKS` | `false` for authenticated integration |
| `VITE_AWS_REGION` | `ap-southeast-2` |
| `VITE_COGNITO_USER_POOL_ID` | `UserPoolId` output |
| `VITE_COGNITO_CLIENT_ID` | `ClientId` output |
| `VITE_COGNITO_ISSUER` | `Issuer` output, the regional issuer |
| `VITE_COGNITO_BASE_URL` | `HostedBaseUrl` output, including HTTPS |
| `VITE_COGNITO_REDIRECT_URI` | `RedirectUri` output, development example `http://localhost:5173/auth/callback` |
| `VITE_COGNITO_LOGOUT_URI` | `LogoutUri` output, development example `http://localhost:5173/` |
| `VITE_COGNITO_SCOPES` | Space-separated `openid email blanket-run/access` |

- Use an established OAuth/OIDC client with [authorization code and PKCE S256](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html).
  Generate new state, nonce and verifier per login. Validate the callback,
  state, nonce, issuer and audience. Use the identical registered redirect URI
  and remove authorization parameters from browser history. Configure the SPA
  host to serve the callback path. The client must send PKCE. The template
  limits the grant to code and does not itself enforce the browser's PKCE usage.
- Exchange the code at `/oauth2/token` with the verifier and public client ID.
  Direct SDK password/SRP sign-in alone cannot supply the custom API scope.
  Complete the invitation, new password, verified email and authenticator
  enrollment using the hosted flow. Confirm email verification before granting
  the application binding. No self-signup button is appropriate for this pool.
- Supply only the **access token** in the API Authorization header. Do not send
  an ID token, refresh token, AWS credentials or client secret to FastAPI.
  Never expose a developer profile, local signing key or static AWS keys in
  Vite. Keep tokens in memory, avoid persistent browser storage and telemetry,
  and restore the session through the hosted login session when necessary.
- Serialize refresh requests and replace the rotated refresh token. See
  [refresh token rotation](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html).
  On 401 attempt one refresh and retry once with the same idempotency key.
  If refresh fails clear the session and sign in again. A 403 means access is
  denied or approval is missing. Do not loop on refresh. A 503 means a service
  is unavailable. API Gateway can generate its own error body before FastAPI.
- Start at the authenticated dashboard. The frozen contract exposes no
  authoritative role-discovery endpoint. Do not infer admin access from email,
  storage, a role dropdown, or a successful login. For role-aware navigation
  coordinate a reviewed role-discovery change or a separately trusted display
  hint with the team. Backend enforcement remains mandatory.
- On logout, revoke the refresh token at `/oauth2/revoke`, clear local state
  even on failure, and use [Cognito logout](https://docs.aws.amazon.com/cognito/latest/developerguide/logout-endpoint.html)
  with the client ID and exact URL-encoded logout URI. Avoid logging tokens,
  authorization codes, verifier material or callback query strings.

## AWS approval checklist

### Costs and permissions

The [Cognito pricing page](https://aws.amazon.com/cognito/pricing/) lists
10,000 direct or social monthly active users per eligible account or
organization on Lite or Essentials. Assuming the allowance is unused,
100 direct pilot users would cost an estimated **USD 0 per month** in
Cognito MAU charges. At the Sydney Essentials rate of USD 0.015
per additional user, 1,000 billable users would cost about **USD 15**.
Check current Sydney rates and shared allowance before execution. These are
estimates before taxes and credits. Default Cognito email has sending limits.
No SMS, custom domain, custom sender, machine credentials or Plus features
are proposed. DynamoDB reads, future Gateway or Lambda traffic, logging and
external email services can add cost. Expect one strongly consistent Users
read per verified request and one more for volunteers, in addition to the
business reads. Polling volume matters. An empty Free Tier usage response
does not establish the remaining shared allowance.

Review [Cognito IAM actions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazoncognitouserpools.html)
and the offline [policy renderer](../scripts/deployment_plan.py).
Do not change IAM as part of this review.

- Operator access for the development stack includes STS identity verification,
  CloudFormation ValidateTemplate, CreateChangeSet, DescribeChangeSet,
  DescribeStacks, DescribeStackEvents, ListStackResources and GetTemplate.
  Execution and termination protection require separate approval for
  ExecuteChangeSet and UpdateTerminationProtection. Review rollback,
  DeleteChangeSet and DeleteStack permissions separately. Scope to this
  stack and approved change sets wherever supported.
- The CloudFormation execution identity needs the `cognito-idp` Create,
  Describe, Update and rollback Delete actions for UserPool, UserPoolClient,
  ResourceServer and UserPoolDomain, plus GetUserPoolMfaConfig,
  SetUserPoolMfaConfig and applicable list and tag management actions.
  Limit future management to the dedicated user pool ARN and requested
  region. Initial creation and some list actions require resource `*`.
  Use a reviewed execution role if available. Passing a role requires
  `iam:PassRole` only on that role to CloudFormation. The template creates
  no execution role and requests no IAM capabilities.
- The API runtime requires outbound HTTPS to the fixed regional public JWKS,
  existing business permissions and **GetItem only** on the Users table.
  It needs no Cognito admin permissions or routing rights. For the local
  profile review the generated `metadata` and `cognito_development` policies.
  Lambda uses the `api` policy and its execution role. Browser login needs
  no AWS IAM credentials. Separately authorized account administrators may
  need AdminCreateUser, AdminGetUser, AdminDisableUser and AdminUserGlobalSignOut.
  Keep directory-write permissions away from the application and the browser.

### Offline validation

From the repository root with the backend virtual environment installed,
run the following local checks. The template tests validate the four-resource
allowlist, Cognito settings, SDK input models, scope and IAM boundaries.
The emulator requires the installed DynamoDB Local JAR and Java. Use a
disposable checkout for the shared contract generator reproducibility test.

```powershell
uvx --offline cfn-lint -r ap-southeast-2 -t backend/aws/cognito.template.yaml
.\backend\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests -q
.\backend\.venv\Scripts\python.exe -B -m unittest backend.tests.dynamodb_local -q
.\backend\.venv\Scripts\python.exe -B -m backend.scripts.export_fixtures --check
```

### Recovering a retained pool

For Step 6A, the failed stack reached `ROLLBACK_COMPLETE`. The domain and
scope had rolled back, the client failed to create and the protected pool
was retained. Before any cleanup, verify the exact failed stack ID, template,
resource states and pool ownership. Check users, clients, domains, grants and
other dependencies. Obtain explicit approval for any deletion.

1. To reuse the stack name, remove only the approved failed stack after
   confirming the pool is `DELETE_SKIPPED` with `DeletionPolicy: Retain`.
   Verify that the pool survives with deletion protection active.
2. [Import the pool by UserPoolId](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/import-resources-manually.html)
   as `UserPool` using a pool-only template matching its live settings.
   Review the single import and wait for `IMPORT_COMPLETE`.
3. Update only `UserPoolTier` to `ESSENTIALS` in place. Reject replacements.
   Verify the same pool ID, MFA, invite policy and tier before adding clients.
4. Apply the full template as an update. Expect only three additions, each
   reaching `CREATE_COMPLETE`. The imported stack ends in `UPDATE_COMPLETE`.
   Verify termination protection, public outputs and hosted login. An
   anonymous S256 redirect check cannot verify a token exchange or refresh.

### New stack only | approval required

Skip these creation commands for the recovered development stack. Confirm the
approved account ID independently. Confirm the exact callback and sign-out
origins with the frontend owner. The default HTTP localhost origin is for
loopback development only. Require an exact HTTPS deployment origin otherwise.
Use a new stack separate from `blanket-run-dev-synthetic-db`. Stop on any
unexpected existing stack, failed command, unknown account or resource change.

```powershell
$profileName = 'blanket-run'
$region = 'ap-southeast-2'
$stack = 'blanket-run-dev-synthetic-cognito'
$change = 'step6-create'
$origin = 'http://localhost:5173'
$suffix = [guid]::NewGuid().ToString('N').Substring(0,16)
$expected = Read-Host 'Enter the independently verified 12-digit account ID'
$actual = aws sts get-caller-identity --profile $profileName --region $region --query Account --output text
if ($LASTEXITCODE -ne 0 -or $expected -notmatch '^[0-9]{12}$' -or $actual -ne $expected) { throw 'Account verification failed' }
aws cloudformation validate-template --profile $profileName --region $region --template-body file://backend/aws/cognito.template.yaml
if ($LASTEXITCODE -ne 0) { throw 'Template rejected' }
aws cloudformation create-change-set --profile $profileName --region $region --stack-name $stack --change-set-name $change --change-set-type CREATE --template-body file://backend/aws/cognito.template.yaml --parameters "ParameterKey=DomainSuffix,ParameterValue=$suffix" "ParameterKey=FrontendOrigin,ParameterValue=$origin"
if ($LASTEXITCODE -ne 0) { throw 'Change set creation failed' }
aws cloudformation wait change-set-create-complete --profile $profileName --region $region --stack-name $stack --change-set-name $change
if ($LASTEXITCODE -ne 0) { throw 'Inspect the change set failure' }
aws cloudformation describe-change-set --profile $profileName --region $region --stack-name $stack --change-set-name $change --query 'Changes[].ResourceChange.[Action,LogicalResourceId,ResourceType]' --output table
```

Creating a change set reserves a stack name. Review exactly four Cognito
additions with no replacements, IAM changes or data-stack resources.
**Stop for execution approval.** After approval, verify the account again
and use the same change set and profile in the same shell.

```powershell
aws cloudformation execute-change-set --profile $profileName --region $region --stack-name $stack --change-set-name $change
if ($LASTEXITCODE -ne 0) { throw 'Execution failed' }
aws cloudformation wait stack-create-complete --profile $profileName --region $region --stack-name $stack
if ($LASTEXITCODE -ne 0) { throw 'Inspect stack events before any retry' }
aws cloudformation update-termination-protection --profile $profileName --region $region --stack-name $stack --enable-termination-protection
if ($LASTEXITCODE -ne 0) { throw 'Verify termination protection before proceeding' }
$outputs = aws cloudformation describe-stacks --profile $profileName --region $region --stack-name $stack --query 'Stacks[0].Outputs' --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read stack outputs' }
$values = @{}
foreach ($item in $outputs) { $values[$item.OutputKey] = $item.OutputValue }
```

Check issuer discovery, the app client, registered URLs, MFA and email
policy, the hosted login page and domain availability. Do not create live
users, issue invitations or insert Users records without separate approval.

### Future local API configuration | after approval

Keep the verified account, profile, prefix, origin and outputs from the
reviewed setup above. The following process-only launcher skips the private
dotenv file so a local signing key can stay in place for rollback. The
backend refuses mixed authentication. Run in a shell without a signing
secret in its process environment.

```powershell
$env:APP_ENV = 'development'
$env:AUTH_MODE = 'cognito'
if ($env:LOCAL_JWT_SECRET) { throw 'Start a shell without LOCAL_JWT_SECRET' }
$env:AWS_PROFILE = $profileName
$env:AWS_REGION = $region
$env:AWS_EXPECTED_ACCOUNT_ID = $expected
$env:TABLE_PREFIX = 'blanket-run-dev-synthetic'
$env:REPOSITORY_BACKEND = 'dynamodb'
$env:DATA_MODE = 'synthetic'
$env:ROUTING_MODE = 'simulated'
$env:ROUTING_FALLBACK = 'disabled'
$env:COGNITO_USER_POOL_ID = $values.UserPoolId
$env:COGNITO_CLIENT_ID = $values.ClientId
$env:COGNITO_SCOPE = $values.AccessScope
$env:CORS_ORIGINS = $origin
@'
import uvicorn
from backend.app.config import Settings
from backend.app.factory import create_app

settings = Settings.load(env_file=None)
if settings.auth_mode != "cognito" or settings.app_env != "development":
    raise SystemExit("Expected development Cognito configuration")
uvicorn.run(create_app(settings), host="127.0.0.1", port=8000)
'@ | .\backend\.venv\Scripts\python.exe -B -
```

A production Lambda deployment is outside this step. Its API requires
`APP_ENV=production`, `AUTH_MODE=cognito`, `REPOSITORY_BACKEND=dynamodb`,
the same three Cognito values, synthetic table prefix, simulated routing
and explicit HTTPS CORS origins. Lambda uses the runtime region and execution
role. Do not provide local profiles, endpoint overrides or developer secrets.
Verify authentication, ownership and revocation with approved test identities
before any operational use. Never put real documents into the synthetic demo.

### Rollback

1. Stop the affected API or withdraw traffic. Disable the affected Users
   approvals through the reviewed administrative path if compromise is
   suspected. Clear browser sessions and revoke refresh tokens. Roll back
   the frontend and API configuration together. Keep production closed to
   development tokens.
2. For a trusted local demo, close the temporary shell, then explicitly
   choose the previous synthetic setup in a new shell. Set
   `$env:APP_ENV = 'development'`, `$env:AUTH_MODE = 'local'` and
   `$env:REPOSITORY_BACKEND = 'sqlite'` with the original ignored secret.
   Ensure there are no Cognito IDs or scope in the active configuration.
   A return to the approved development DynamoDB configuration instead
   requires its existing profile, account, prefix and data-access approval.
   Neither rollback needs a database restore or seed import.
3. Do not delete a stack automatically. For a failed change set, inspect the
   events and retained resources first. Pool retention and deletion protection
   can leave an orphaned pool after a failed creation. For future cleanup
   obtain specific authorization, check the exact Cognito stack ARN, account,
   region and owned resources, and remove only the approved identity resources.
   Stack deletion alone retains the pool. Pool deletion requires an independent
   decision on user retention and protection. Never delete the DynamoDB stack.
