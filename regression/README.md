# OneBucket regression suite

An end-to-end test and benchmark environment for OneBucket. One command builds OneBucket, starts a complete environment in Docker, tests it from the outside the way clients use it, measures its performance, and writes a single Markdown report.

It is meant for two audiences:

- **Maintainers**, to check a change or a release before it ships.
- **Users**, to check a OneBucket image for themselves before relying on it.

## Requirements

- Docker with Docker Compose v2.
- About 8 GiB of memory and 12 GiB of free disk for Docker.
- Internet access for the first build (base images, Python packages, and the Go modules of the upstream release used by the upgrade test).
- Nothing else: no Go, Python or other tools on the host.

## Run it

```sh
cd regression
./run.sh                                          # build OneBucket from this source tree and test it
./run.sh --image onebusinessai/onebucket:latest   # test a published image instead
```

The report is written to `reports/REPORT.md`. The exit status is 0 only when every test passed.

A full run takes roughly 20 to 30 minutes, most of it the first image build.

| Option | Effect |
| --- | --- |
| `--image NAME` | Test an existing image instead of building one. It is pulled if it is not present locally. |
| `--skip-bench` | Leave the benchmark out. |
| `--quick` | Short benchmark: 5 seconds per workload, two object sizes. |
| `--skip-resilience` | Leave out the phase that stops a cluster node. |
| `--skip-upgrade` | Leave out the upgrade from upstream MinIO data. |
| `--only EXPR` | Run only the tests matching a `pytest -k` expression, for example `--only "versioning or lock"`. Skips the resilience phase and the benchmark. |
| `--publish VERSION` | Also save the report as `releases/VERSION.md`. Only a complete run can be published. |
| `--keep` | Leave the environment running afterwards, to inspect it or rerun tests. |
| `--down` | Stop the environment and delete its data. |

Benchmark settings can be changed with environment variables: `BENCH_DURATION` (default `15s` per workload), `BENCH_CONCURRENCY` (`16`), `BENCH_SIZES` (`4KiB,1MiB,16MiB`), `BENCH_MAX_BYTES` (`1GiB` written per object size at most).

## What it starts

Everything runs in one Docker Compose project on one private network. No port is published on the host.

| Service | What it is |
| --- | --- |
| `node1` to `node4` | The main target: a distributed OneBucket cluster of 4 nodes with 2 drives each, erasure coded. |
| `lb` | nginx load balancer in front of the cluster. Tests and benchmark go through it. It is the cluster's only trusted proxy (`ONEBUCKET_API_TRUSTED_PROXIES`), which is why the test network has a fixed subnet, `10.89.77.0/24`. |
| `site2` | A second, single-node OneBucket. It is the replication and tiering target and serves FTP and SFTP. It is deliberately started the upstream way, as `minio server` with `MINIO_*` variables, to cover the compatibility aliases. |
| `ob-tls` | A single-node OneBucket serving HTTPS with a certificate from a private CA made for the run, and with certificate-based credentials enabled. |
| `legacy`, `ob-upgrade` | The upgrade test. `legacy` is the last open-source MinIO release (`RELEASE.2025-10-15T17-29-55Z`), compiled from its published source because upstream no longer publishes images. It writes a deployment and stops; `ob-upgrade` is OneBucket started on the same drives with the same settings. |
| `openldap`, `ob-ldap` | An LDAP directory and a OneBucket server that uses it for identity. |
| `dex`, `ob-oidc` | An OpenID Connect provider and a OneBucket server that uses it for identity. |
| `webhook` | Receives bucket notifications so tests can check them. |
| `runner` | Runs the tests: Python, pytest, the AWS SDK (boto3) and the `mc` client taken from the image under test. |
| `bench` | The load generator (`bench/`), a small Go program built from this repository. |

Every credential in `docker-compose.yml` and `config/` is a throwaway value for this isolated network. Do not reuse them.

## What it tests

The tests are in `tests/`, one file per area:

