# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

OneBucket is a community fork of the open-source MinIO object storage server, published free by OneBusiness (https://onebusiness.ai). It was forked from the last commit of the archived `minio/minio` repository (`7aac2a2c5`, on top of `RELEASE.2025-10-15T17-29-55Z`). The default branch is `main`; its history continues from upstream's `master`.

Source repository: https://github.com/onebusiness-ai/onebucket. Container images are published under the Docker Hub account `onebusinessai` (`onebusinessai/onebucket`, and `onebusinessai/mc` built with `docker build --target mc`).

Project goals: full S3 compatibility, a complete admin UI built into the product, and no dependency on any repository owned by MinIO, Inc.

## Hard rules

- **Licence is AGPL-3.0 and cannot change.** New contributions are accepted inbound under the MIT License (see `CONTRIBUTING.md`), but that does not make the project or any existing file MIT; never describe OneBucket as MIT-licensed. Never remove or alter `LICENSE`, `NOTICE`, `CREDITS`, or the copyright header of any existing file. New files get the same AGPL header.
- **Never copy code from MinIO's proprietary products (AIStor and so on) or from binaries.** Features removed upstream may be restored only from published AGPL versions (for example older console releases from the Go module proxy).
- **"MinIO" is a trademark.** User-visible product naming is "OneBucket" and the binary is `onebucket`. Referring to MinIO factually (the upstream project, "MinIO KES", "MinIO KMS", compatibility notes) is fine.
- **Environment variables are `ONEBUCKET_*`; `MINIO_*` is a supported legacy alias.** All code, help text, docs and tests use the `ONEBUCKET_*` (and `_ONEBUCKET_*`) names only. `internal/legacyenv` copies each `MINIO_X` / `_MINIO_X` to its new name at process start unless the new name is already set, so the new name wins when both are present; the config env file loader in `cmd/common-main.go` applies the same rule. Never read a `MINIO_*` name directly, and never remove the alias. Exceptions that keep their names: `CONSOLE_*` (server-to-console handshake) and variables of other software (`MC_*`, `AWS_*`).
- **Other compatibility identifiers stay as they are**, so existing deployments and clients keep working: the `.minio.sys` metadata directory, `x-minio-*` headers, `/minio/*` routes (health, admin, metrics), `minio_*` metric names, the on-disk formats, and string identifiers in APIs and config such as `"minio"` tier/replication types and `MinIOUsersSys`.
- **Still deliberately unchanged, pending a decision:** the `Server: MinIO` response header and outbound user agent (`MinioStoreName`, `MinioUAName` in `cmd/build-constants.go`), the Veeam SOSAPI model name, and links to `docs.min.io` in a few error hints.
- **The Go module path is still `github.com/minio/minio`** and imports use it. Do not rename it piecemeal; it is a single repo-wide change to be done once the project has a permanent home.
- **No calls to MinIO, Inc. services.** `upstreamServicesDisabled` in `cmd/build-constants.go` turns off the release check against `dl.min.io`, the default self-update source, and SUBNET call-home uploads. Do not reintroduce such calls; an operator-supplied update URL is still honoured.
- Do not invent project URLs, registries, or contact addresses. Unresolved ones are marked `TODO(onebucket): ...`; grep for that marker.

## Versioning

The product version is semantic (`MAJOR.MINOR.PATCH`) and lives in the `VERSION` file at the repository root; it is stamped into the binary as `cmd.SemVer`, used for image tags (`make docker`, `make docker-mc`) and mirrored in the Helm chart's `version`, `appVersion` and default image tags. Git tags are `vX.Y.Z`. The binary also still carries an upstream-style `RELEASE.<commit timestamp>` tag (`cmd.ReleaseTag`), because clients and the admin API parse that form; release builds set `ONEBUCKET_RELEASE=RELEASE` when generating ldflags, otherwise the tag is `DEVELOPMENT.<timestamp>`.

## Release workflow

Work for the next version happens on a branch named `release-X.Y.Z`, created right after the previous release with `VERSION` and the chart's `version`/`appVersion` already bumped. To release: run `make regression` and require a passing report, set the chart's default image tags to the new version, add the release to `CHANGELOG.md` (security fixes and changes in behaviour), merge to `main`, tag `vX.Y.Z`, push, and publish the `onebusinessai/onebucket` and `onebusinessai/mc` images as `X.Y.Z` and `latest` for `linux/amd64` and `linux/arm64`. Then run `regression/run.sh --image onebusinessai/onebucket:X.Y.Z --publish X.Y.Z`, add the report to the table in `regression/releases/README.md` and commit it (it describes the published image, so it lands just after the tag). Then start the next branch. When a change alters behaviour described under `docs/`, update that page in the same change.

## Commands

Go 1.24+ is required (`go.mod` pins toolchain `go1.24.8`; newer local toolchains work).

```sh
go build -o onebucket .            # plain build, ~1–3 min cold
make build                         # release-style build (ldflags, -tags kqueue) to ./onebucket
make install-race                  # race build used by the shell-script test suites
make lint                          # golangci-lint (downloads the linter on first run)
make check-gen                     # regenerate code and fail if generated files or go.sum drift

# Unit tests. The cmd package is very large: always narrow with -run.
go test -tags kqueue,dev ./internal/config/...
go test -tags kqueue,dev ./cmd -run 'TestXLStorage' -count=1
make test                          # lint + build + every unit test (slow)

# End-to-end regression suite (Docker only; about 15 minutes after the first build)
make regression                    # or: cd regression && ./run.sh [--skip-bench] [--only "pytest -k expr"] [--keep]

# Run locally
ONEBUCKET_ROOT_USER=obadmin ONEBUCKET_ROOT_PASSWORD=change-me-long-password \
  ./onebucket server /tmp/ob-data --address 127.0.0.1:9000 --console-address 127.0.0.1:9001
```

Integration suites are shell scripts driven from the Makefile (`make verify`, `verify-healing`, `test-replication`, `test-decom`, `test-iam`, `test-site-replication-*` and others). They live in `buildscripts/` and `docs/**`, and still launch the server as `./minio`; `make install-race` leaves a copy under that name for them. These scripts intentionally keep exporting `MINIO_*` variables: some start old upstream binaries, and the rest double as coverage of the legacy alias.

The container image sets its `*_FILE` defaults under the legacy `MINIO_*` names on purpose (see the comment in `Dockerfile`): a default set under the new name would override a user's legacy setting.

After changing any struct that has a `_gen.go` sibling (msgp serialisation, 36 generators) or a `_string.go` sibling (stringer), run `go generate ./...` and commit the regenerated files.

## Repository layout

- `main.go` only calls `cmd.Main`. **Almost all server code is the single flat package `cmd/`** (about 450 files); file-name prefixes are the module boundaries.
- `internal/` holds supporting packages: `config/` (every config subsystem and its env/KV parsing), `grid/` (internode RPC), `dsync/` (distributed locks), `event/target/` (notification targets), `kms/`, `crypto/`, `bucket/` (lifecycle, replication, object lock, versioning, policy types), `s3select/`, `logger/`, `http/`, `hash/`.
- `modules/` contains every MinIO-owned Go module the server uses (console, madmin-go, pkg, minio-go, mc, kms-go, cli, mux, sio and others), wired through `replace` directives in the root `go.mod`. They keep their original module paths and are edited in place. See `modules/README.md` for versions and licences. Third-party modules still come from the Go proxy.
- `assets/logo/` holds the OneBucket logo sources: `onebucket-mark*.svg` (icon) and `onebucket-logo*.svg` (icon plus wordmark), each with a `-dark` variant for dark backgrounds. They follow the OneBusiness logo's style (four colour bands with thick dark outlines). Markdown pages embed them with a `<picture>` block; the console keeps its own copies because the web app cannot import from outside its folder.
- `regression/` is the end-to-end suite: `docker-compose.yml` (4-node cluster behind nginx, a second site started the legacy way, OpenLDAP and Dex with a server each), `tests/` (pytest with boto3 and `mc`, one file per feature area), `bench/` (a Go load generator in the root module, using the vendored `minio-go`), and `report/generate.py`, which writes `regression/reports/REPORT.md` (ignored by git). A test for a weakness that is known and not fixed is marked `@pytest.mark.known_issue(...)`: it is reported, and does not fail the run. Features the suite does not cover are listed in `NOT_COVERED` in `report/generate.py`; keep that list truthful. See `regression/README.md`.
- `docs/` is a mix of user documentation, config examples, debugging tools (`docs/debugging/`, built by `make build-debugging`) and integration test scripts.
- The chart is `helm/onebucket` (not yet rendered or linted with `helm`). `.github/workflows/` is still upstream's CI and has not been adapted: it triggers on `master` and pulls upstream images. `docs/screenshots/` still holds images with the MinIO logo that need replacing.

## Architecture

Request flow, top to bottom:

1. **Routing and handlers.** `cmd/routers.go` assembles the routers. `cmd/api-router.go` registers the S3 API and maps to `object-handlers.go`, `bucket-handlers.go` and the per-feature `bucket-*-handlers.go` files. `cmd/admin-router.go` and `admin-handlers*.go` serve the admin API under `/minio/admin/v3`, which is what the console and the `mc admin` client talk to through `modules/madmin-go`. STS is in `sts-handlers.go`. Authentication is in `signature-v4*.go` and `auth-handler.go`; authorisation goes through IAM (`iam.go`, `iam-store.go`, backed by `iam-object-store.go` or etcd) using policy types from `modules/pkg/policy`.
2. **`ObjectLayer`** (`cmd/object-api-interface.go`) is the interface every handler calls. The only production implementation is a three-level hierarchy: `erasureServerPools` (`erasure-server-pool.go`, chooses a pool, handles decommission and rebalance) → `erasureSets` (`erasure-sets.go`, hashes an object name to a set) → `erasureObjects` (`erasure-object.go`, `erasure-multipart.go`, does the erasure-coded read/write with quorum, in `erasure-encode.go`/`erasure-decode.go`).
3. **`StorageAPI`** (`cmd/storage-interface.go`) is one drive. `xlStorage` (`xl-storage.go`) is the local implementation; `storageRESTClient` is the same interface over the network to a peer, served by `storage-rest-server.go`. `xl-storage-disk-id-check.go` wraps both with health tracking. Object metadata is `xl.meta`, defined in `xl-storage-format-v2.go` (versions, inline data, free versions); drive and cluster layout is `format.json` (`format-erasure.go`).

Cluster-wide machinery sits beside that path:

- **Internode communication:** `internal/grid` (a multiplexed WebSocket RPC) carries most peer and lock traffic; handlers are registered in `cmd/grid.go`, `peer-rest-*.go` and `storage-rest-*.go`. Distributed locking is `namespace-lock.go` on top of `internal/dsync`.
- **Background work:** the data scanner (`data-scanner.go`, `data-usage*.go`) walks every object and drives lifecycle (`bucket-lifecycle.go`), tiering (`tier*.go`, `warm-backend-*.go`) and heal checks. Healing is `erasure-healing.go`, `global-heal.go`, `background-newdisks-heal-ops.go`. Listing uses a persisted cache (`metacache-*.go`).
- **Replication:** bucket replication (`bucket-replication*.go`), site replication (`site-replication*.go`), and batch jobs (`batch-*.go`).
- **Configuration:** `config-current.go` wires each `internal/config/*` subsystem; settings come from `ONEBUCKET_*` environment variables first, then the stored config under `.minio.sys/config`. Server metadata (IAM, bucket metadata, config) is stored as objects in the hidden `.minio.sys` bucket.
- **Globals:** most subsystems are reached through package-level `global*` variables declared in `cmd/globals.go` and initialised in `cmd/server-main.go` (`serverMain`), which is the best place to read the startup order.
- **Console:** `cmd/common-main.go` (`initConsoleServer`) starts the embedded web UI from `modules/console` on `--console-address`. The React source is `modules/console/web-app/src`; the compiled bundle in `modules/console/web-app/build` is embedded into the binary by `web-app/assets.go`, so UI changes need a web-app rebuild before `go build`. The console here is the last full-featured AGPL release (v1.7.3 with fixes up to v1.7.6), not the stripped object browser upstream pinned; it talks to the server only through the admin and S3 APIs. Its design-system dependency `mds` is vendored at `modules/mds` because the upstream repository no longer exists. The web app is Create React App with yarn 4. Rebuild with `make -C modules/console/web-app build-static` (about three minutes), then `go build`; after editing `modules/mds/src` run `make -C modules/console/web-app mds` first and commit `modules/mds/dist` together with the console's `yarn.lock`. The console is rebranded as OneBucket Console and must make no request to any external host: licence-plan, SUBNET, call-home and release-check features were removed and must not come back. See `modules/console/README.md`.

## Conventions

- Keep the diff against upstream small in code that has not otherwise changed: do not rename identifiers, reword comments, or reformat for branding alone. This keeps upstream-era patches and other forks' fixes portable.
- Tests in `cmd/` often start an in-process erasure backend through helpers in `cmd/test-utils_test.go` (`prepareErasure`, `ExecObjectLayerTest`, `initTestServerWithBackend`); prefer those over ad-hoc setup.

## Known test failure

`TestTrackingResponseWriter` in `cmd/` fails with Go 1.26.4 on untouched upstream code as well (it writes a body after a 1xx status, which that Go version rejects). It has not been checked against the pinned Go 1.24 toolchain. Every other test in `cmd/` and `internal/` passes.
