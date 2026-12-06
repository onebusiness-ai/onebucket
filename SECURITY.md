# Security Policy

OneBucket is a community fork of the open-source MinIO server. It is not affiliated with, endorsed by, or sponsored by MinIO, Inc.

**Do not report OneBucket vulnerabilities to MinIO, Inc.** MinIO, Inc. does not maintain this code base and its security contacts do not handle reports for it.

## Supported Versions

Only the latest release receives security fixes. Releases are tagged `vX.Y.Z` in the source repository and published as container images on Docker Hub (`onebusinessai/onebucket`, with the client as `onebusinessai/mc`); there are no other pre-built binaries. To receive a fix, update to the latest release, or to the latest source and rebuild.

The security fixes in each release are listed in [CHANGELOG.md](CHANGELOG.md).

## Reporting a Vulnerability

Please report security bugs in OneBucket privately, not through public issues or pull requests.

Use either of these private channels:

- [Report a vulnerability](https://github.com/onebusiness-ai/onebucket/security/advisories/new) on GitHub (the "Report a vulnerability" button under the repository's Security tab). This needs a GitHub account; the report is visible only to you and the maintainers.
- Email <security@onebusiness.ai>.

Please provide a detailed explanation of the issue. In particular, outline the type of the security
issue (DoS, authentication bypass, information disclosure, ...) and the assumptions you're making (e.g. do
you need access credentials for a successful exploit).

OneBucket is maintained on a best-effort basis. No response times are guaranteed.

### Disclosure Process

OneBucket intends to use the following disclosure process:

1. Once the security report is received, a maintainer tries to verify and reproduce
   the issue and determines the impact it has.
2. A maintainer will respond and either confirm or reject the security report.
   If the report is rejected the response explains why.
3. Code is audited to find any potential similar problems.
4. Fixes are prepared for the current source tree and released as a new version.
5. Once the fix is released, a security advisory is published under
   [Security advisories](https://github.com/onebusiness-ai/onebucket/security/advisories)
   in the source repository, and the fix is described in [CHANGELOG.md](CHANGELOG.md).
   Please say in your report whether OneBucket should mention your contribution w.r.t. fixing
   the security issue. By default OneBucket will **not** publish this information to protect your privacy.

This process can take some time, especially when coordination is required with maintainers of other projects.
Every effort will be made to handle the bug in as timely a manner as possible, however it's important that we
follow the process described above to ensure that disclosures are handled consistently.
