"""Shared fixtures, and the plugin that records results for the report."""
import json
import os
import time

import pytest

from lib import env
from lib.clients import API_OPERATIONS, mc, remove_bucket, s3_client, unique


def pytest_configure(config):
    for marker in ("prepare: resilience phase, run before a node is stopped",
                   "degraded: resilience phase, run while one node is stopped",
                   "healed: resilience phase, run after the node is back",
                   "known_issue(reason): a weakness that is known and not fixed yet"):
        config.addinivalue_line("markers", marker)


# --- fixtures ----------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def mc_aliases():
    mc("alias", "set", "cluster", env.CLUSTER, env.ROOT_USER, env.ROOT_PASSWORD)
    mc("alias", "set", "site2", env.SITE2, env.SITE2_USER, env.SITE2_PASSWORD)
    mc("alias", "set", "ldap", env.LDAP_SERVER, env.ROOT_USER, env.ROOT_PASSWORD)
    mc("alias", "set", "oidc", env.OIDC_SERVER, env.ROOT_USER, env.ROOT_PASSWORD)


@pytest.fixture(scope="session")
def s3():
    """Root client for the cluster, through the load balancer."""
    return s3_client()


@pytest.fixture(scope="session")
def s3_site2():
    return s3_client(env.SITE2, env.SITE2_USER, env.SITE2_PASSWORD)


@pytest.fixture
def bucket(s3):
    """A fresh bucket on the cluster, removed after the test."""
    name = unique("rt")
    s3.create_bucket(Bucket=name)
    yield name
    remove_bucket(s3, name)


@pytest.fixture
def versioned_bucket(s3):
    name = unique("rt-ver")
    s3.create_bucket(Bucket=name)
    s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
    yield name
    remove_bucket(s3, name)


@pytest.fixture
def locked_bucket(s3):
    name = unique("rt-lock")
    s3.create_bucket(Bucket=name, ObjectLockEnabledForBucket=True)
    yield name
    remove_bucket(s3, name)


@pytest.fixture
def site2_bucket(s3_site2):
    name = unique("rt-s2")
    s3_site2.create_bucket(Bucket=name)
    yield name
    remove_bucket(s3_site2, name)


@pytest.fixture
def iam_user(s3):
    """Create users on the cluster; returns a factory. Users are removed afterwards."""
    created = []

    def make(policy=None):
        name, secret = unique("user"), unique("secret") + "-pw"
        mc("admin", "user", "add", "cluster", name, secret)
        created.append(name)
        if policy:
            mc("admin", "policy", "attach", "cluster", policy, "--user", name)
        return name, secret

    yield make
    for name in created:
        mc("admin", "user", "remove", "cluster", name, check=False)


@pytest.fixture
def iam_policy():
    """Create policies on the cluster from a dict; removed afterwards."""
    created = []

    def make(document):
        name = unique("policy")
        path = "/tmp/%s.json" % name
        with open(path, "w") as f:
            json.dump(document, f)
        mc("admin", "policy", "create", "cluster", name, path)
        created.append(name)
        return name

    yield make
    for name in created:
        mc("admin", "policy", "remove", "cluster", name, check=False)


# --- result recording ----------------------------------------------------------

_META, _RESULTS, _START = {}, {}, time.time()


def pytest_collection_modifyitems(items):
    for item in items:
        doc = (item.function.__doc__ or "").strip().splitlines()
        title = doc[0].strip() if doc else item.name.replace("test_", "").replace("_", " ")
        known = item.get_closest_marker("known_issue")
        _META[item.nodeid] = {
            "area": getattr(item.module, "AREA", item.module.__name__),
            "title": title,
            "module": os.path.basename(str(item.fspath)),
            "known_issue": known.args[0] if known and known.args else None,
        }
        if known:
            item.add_marker(pytest.mark.xfail(reason=known.args[0] if known.args else "known issue", strict=False))


def _brief(report):
    """The failing line and the error lines of a failure, without the full traceback."""
    text = report.longreprtext
    lines = text.splitlines()
    keep = [l for l in lines if l.startswith("E ") or l.startswith(">")]
    where = [l for l in lines if l.strip() and not l.startswith(" ") and ".py:" in l]
    out = keep[-14:] + where[-1:]
    return "\n".join(l[:400] for l in out) if out else text[-1500:]


def pytest_runtest_logreport(report):
    rec = _RESULTS.setdefault(report.nodeid, {"outcome": None, "duration": 0.0, "message": ""})
    rec["duration"] += report.duration
    wasxfail = hasattr(report, "wasxfail")
    if report.when == "call":
        if wasxfail:
            rec["outcome"] = "known_issue" if report.skipped else "fixed"
            rec["message"] = report.wasxfail
        elif report.passed:
            rec["outcome"] = "passed"
        elif report.failed:
            rec["outcome"] = "failed"
            rec["message"] = _brief(report)
    elif report.when == "setup":
        if report.skipped:
            rec["outcome"] = "known_issue" if wasxfail else "skipped"
            rec["message"] = report.wasxfail if wasxfail else str(report.longrepr[-1] if isinstance(report.longrepr, tuple) else report.longrepr)
        elif report.failed:
            rec["outcome"] = "error"
            rec["message"] = _brief(report)
    elif report.when == "teardown" and report.failed and rec["outcome"] in (None, "passed"):
        rec["outcome"] = "error"
        rec["message"] = "teardown failed: " + str(report.longrepr)[-3000:]


def pytest_sessionfinish(session):
    os.makedirs(env.REPORTS, exist_ok=True)
    tests = []
    for nodeid, rec in _RESULTS.items():
        meta = _META.get(nodeid, {"area": "?", "title": nodeid, "module": "?", "known_issue": None})
        tests.append(dict(meta, nodeid=nodeid, **rec))
    doc = {"phase": env.PHASE, "started": _START, "finished": time.time(), "tests": tests,
           "api_operations": sorted(API_OPERATIONS)}
    with open(os.path.join(env.REPORTS, "results-%s.json" % env.PHASE), "w") as f:
        json.dump(doc, f, indent=1)
