# Changelog

## 1.0.2

OneBucket is declared production ready with this release; see the status section of the [README](README.md) for the evidence and the limits.

### Security fixes

- **`aws:SourceIp` could be forged.** The server took the client address from the `X-Forwarded-For`, `X-Real-IP` and `Forwarded` headers of any request, so a client could claim any address and satisfy (or escape) a policy condition on `aws:SourceIp`, and put a false address in audit logs. Inherited from upstream. These headers are now believed only from proxies named in the new `ONEBUCKET_API_TRUSTED_PROXIES` setting, and in `X-Forwarded-For` only the entry added by such a proxy counts. The embedded console applies the same rule.

### Changes in behaviour

- **Deployments behind a reverse proxy or load balancer must set `ONEBUCKET_API_TRUSTED_PROXIES`** to the proxy's addresses or CIDR ranges. Until they do, every request appears to come from the proxy: policies with `aws:SourceIp` conditions will not match client addresses, and logs show the proxy. See [Trusted proxies](docs/config/README.md#trusted-proxies). An invalid value stops the server at startup.

### Added

- An end-to-end regression and benchmark suite under `regression/`. It runs in Docker, tests OneBucket from the outside across 30 feature areas, measures throughput and latency, and writes one Markdown report. It includes a server with TLS, and an upgrade test that starts OneBucket on drives written by the last open-source MinIO release. See [regression/README.md](regression/README.md). The report of each release is published under `regression/releases/`.
- A security contact (`security@onebusiness.ai`) and GitHub private vulnerability reporting; see [SECURITY.md](SECURITY.md).

### Known issues found by the regression suite

Not fixed in this release:

- `GetBucketPolicyStatus` answers `IsPublic=false` for buckets that allow anonymous access.
- Lifecycle rules with `AbortIncompleteMultipartUpload` are rejected.

Of the three weaknesses listed under 1.0.1 as not yet assessed: the `aws:SourceIp` one is fixed above; object-lock enforcement in multi-object deletes is covered by the suite and holds; object-level grants (ACLs) remain unassessed.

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
