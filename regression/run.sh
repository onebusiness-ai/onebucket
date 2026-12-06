#!/usr/bin/env bash
# Run the OneBucket regression suite and write reports/REPORT.md.
#
#   ./run.sh                      build OneBucket from this source tree and test it
#   ./run.sh --image NAME         test an existing image (pulled if it is not local)
#   ./run.sh --skip-bench         leave the benchmark out
#   ./run.sh --quick              short benchmark (5 s per workload, two object sizes)
#   ./run.sh --skip-resilience    leave out the phase that stops a cluster node
#   ./run.sh --skip-upgrade       leave out the upgrade from upstream MinIO data
#   ./run.sh --only EXPR          run only tests matching a pytest -k expression
#   ./run.sh --publish VERSION    also save the report as releases/VERSION.md (for a release)
#   ./run.sh --keep               leave the environment running afterwards
#   ./run.sh --down               stop the environment and delete its data, then exit
#
# The exit status is 0 only when every test passed.
set -uo pipefail
cd "$(dirname "$0")"

IMAGE="" SKIP_BENCH=0 QUICK=0 SKIP_RES=0 KEEP=0 ONLY="" PUBLISH="" SKIP_UPG=0
while [ $# -gt 0 ]; do
  case "$1" in
    --image) IMAGE="$2"; shift ;;
    --skip-bench) SKIP_BENCH=1 ;;
    --quick) QUICK=1 ;;
    --skip-resilience) SKIP_RES=1 ;;
    --skip-upgrade) SKIP_UPG=1 ;;
    --only) ONLY="$2"; shift ;;
    --publish) PUBLISH="$2"; shift ;;
    --keep) KEEP=1 ;;
    --down) docker compose --profile tools --profile upgrade down -v --remove-orphans; exit 0 ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

step() { printf '\n=== %s ===\n' "$*"; }
dc() { docker compose "$@"; }
runner() { dc --profile tools run --rm -T "$@"; }

if [ -n "$IMAGE" ]; then
  export ONEBUCKET_IMAGE="$IMAGE"
  docker image inspect "$IMAGE" >/dev/null 2>&1 || docker pull "$IMAGE" || exit 1
fi
export REGRESSION_GIT_COMMIT="$(git rev-parse HEAD 2>/dev/null || true)"
export REGRESSION_GIT_BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
export REGRESSION_HOST="$(uname -sm), $(docker info --format '{{.NCPU}} CPUs, {{.MemTotal}}' 2>/dev/null | awk -F', ' '{printf "%s, %.0f GiB memory for Docker", $1, $2/1073741824}'), Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null)"

dc --profile tools --profile upgrade down -v --remove-orphans >/dev/null 2>&1
rm -rf reports/raw reports/REPORT.md
mkdir -p reports/raw

step "Building images"
if [ -z "$IMAGE" ]; then
  # Stamp the development build with the version and commit of this source tree.
  SEMVER="$(cat ../VERSION 2>/dev/null || echo 0.0.0-dev)"
  STAMP="$(TZ=UTC git log -1 --date=format-local:%Y-%m-%dT%H:%M:%SZ --format=%cd 2>/dev/null || date -u +%Y-%m-%dT%H:%M:%SZ)"
  PKG=github.com/minio/minio/cmd
  export REGRESSION_SEMVER="$SEMVER" ONEBUCKET_BUILD_VERSION="$SEMVER"
  export ONEBUCKET_BUILD_LDFLAGS="-s -w -X $PKG.Version=$STAMP -X $PKG.ReleaseTag=DEVELOPMENT.$(echo "$STAMP" | tr : -) -X $PKG.SemVer=$SEMVER -X $PKG.CommitID=${REGRESSION_GIT_COMMIT:-unknown} -X $PKG.ShortCommitID=$(echo "${REGRESSION_GIT_COMMIT:-unknown}" | cut -c1-12)"
  dc build node1 || exit 1
fi
dc build webhook || exit 1
if [ "$SKIP_BENCH" = 0 ]; then
  dc --profile tools build bench || exit 1
fi

