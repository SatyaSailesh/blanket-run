# Sydney deployment artifacts

| Setting | Value |
| --- | --- |
| AWS profile | `blanket-run` |
| Region | `ap-southeast-2` |
| Artifact stack | `blanket-run-dev-synthetic-artifacts` |
| Bucket | `blanket-run-dev-synthetic-artifacts-3da13f52fd9366ce` |
| Subsequent API stack | `blanket-run-dev-synthetic-serverless` |
| Object key | `blanket-run/releases/<64-lowercase-hex-sha256>.zip` |

The read-only review found zero account-owned Sydney buckets and received
HTTP 404 for the proposed name. S3 bucket names share a namespace, so the
name is provisional until creation succeeds.

The [artifact template](artifacts.template.yaml) contains a bucket and
bucket policy. It enables versioning, all four public access blocks and
SSE-S3 with AES256. Bucket owner enforced ownership disables ACLs.
The policy denies HTTP access and requires `If-None-Match: *` for uploads
under the release prefix. It denies deleting objects and versions on that
prefix to preserve rollback artifacts. Use the single-request `s3api
put-object` command in the [serverless runbook](../DEPLOYMENT.md#commands-for-the-approved-deployment-window).
The prepare script derives the name from the file's bytes. The request
supplies the same digest as the S3 checksum, and Lambda publishes the
version only if its code digest matches. IAM limits the uploader to the
specific reviewed key. S3 policy enforces the create-only request and
does not derive a SHA-256 key from the content itself. [AWS conditional
write policy](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)

## Permission handoff

Use these S3 permissions on separate reviewed identities. Here
`BucketArn` is `arn:aws:s3:::blanket-run-dev-synthetic-artifacts-3da13f52fd9366ce`
and `ReleaseArn` is that ARN followed by `/blanket-run/releases/`, the
reviewed digest, and `.zip`. Substitute the exact ARN instead of granting
a release-prefix wildcard. There is no S3 grant on either Lambda execution
role. CloudFormation permissions for its stack and the serverless
resource permissions remain separate from these S3 permissions.

| Identity | Resource | Required actions |
| --- | --- | --- |
| Artifact-stack execution identity | BucketArn | `s3:CreateBucket`, `s3:PutBucketTagging`, `s3:PutBucketVersioning`, `s3:PutBucketPublicAccessBlock`, `s3:PutEncryptionConfiguration`, `s3:PutBucketOwnershipControls`, `s3:PutBucketPolicy` |
| Artifact-stack execution identity and configuration verifier | BucketArn | `s3:GetBucketLocation`, `s3:GetBucketTagging`, `s3:GetBucketVersioning`, `s3:GetBucketPublicAccessBlock`, `s3:GetEncryptionConfiguration`, `s3:GetBucketOwnershipControls`, `s3:GetBucketPolicy`, `s3:GetBucketPolicyStatus` |
| Approved release uploader | ReleaseArn | `s3:PutObject` with `StringEquals` on `s3:if-none-match` set to the literal `*` |
| Release verifier and serverless deployment identity | ReleaseArn | `s3:GetObjectVersion` for the pinned S3 version and checksum verification |

For `s3:CreateBucket`, use its own allow statement restricted by
`StringEquals` on `s3:LocationConstraint` with value `ap-southeast-2`.
Use a version-specific deployment parameter. When the version ID is known,
the `s3:GetObjectVersion` statement can also use `StringEquals` on
`s3:VersionId`. If the deployment uses an execution role, limit
`iam:PassRole` to its exact ARN and intended service. Creation
permissions are separate from any future cleanup approval. Deployment
needs neither `s3:PutObjectAcl` nor release deletion permission. Verify
actual deployer access during the approved window.

## After separate approval

Verify the expected account with STS and the proposed name, then prepare
and inspect a change set for the artifact stack.

```powershell
$artifactStack = 'blanket-run-dev-synthetic-artifacts'
$change = 'initial-private-artifact-bucket'
aws cloudformation create-change-set --profile blanket-run --region ap-southeast-2 --stack-name $artifactStack --change-set-name $change --change-set-type CREATE --template-body file://backend/aws/artifacts.template.yaml
if ($LASTEXITCODE -ne 0) { throw 'Unable to create the artifact change set' }
aws cloudformation wait change-set-create-complete --profile blanket-run --region ap-southeast-2 --stack-name $artifactStack --change-set-name $change
if ($LASTEXITCODE -ne 0) { throw 'Inspect the artifact change-set status' }
aws cloudformation describe-change-set --profile blanket-run --region ap-southeast-2 --stack-name $artifactStack --change-set-name $change
```

Expect two additions, `ArtifactBucket` and `ArtifactBucketPolicy`.
Execute only the inspected change set within the separately approved
window, wait for `CREATE_COMPLETE`, then verify ownership, encryption,
public access controls, versioning and the bucket policy. For the first
upload to a bucket whose versioning has just been enabled, wait 15
minutes for versioning propagation before writing. Capture the object
version and verify the checksum using `s3api head-object --version-id`
with `--checksum-mode ENABLED`. Keep that manifest for rollback.
[AWS versioning prerequisites](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html)

Deleting or rolling back the serverless stack leaves the artifact stack
intact. The bucket and policy have retain settings and release deletion
is denied. Cleanup requires separate retention and deletion approval.

## Cost estimate

The Sydney S3 Standard rates used for the estimate are USD $0.025 per
GB-month, $0.0055 per 1,000 PUT-class requests and $0.00044 per 1,000
GET-class requests. At five retained 27.5 MB ZIPs, five uploads and
20 reads per month, the artifact bucket adds about **USD $0.0035 per
month**, before taxes and any applicable transfer charges. The Sydney
serverless workload estimate remains about **USD $0.63 per month** with
expiry disabled. [Amazon S3 pricing](https://aws.amazon.com/s3/pricing/)