| File | Area |
| --- | --- |
| `test_01_health.py` | Health endpoints, server information, Prometheus metrics |
| `test_02_buckets.py` | Bucket create, list, delete, naming rules, tags |
| `test_03_objects.py` | Upload, download, ranges, conditional requests, metadata, copy, special keys |
| `test_04_listing.py` | Listing: prefixes, delimiters, pagination, large listings |
| `test_05_multipart.py` | Multipart uploads, part copy, SDK transfer manager |
| `test_06_checksums.py` | Additional checksums and payload integrity |
| `test_07_presigned.py` | Presigned URLs and browser POST uploads |
| `test_08_versioning.py` | Versions, delete markers, suspended versioning |
| `test_09_object_lock.py` | Retention (governance and compliance) and legal hold |
| `test_10_encryption.py` | SSE-S3, SSE-KMS, bucket default encryption |
| `test_11_tagging.py` | Object tags |
| `test_12_bucket_policy.py` | Bucket policies, anonymous access, CORS, ACL compatibility |
| `test_13_iam.py` | Users, groups, policies, access keys |
| `test_14_sts.py` | Temporary credentials (AssumeRole) and session policies |
| `test_15_ldap.py` | LDAP login, policy mapping, login rate limit |
| `test_16_oidc.py` | OpenID Connect login and token validation |
| `test_17_notifications.py` | Bucket notifications to a webhook |
| `test_18_lifecycle.py` | Lifecycle rules, expiry, transition to a remote tier, restore |
| `test_19_replication.py` | Bucket replication to the second site |
| `test_20_select.py` | S3 Select over CSV and JSON |
| `test_21_quota.py` | Bucket quota |
| `test_22_console.py` | The web console: assets, login, and its API |
| `test_23_admin.py` | Administration through `mc admin`: configuration, heal, trace, export |
| `test_24_client_tools.py` | The `mc` client: copy, mirror, find, share |
| `test_25_compatibility.py` | Compatibility with upstream deployments: legacy variables, routes, headers, metric names; compression |
| `test_26_ftp_sftp.py` | FTP and SFTP access |
| `test_27_security.py` | Regression tests for fixed vulnerabilities, and checks for known open weaknesses |
| `test_28_upgrade.py` | OneBucket on drives written by upstream MinIO: objects, versions, locks, encryption, bucket settings, users and policies |
| `test_29_tls.py` | HTTPS, TLS protocol versions, SSE-C, certificate-based temporary credentials |
| `test_90_resilience.py` | A cluster node is stopped and started again: reads, writes and healing |

The report lists what the suite does **not** cover (for example site replication, pool decommission, TLS between cluster nodes, the Helm chart, long-running and large-scale operation). A pass says nothing about those.

## How a run proceeds

1. **Build.** The OneBucket image (unless `--image` is given), the runner image and the benchmark image.
2. **Start.** The identity providers first, then every OneBucket server; the run waits until all of them report healthy.
3. **Upgrade.** Upstream MinIO is built and started, filled with data by `tests/lib/upgrade_seed.py`, and stopped; OneBucket is started on its drives. If this cannot be prepared, the upgrade tests fail.
4. **Functional tests.** Everything except the resilience tests.
5. **Resilience.** Data is written; `node4` is stopped; reads, writes and administration are tested with three nodes; `node4` is started; healing and data integrity are checked.
6. **Benchmark.** PUT, GET, STAT, LIST and DELETE per object size, plus a mixed workload, against the cluster through the load balancer.
7. **Report.** `report/generate.py` merges the raw results in `reports/raw/` into `reports/REPORT.md`.
8. **Stop.** The environment and its data are removed, unless `--keep` is given. If anything failed, the service logs are saved to `reports/raw/services.log` first.

## The report

`reports/REPORT.md` contains:

- the verdict, the version and commit tested, and the host;
- totals, and results for each area;
- every failure with its error;
- known issues: checks for weaknesses that are known and not fixed yet, which are reported without failing the run;
- the environment that was tested;
- benchmark throughput and latency (average, p50, p90, p99, maximum, and time to first byte for GET);
- the S3 and STS operations that were exercised;
- what is not covered;
- every test with its result and duration.

About the benchmark numbers: the load generator and all servers share one machine and its disks. The numbers are useful to compare two runs on the same machine, for example before and after a change. They are not the capacity of a production deployment.

## Published reports

The report of each release is committed under [`releases/`](releases/README.md). It is produced against the published image:

```sh
./run.sh --image onebusinessai/onebucket:X.Y.Z --publish X.Y.Z
```

## Working on the tests

Keep the environment up and rerun what you are working on:

```sh
./run.sh --keep --skip-bench --only "tagging"
docker compose --profile tools run --rm runner pytest test_11_tagging.py -x
docker compose --profile tools run --rm runner pytest -k "presigned and expires"
./run.sh --down
```

The `tests/` directory is mounted into the runner, so edits take effect without rebuilding.

Conventions:

- Each test file sets `AREA`, the heading it is reported under.
- The first line of a test's docstring is the text shown in the report. Write it as a statement of what must be true.
- Use the fixtures in `tests/conftest.py`: `s3` (root client for the cluster), `bucket`, `versioned_bucket`, `locked_bucket`, `s3_site2`, `site2_bucket`, `iam_user`, `iam_policy`. Buckets and users they create are removed after the test.
- Use `lib.util.expect_error` for calls that must fail, and `lib.util.wait_for` for anything asynchronous (replication, lifecycle, notifications). Do not use fixed sleeps for those.
- A check for a weakness that is known and not fixed yet is marked `@pytest.mark.known_issue("reason")`. It is reported under "Known issues" and does not fail the run; when the fix lands, the test passes and the marker should be removed.
- When a feature is not covered, say so in `NOT_COVERED` in `report/generate.py` rather than leaving it out silently.

To test a deployment other than the compose environment, override the addresses in `tests/lib/env.py` with the `RT_*` environment variables. Tests that need the second site, the identity providers or the webhook will fail without them.

## Licence

The suite is part of OneBucket and is licensed under the GNU AGPL v3.0, like the rest of the repository.