step "Starting the environment"
dc up -d webhook keygen openldap dex || exit 1
runner runner python -m lib.wait deps || { dc logs --tail 40; exit 1; }
dc up -d || exit 1
runner runner python -m lib.wait servers || { dc logs --tail 60; exit 1; }

# Upgrade: let upstream MinIO write a deployment, then start OneBucket on it.
UPGRADE_OK=1
if [ "$SKIP_UPG" = 1 ] || { [ -n "$ONLY" ] && [ "${ONLY#*upgrade}" = "$ONLY" ]; }; then
  UPGRADE_OK=0
else
  step "Upgrade: building the last upstream MinIO release from source"
  if dc --profile upgrade build legacy; then
    step "Upgrade: writing data with upstream MinIO"
    dc --profile upgrade up -d legacy \
      && runner runner python -m lib.wait legacy \
      && runner runner python -m lib.upgrade_seed || UPGRADE_OK=0
    dc --profile upgrade stop legacy >/dev/null 2>&1
    dc --profile upgrade rm -f legacy >/dev/null 2>&1
    if [ "$UPGRADE_OK" = 1 ]; then
      step "Upgrade: starting OneBucket on that data"
      dc --profile upgrade up -d ob-upgrade && runner runner python -m lib.wait upgrade || UPGRADE_OK=0
    fi
  else
    UPGRADE_OK=0
  fi
  if [ "$UPGRADE_OK" = 0 ]; then
    # Without the manifest the upgrade tests fail rather than skip: asked for, not delivered.
    echo '{"failed": "the upgrade environment could not be prepared; see the run output"}' > reports/raw/upgrade-failed.json
    dc --profile upgrade logs --tail 60 legacy ob-upgrade 2>/dev/null
  fi
fi

runner runner python -m lib.collect_env || exit 1

PYTEST_ARGS=()
[ -n "$ONLY" ] && PYTEST_ARGS=(-k "$ONLY")

step "Functional tests"
runner -e REGRESSION_PHASE=functional runner pytest -m "not prepare and not degraded and not healed" ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"}

if [ "$SKIP_RES" = 0 ] && [ -z "$ONLY" ]; then
  step "Resilience: writing data with all nodes up"
  runner -e REGRESSION_PHASE=prepare runner pytest -m prepare
  step "Resilience: stopping node4"
  dc stop node4
  runner -e REGRESSION_PHASE=degraded runner pytest -m degraded
  step "Resilience: starting node4"
  dc start node4
  runner runner python -m lib.wait node4
  runner -e REGRESSION_PHASE=healed runner pytest -m healed
fi

if [ "$SKIP_BENCH" = 0 ] && [ -z "$ONLY" ]; then
  step "Benchmark"
  if [ "$QUICK" = 1 ]; then
    export BENCH_DURATION="${BENCH_DURATION:-5s}" BENCH_SIZES="${BENCH_SIZES:-4KiB,1MiB}"
  fi
  dc --profile tools run --rm -T bench || echo "benchmark failed"
fi

step "Report"
runner runner python /suite/report/generate.py
STATUS=$?

if [ "$STATUS" != 0 ]; then
  dc logs --no-color > reports/raw/services.log 2>&1
  echo "service logs saved to reports/raw/services.log"
fi
if [ "$KEEP" = 0 ]; then
  dc --profile tools --profile upgrade down -v --remove-orphans >/dev/null 2>&1
else
  echo "environment left running; stop it with ./run.sh --down"
fi
if [ -n "$PUBLISH" ]; then
  if [ -n "$ONLY" ] || [ "$SKIP_BENCH" = 1 ] || [ "$SKIP_RES" = 1 ] || [ "$SKIP_UPG" = 1 ] || [ "$QUICK" = 1 ]; then
    echo "not publishing: a published report must come from a complete run" >&2
  else
    mkdir -p releases && cp reports/REPORT.md "releases/$PUBLISH.md" && echo "Published: $(pwd)/releases/$PUBLISH.md"
  fi
fi
echo
echo "Report: $(pwd)/reports/REPORT.md"
exit $STATUS
