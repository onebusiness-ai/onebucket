<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/onebucket-logo-dark.svg">
    <img src="assets/logo/onebucket-logo.svg" alt="OneBucket" width="360">
  </picture>
</p>

# OneBucket

OneBucket is an S3-compatible object storage server, published as a free offering by [OneBusiness](https://onebusiness.ai) under the GNU AGPL v3.0 license.

> [!IMPORTANT]
> OneBucket is a community fork of the open-source MinIO server. It is not affiliated with, endorsed by, or sponsored by MinIO, Inc.
> "MinIO" is a trademark of MinIO, Inc. and is used here only to describe where this code comes from and what it is compatible with.

## Status

- **Security.** OneBucket starts from the last open-source MinIO code, which upstream stopped maintaining. Every vulnerability published against that code during 2026 is fixed, and so is a weakness in the `aws:SourceIp` policy condition found by OneBucket's own testing (see the [changelog](CHANGELOG.md)). Each fix has a regression test.
- **Production readiness.** The maintainers consider OneBucket ready for production use from release 1.0.2, on this evidence: every release must pass the [regression suite](regression/README.md), which tests a 4-node cluster end to end, a node outage and recovery, TLS, and an upgrade from drives written by the last open-source MinIO release; the report of each release is [published](regression/releases/README.md). Know the limits before you rely on it: the fixes have not had an independent security review; one weakness reported by another fork (bucket-level writes authorised through object-level grants) has not yet been assessed; the suite runs for minutes on one machine, so long-running and large-scale behaviour is not tested; and site replication, pool expansion and decommission, TLS between cluster nodes and the Helm chart are not covered. Each report lists what is not covered and the known issues. Test it with your own workload first, and keep backups.
- **Behind a reverse proxy**, set `ONEBUCKET_API_TRUSTED_PROXIES` (new in 1.0.2); see [Trusted proxies](docs/config/README.md#trusted-proxies).
- The current release is **1.0.1**; see the [changelog](CHANGELOG.md). Container images are published on Docker Hub as [`onebusinessai/onebucket`](https://hub.docker.com/r/onebusinessai/onebucket) (server) and [`onebusinessai/mc`](https://hub.docker.com/r/onebusinessai/mc) (client), for `linux/amd64` and `linux/arm64`. There are no other pre-built binaries or packages; build those from source as described below.
- The fork is at an early stage. The documentation under `docs/` and the Helm chart under `helm/` are inherited from upstream and have been renamed and adjusted for OneBucket, but not yet re-tested end to end; the shell test scripts under `docs/` and `buildscripts/` and the CI configuration still use the upstream names.
- OneBucket is provided without warranty and without any support commitment. See [LICENSE](LICENSE).

## Build from source

You need [Go](https://go.dev/doc/install) 1.24 or newer and `git`.

```sh
git clone https://github.com/onebusiness-ai/onebucket.git
cd onebucket
go build -o onebucket .
```

This produces a single binary named `onebucket`. Use the `GOOS` and `GOARCH` environment variables to build for another platform, for example `env GOOS=linux GOARCH=arm64 go build -o onebucket .`.

Alternatively, with `make` and `bash` installed:

```sh
make build     # builds ./onebucket with version information stamped in
make install   # same, then copies it to $(go env GOPATH)/bin/onebucket
```

`make build` additionally builds the small debugging tools under `docs/debugging/` into the repository root.

## Quick start

Choose root credentials, then start a single-node server on a data directory:

```sh
export ONEBUCKET_ROOT_USER=admin
export ONEBUCKET_ROOT_PASSWORD=change-me-to-a-long-secret
./onebucket server /data --console-address ":9001"
```

- The S3 API listens on port `9000`: <http://127.0.0.1:9000>.
- The embedded web console listens on port `9001`: <http://127.0.0.1:9001>. Log in with the root credentials. Without `--console-address` the console picks a random port.
- `/data` can be any empty directory the server can write to.

If you do not set them, the server falls back to the well-known upstream default credentials `minioadmin:minioadmin`; always set your own for anything beyond a local test. The upstream variable names `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` are still accepted (see [Compatibility](#compatibility)).

Any S3-compatible client or SDK can then talk to the server at `http://127.0.0.1:9000` using those credentials.

## Container image

Run the published image:

```sh
docker run -p 9000:9000 -p 9001:9001 \
  -v onebucket-data:/data \
  -e ONEBUCKET_ROOT_USER=admin \
  -e ONEBUCKET_ROOT_PASSWORD=change-me-to-a-long-secret \
  onebusinessai/onebucket:1.0.1 server /data --console-address ":9001"
```

To build it yourself instead, use the [Dockerfile](Dockerfile): a multi-stage build that compiles `onebucket` from this source tree and does not download any pre-built server binary.

```sh
docker build -t onebucket:dev .
```

`make docker` runs the same build and also stamps version information into the binary. The image also contains the `mc` client, built from the copy under `modules/mc`; `docker build --target mc -t onebucket-mc:dev .` (or `make docker-mc`) builds a client-only image, which the Helm chart's provisioning job uses. For compatibility with compose files and charts written for the upstream image, the image entrypoint also accepts `minio server ...` and runs `onebucket`.

## Repository layout

This repository is a monorepo: it contains everything needed to build the server without fetching code from MinIO-owned repositories.

| Path | Contents |
| --- | --- |
| `main.go`, `cmd/`, `internal/` | The server itself. |
| `modules/` | Vendored copies of the Go libraries the server depends on that were originally published by MinIO, Inc. (for example `minio-go`, `madmin-go`, `pkg`, `console`). They are wired into the build with `replace` directives in `go.mod`. |
| `buildscripts/`, `Makefile` | Build and test tooling. |
| `Dockerfile`, `dockerscripts/` | Container image build and entrypoint. |
| `docs/` | Documentation, configuration examples, debugging tools and test scripts. Start with [docs/config/README.md](docs/config/README.md) for server configuration. |
| `helm/onebucket/` | A Helm chart for Kubernetes. See [helm/onebucket/README.md](helm/onebucket/README.md). |
| `regression/` | An end-to-end regression and benchmark suite that runs in Docker and writes a Markdown report. See [regression/README.md](regression/README.md). |

Third-party Go dependencies are still fetched by the Go toolchain in the usual way.

## Compatibility

OneBucket renames the product, the binary and the environment variables, and keeps the other identifiers that existing deployments, clients and tooling depend on.

### Environment variables

Every server environment variable is named `ONEBUCKET_*`, for example `ONEBUCKET_ROOT_USER`, `ONEBUCKET_ROOT_PASSWORD` and `ONEBUCKET_VOLUMES` (internal and debugging variables are named `_ONEBUCKET_*`).

The upstream `MINIO_*` and `_MINIO_*` names keep working as legacy aliases, so an existing deployment does not have to change its configuration:

- At startup the server copies each `MINIO_X` variable to `ONEBUCKET_X`, unless `ONEBUCKET_X` is already set. When both are set, `ONEBUCKET_X` wins.
- Keys in the config environment file (`ONEBUCKET_CONFIG_ENV_FILE`) are treated the same way.

Variables that belong to other software keep their names, for example the `MC_*` variables of the `mc` client.

### Unchanged from upstream

- **On-disk layout**: the `.minio.sys` metadata directory on each drive, and the on-disk formats.
- **Default configuration directory**: `~/.minio` (including `~/.minio/certs` for TLS certificates).
- **HTTP headers**: `x-minio-*`.
- **HTTP routes**: `/minio/*` (health, metrics and admin endpoints).
- **Metric names**: `minio_*`.
- **API and configuration identifiers**: for example the `minio` tier and replication target type and `arn:minio:...` ARNs.
- **Default credentials**: `minioadmin:minioadmin` when none are configured.
- **Go module path**: `github.com/minio/minio`, for now.

### Client tools

OneBucket does not ship its own command-line client. The upstream MinIO Client (`mc`) and the MinIO SDKs (for example `minio-go`) are separate products of MinIO, Inc.; they, and any other S3-compatible client, work against OneBucket. The documentation under `docs/` uses `mc` in its examples. The source of the `mc` version the server was built against is vendored under `modules/mc`.

## Testing a build yourself

The [regression suite](regression/README.md) starts a complete environment in Docker (a 4-node cluster, a second site, LDAP and OpenID Connect providers), tests OneBucket end to end, benchmarks it, and writes one report. It needs only Docker. The report of each release is published under [regression/releases](regression/releases/README.md).

```sh
cd regression
./run.sh                                          # build this source tree and test it
./run.sh --image onebusinessai/onebucket:latest   # test a published image
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [PULL_REQUESTS_ETIQUETTE.md](PULL_REQUESTS_ETIQUETTE.md). Participation is covered by the [code of conduct](code_of_conduct.md).

To report a security issue, write to <security@onebusiness.ai>; see [SECURITY.md](SECURITY.md).

## License and attribution

- OneBucket is licensed under the [GNU AGPLv3](LICENSE), the same license as the upstream MinIO server it is derived from. If you modify OneBucket and let others use it over a network, the AGPLv3 requires you to offer them the corresponding source. See [COMPLIANCE.md](COMPLIANCE.md).
- Original work is copyright MinIO, Inc. and its contributors; existing copyright notices are retained. See [NOTICE](NOTICE) and [CREDITS](CREDITS).
- The documentation under `docs/` is licensed under [CC BY 4.0](docs/LICENSE).
- "MinIO" and the MinIO logo are trademarks of MinIO, Inc. The AGPLv3 does not grant trademark rights, and OneBucket does not claim any.
