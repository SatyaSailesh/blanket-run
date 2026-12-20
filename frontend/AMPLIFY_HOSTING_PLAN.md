# Amplify Hosting plan for the hackathon

## Scope for approval

Use one static Amplify Hosting app in Sydney (`ap-southeast-2`) and connect
only `integration/local-test`. Publish the reviewed commit. Disable automatic
branch discovery and deploy only the reviewed revision. The first URL can use
the Amplify-managed HTTPS hostname. Production here means the frontend build
mode. Operations will still use the existing synthetic AWS development system.
No Amplify backend environment, new Cognito pool, runtime execution role,
custom domain, or Amazon Location changes are needed.

The site is publicly reachable. `/?mode=demo#dashboard` opens the browser-only
simulator without credentials. `/?mode=secure#dashboard` starts the protected
Cognito flow. The Amplify site needs no site-wide password gate. Configure
an HTTP 200 rewrite from `/auth/callback` to `/index.html` on the same origin
and retain callback query parameters. The other routes use the root path and
a fragment. Keep static asset paths distinct from SPA rewrites.

## Build and public configuration

Set the Amplify monorepo app root and `AMPLIFY_MONOREPO_APP_ROOT` to
`frontend`. Build from that directory on Node 22.20.0 or a tested compatible
22.x patch. Keep the whole checkout available during the build because Vite
imports the six reviewed synthetic JSON exports from the sibling `datasets/`
directory. Publish only `frontend/dist`.

```yaml
version: 1
applications:
  - appRoot: frontend
    frontend:
      phases:
        preBuild:
          commands:
            - nvm install 22.20.0
            - nvm use 22.20.0
            - npm ci
        build:
          commands:
            - npm run build
      artifacts:
        baseDirectory: dist
        files:
          - '**/*'
      cache:
        paths:
          - node_modules/.cache/**/*
```

Configure these branch-level public build inputs using reviewed stack
outputs. Vite embeds them in the static bundle.

| Key | Value |
| --- | --- |
| `VITE_USE_MOCKS` | `false` |
| `VITE_READ_ONLY` | `true` |
| `VITE_API_BASE_URL` | Existing serverless `ApiBaseUrl`, ending in `/api/v1` |
| `VITE_COGNITO_ISSUER` | Existing Cognito `Issuer` |
| `VITE_COGNITO_CLIENT_ID` | Existing public `ClientId` |
| `VITE_COGNITO_BASE_URL` | Existing `HostedBaseUrl` |
| `VITE_COGNITO_REDIRECT_URI` | `https://<approved-host>/auth/callback` |
| `VITE_COGNITO_LOGOUT_URI` | `https://<approved-host>/` |
| `VITE_COGNITO_SCOPES` | `openid email blanket-run/access` |

Give the Amplify GitHub integration access only to the selected repository.
No AWS application credentials, client secrets, login tokens, private
environment files or operator evidence belong in this build.

## Same-origin and AWS update plan

1. After approval, pick the exact HTTPS frontend origin from the Amplify
   configuration. Keep the localhost callback and logout addresses.
2. Prepare an in-place Cognito CloudFormation update adding the exact
   HTTPS callback and logout URLs to the existing public client. The current
   template has a single `FrontendOrigin` parameter. Extend its allowlists
   additively in an independently reviewed backend change. Replacing that
   parameter would remove localhost. Require a change set that modifies
   only the browser client's URL lists and preserves the client ID, PKCE
   code flow, scopes, required MFA, and rotation.
3. Prepare a separate serverless change set setting
   `ProductionFrontendOrigin` to the exact new origin. Retain localhost.
   Expect only API Gateway's CORS properties to change. Keep the authorizer,
   other stack parameters, and enabled expiry schedule at their deployed
   values. The existing HTTP API handles CORS. See the backend
   [deployment runbook](../backend/DEPLOYMENT.md).
4. Verify the deployed public journey, HTTPS callback rewrite, localhost and
   production preflights, unlisted-origin denial, anonymous API denial, and
   read-only admin login, refresh and logout. Verify the build output contains
   synthetic fixtures only. Retain the reviewed commit and a tested build
   for rollback. On rollback, redeploy a previous good revision or stop
   serving the new frontend, then remove only the new CORS and Cognito URL
   entries through reviewed state-only updates.

## Estimated hosting cost

The local build was about 24 MB before compression. For a small judging
month assume 10 three-minute Standard builds, 0.25 GB of CDN-stored artifacts
and 5 GB served. At the published Amplify Hosting pay-as-you-go rates the
example costs approximately **USD $1.06** before free allowances or taxes:
`30 × $0.01 + 0.25 × $0.023 + 5 × $0.15`. At 25 GB served under the same
assumptions the estimate is about **$4.06**. The static app uses no SSR.
Existing API and Cognito charges are separate. Public demo requests use
the CDN and the local browser ledger.

AWS also publishes newer account-level Basic and Pro plans separately.
Verify which plan the account's Hosting console offers before enabling
any subscription or overages. Basic advertises $0 within shared allowances
and can pause at its limits. The estimate above uses the separate Hosting
rate card and no assumed credits or account eligibility.

[AWS Amplify Hosting pricing](https://aws.amazon.com/amplify/amplifyhosting/)
· [Amplify plan pricing](https://aws.amazon.com/amplify/pricing/)
· [Regional availability](https://docs.aws.amazon.com/general/latest/gr/amplify.html)
· [Monorepo build settings](https://docs.aws.amazon.com/amplify/hosting/userguide/monorepo-configuration.html)
· [SPA rewrites](https://docs.aws.amazon.com/amplify/hosting/userguide/redirects.html)
· [Cognito app client settings](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cognito-userpoolclient.html)
· [HTTP API CORS](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-cors.html)
