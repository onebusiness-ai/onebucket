# Changelog

## 1.0.2 (in development)

### Added

- An end-to-end regression and benchmark suite under `regression/`. It runs in Docker, tests OneBucket from the outside across 28 feature areas, measures throughput and latency, and writes one Markdown report. See [regression/README.md](regression/README.md).
- A security contact (`security@onebusiness.ai`) and GitHub private vulnerability reporting; see [SECURITY.md](SECURITY.md).

### Known issues found by the regression suite

- The `aws:SourceIp` policy condition trusts the `X-Forwarded-For` header sent by the client, so a client that can reach the server directly can claim any address. Confirmed; not fixed yet.
- `GetBucketPolicyStatus` answers `IsPublic=false` for buckets that allow anonymous access.
- Lifecycle rules with `AbortIncompleteMultipartUpload` are rejected.

Object-lock enforcement in multi-object deletes, listed under 1.0.1 as not yet assessed, is now covered by the suite and holds.

## 1.0.1

Security release. It fixes the vulnerabilities published during 2026 against the last open-source MinIO code, which OneBucket inherited. All users of 1.0.0 should upgrade.

### Security fixes

| Advisory | Problem | Fix |
| --- | --- | --- |
| CVE-2026-40344, CVE-2026-41145 | An upload using `STREAMING-UNSIGNED-PAYLOAD-TRAILER` was accepted with no valid signature, when the access key was given in the `X-Amz-Credential` query parameter or the upload was an auto-extracted archive. Anyone who knew an access key could write objects as that key. | The signature is verified whenever an unsigned-trailer upload names an access key, in `PutObject`, `UploadPart` and archive extraction. |
| CVE-2026-33322 | OpenID Connect accepted ID tokens signed with HMAC using the client secret, so anyone who knew the client secret (or any caller, when the secret was empty) could forge a token for any identity. | Only asymmetric signatures, verified with the provider's published keys, are accepted. |
| CVE-2026-33419 | `AssumeRoleWithLDAPIdentity` returned different errors for an unknown user and a wrong password, and allowed unlimited attempts. | All failures return the same message; the cause is written to the server log. Failed attempts are limited to 5 per minute for one username from one client address and 50 per minute from one client address. |
| CVE-2026-34204 | `X-Minio-Replication-*` headers on an ordinary upload were stored as internal encryption metadata, making the object unreadable. | These headers are honoured only on replica writes, and are dropped otherwise. Replica writes now require the `s3:ReplicateObject` permission in `CopyObject` and `CreateMultipartUpload` as well as `PutObject`. |
| CVE-2026-39414 | S3 Select read a CSV object with no record delimiter into memory whole. | A CSV record is limited to 1 MiB; a longer one fails with `CSVParsingError`. |
| CVE-2026-42600 | The inter-node `ReadMultiple` call accepted `..` in its bucket, prefix and file names, and could read files outside the drive. | Every drive call refuses a volume, path or path component that contains a `..` segment. This covers `ReadMultiple` and the same weakness in the other inter-node storage calls. |
| (no advisory) | `DeleteObjectTagging` read the object, and could forward the request to a replication peer, before checking the caller's permission. | The request is authenticated before the object is read and authorised before it is forwarded or a "not found" answer is given. |

### Changes in behaviour

- An OpenID Connect provider that signs ID tokens with `HS256`, `HS384` or `HS512` no longer works. Configure the provider to sign with an RSA or ECDSA key.
- A failed LDAP login through STS returns `LDAP authentication failed: ...` in place of the directory's own error text, and returns HTTP 429 (`TooManyRequests`) once the attempt limit is reached. Logins through the console come from the server's own address and share one per-address limit. The limit is counted by each server process separately.
- Replication to a OneBucket target needs `s3:ReplicateObject` on the target for multipart and metadata-only replication too. Targets set up as the replication documentation describes already grant it.
- An S3 Select query over CSV with a record longer than 1 MiB fails.

### Not yet assessed

Maintainers of other forks of the same code have reported further weaknesses without a public advisory: bucket-level writes authorised through object-level grants, the `aws:SourceIp` condition trusting forwarded headers, and object-lock enforcement in multi-object deletes. These have not yet been confirmed or fixed in OneBucket.

## 1.0.0

First release of OneBucket: the last open-source MinIO server code with the full admin console restored, the product and environment variables renamed (`MINIO_*` names remain as aliases), all MinIO-owned modules vendored, and all calls to MinIO, Inc. services removed.
