# Vendored MinIO-owned modules

OneBucket builds without fetching any repository owned by MinIO, Inc. Every
`github.com/minio/*` module the server compiles against is stored here and
wired in with a `replace` directive in the root `go.mod`. The copies were taken
from the Go module proxy at the exact versions upstream pinned, and keep their
original module paths, licences and copyright notices.

| Module path | Version imported | Directory | Licence |
| :-- | :-- | :-- | :-- |
| `github.com/minio/cli` | `v1.24.2` | `cli` | MIT |
| `github.com/minio/colorjson` | `v1.0.8` | `colorjson` | no licence file in upstream module |
| `github.com/minio/console` | `v1.7.3` plus fixes to `v1.7.6` (see below) | `console` | AGPL-3.0 |
| `github.com/minio/crc64nvme` | `v1.0.1` | `crc64nvme` | Apache-2.0 |
| `github.com/minio/csvparser` | `v1.0.0` | `csvparser` | no licence file in upstream module |
| `github.com/minio/dnscache` | `v0.1.1` | `dnscache` | MIT |
| `github.com/minio/dperf` | `v0.6.3` | `dperf` | AGPL-3.0 |
| `github.com/minio/filepath` | `v1.0.0` | `filepath` | no licence file in upstream module |
| `github.com/minio/highwayhash` | `v1.0.3` | `highwayhash` | Apache-2.0 |
| `github.com/minio/kms-go/kes` | `v0.3.1` | `kms-go/kes` | AGPL-3.0 |
| `github.com/minio/kms-go/kms` | `v0.5.1-0.20250225090116-4e64ce8d0f35` | `kms-go/kms` | AGPL-3.0 |
| `github.com/minio/madmin-go/v3` | `v3.0.109` | `madmin-go` | AGPL-3.0 |
| `github.com/minio/mc` | `v0.0.0-20250313080218-cf909e1063a9` | `mc` | AGPL-3.0 |
| `github.com/minio/md5-simd` | `v1.1.2` | `md5-simd` | Apache-2.0 |
| `github.com/minio/minio-go/v7` | `v7.0.91` | `minio-go` | Apache-2.0 |
| `github.com/minio/mux` | `v1.9.2` | `mux` | BSD (see LICENSE) |
| `github.com/minio/pkg/v3` | `v3.1.3` | `pkg` | AGPL-3.0 |
| `github.com/minio/selfupdate` | `v0.6.0` | `selfupdate` | Apache-2.0 |
| `github.com/minio/simdjson-go` | `v0.4.5` | `simdjson-go` | Apache-2.0 |
| `github.com/minio/sio` | `v0.4.1` | `sio` | Apache-2.0 |
| `github.com/minio/websocket` | `v1.6.0` | `websocket` | BSD (see LICENSE) |
| `github.com/minio/xxml` | `v0.0.3` | `xxml` | BSD (see LICENSE) |
| `github.com/minio/zipindex` | `v0.4.0` | `zipindex` | Apache-2.0 |

## `mds` (console design system, JavaScript)

`modules/mds` is MinIO's `mds` React component library, starting from v1.0.4
(commit `027fb7f9834e2bd6daba7f62a9d04d9a3606fbe1`, AGPL-3.0-or-later), which
the console web app depends on. Its GitHub repository no longer exists and it
was never published to npm, so the copy was recovered from the Software
Heritage archive of `github.com/minio/mds` (directory
`swh:1:dir:67cf14c0d5800663dd1ad6a35c9a9d0e733c169b`).

It has since been changed for OneBucket: MinIO product logos are removed, the
OneBucket logo components are added, and the login animation that fetched data
from a third-party CDN is gone. `dist/` is built from `src/`
(`make -C modules/console/web-app mds`) and is committed, because the console
consumes it as `file:../../mds/dist`. The console's `yarn.lock` records a
checksum of `dist/`, so commit the two together.

## `console`

`modules/console` is not the version upstream pinned. Upstream removed the
admin UI in two steps (v1.7.4, then v2.0.0), so the module here is v1.7.3, the
last full-featured AGPL release, with every non-removal change from v1.7.4 to
v1.7.6 ported on top. It is rebranded as OneBucket Console, and the licence
plan, SUBNET registration, call-home and release-check features are removed.
See `modules/console/README.md` for how to rebuild the web UI.

Notes:

- `csvparser` and `filepath` shipped without a `go.mod`; a minimal one was added
  so `replace` can target them.
- Changes to these modules are made here directly. There is no upstream to send
  them to for the archived ones, and upstream changes to the others have to be
  ported by hand.
- Third-party (non-MinIO) dependencies are still resolved through the Go module
  proxy as usual.
