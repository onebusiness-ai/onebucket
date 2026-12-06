#!/usr/bin/env python3
"""Build reports/REPORT.md from the raw results written by the test and benchmark phases."""
import glob
import json
import os
import sys
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "reports", "raw")
OUT = os.path.join(ROOT, "reports", "REPORT.md")

PHASES = OrderedDict([
    ("functional", "Functional"),
    ("prepare", "Resilience: before the outage"),
    ("degraded", "Resilience: one node stopped"),
    ("healed", "Resilience: after the node returned"),
])

LABEL = {"passed": "pass", "failed": "FAIL", "error": "ERROR", "skipped": "skipped",
         "known_issue": "known issue", "fixed": "pass (was a known issue)"}

# What the suite does not exercise. Keep this list honest: it is printed in every report.
NOT_COVERED = [
    ("Site replication (multi-site IAM and bucket sync)", "Needs two or more full deployments joined as sites; only bucket replication is tested."),
    ("Server pools: expansion, decommission and rebalance", "Needs a second pool added to a running cluster."),
    ("Batch jobs (batch replicate, expire, key rotation)", "Not automated yet."),
    ("External KMS (MinIO KES, Vault)", "Encryption is tested with a static key in the server configuration."),
    ("TLS between cluster nodes; certificate rotation; KMS over mutual TLS", "TLS is tested on a single-node server. The 4-node cluster talks plain HTTP."),
    ("Notification targets other than webhook", "Kafka, NATS, AMQP, MQTT, Redis, PostgreSQL, MySQL, Elasticsearch and NSQ targets are not started."),
    ("Audit log targets and server log shipping", "Not automated yet."),
    ("Console in a browser", "The console is tested through its HTTP API and static assets; pages are not driven in a browser."),
    ("Helm chart and Kubernetes deployment", "Outside docker compose."),
    ("Inter-node path traversal (CVE-2026-42600)", "Needs a request forged with the cluster's root token; covered by Go unit tests in cmd/."),
    ("Upgrades of multi-node or multi-pool deployments, and from releases older than the last upstream one", "The upgrade test uses one node with four drives written by the last open-source MinIO release."),
    ("Long-running operation (days), and large scale (millions of objects, terabytes)", "A run lasts minutes on one machine."),
    ("Drive replacement and full-drive healing; more than one node down", "Only a stopped-and-restarted node is tested."),
    ("Long-running lifecycle rules (day-based expiry and transition)", "Only rules that are due immediately can elapse during a run."),
]


def load(name):
    path = os.path.join(RAW, name)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def esc(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def table(header, rows, align=None):
    align = align or ["---"] * len(header)
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(align) + " |"]
    out += ["| " + " | ".join(esc(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def fmt_duration(seconds):
    seconds = int(round(seconds))
    return "%dm %02ds" % divmod(seconds, 60) if seconds >= 60 else "%ds" % seconds


def num(x, digits=1):
    if x is None:
        return "-"
    if isinstance(x, float) and digits:
        return ("{:,.%df}" % digits).format(x)
    return "{:,}".format(int(x))


def main():
    env = load("env.json") or {}
    bench = load("bench.json")
    phases, tests, api_ops = [], [], set()
    for key in PHASES:
        doc = load("results-%s.json" % key)
        if not doc:
            continue
        phases.append((key, doc))
        api_ops.update(doc.get("api_operations", []))
        for t in doc["tests"]:
            tests.append(dict(t, phase=key))

    count = lambda *outcomes: sum(1 for t in tests if t["outcome"] in outcomes)
    passed, failed, errors = count("passed", "fixed"), count("failed"), count("error")
    skipped, known = count("skipped"), count("known_issue")
    total = len(tests)
    wall = sum(doc["finished"] - doc["started"] for _, doc in phases)
    bench_errors = sum(r.get("errors", 0) for r in (bench or {}).get("results", []))
    ok = total > 0 and failed == 0 and errors == 0

    cluster = env.get("servers", {}).get("cluster", {})
    L = []
    add = L.append
    add("# OneBucket regression report")
    add("")
    if not total:
        verdict = "**No test results were found.**"
    elif ok:
        verdict = "**PASSED.** All %d tests that ran passed%s." % (
            passed, "" if not known else "; %d known issue%s remain%s open" % (known, "" if known == 1 else "s", "s" if known == 1 else ""))
    else:
        verdict = "**FAILED.** %d of %d tests failed%s." % (failed + errors, total, "" if not errors else " (%d of them could not run)" % errors)
    add(verdict)
    add("")
    add(table(["", ""], [
        ["OneBucket version", "%s%s (commit `%s`)" % ((env.get("semver") + ", build ") if env.get("semver") else "",
                                                      cluster.get("version", "?"), str(cluster.get("commit", "?"))[:12])],
        ["Image under test", "`%s`" % env.get("image", "?")],
        ["Source", "branch `%s`, commit `%s`" % (env.get("git_branch") or "?", (env.get("git_commit") or "?")[:12])],
        ["Generated", env.get("generated", "?")],
        ["Host", env.get("host") or "?"],
        ["Test time", fmt_duration(wall)],
    ]))
    add("")

    add("## Summary")
    add("")
    add(table(["Tests", "Passed", "Failed", "Could not run", "Known issues", "Skipped"],
              [[total, passed, failed, errors, known, skipped]], ["---:"] * 6))
    add("")
    if bench:
        add("The benchmark ran %d workloads with %d failed operations. See [Benchmark](#benchmark)." % (
            len(bench.get("results", [])), bench_errors))
        add("")
    else:
        add("The benchmark was not run.")
        add("")

    # Results by area
    areas = OrderedDict()
    for t in tests:
        areas.setdefault(t["area"], []).append(t)
    add("## Results by area")
    add("")
    rows = []
    for area, ts in areas.items():
        c = lambda *o: sum(1 for t in ts if t["outcome"] in o)
        bad = c("failed", "error")
        status = "FAIL" if bad else ("pass, with known issues" if c("known_issue") else "pass")
        rows.append([area, len(ts), c("passed", "fixed"), bad, c("known_issue"), c("skipped"), status])
    add(table(["Area", "Tests", "Passed", "Failed", "Known issues", "Skipped", "Result"], rows,
              ["---", "---:", "---:", "---:", "---:", "---:", "---"]))
    add("")

    bad = [t for t in tests if t["outcome"] in ("failed", "error")]
    if bad:
        add("## Failures")
        add("")
        for t in bad:
            add("### %s: %s" % (t["area"], t["title"]))
            add("")
            add("`%s` (%s phase)" % (t["nodeid"], t["phase"]))
            add("")
            add("```text")
            add(t.get("message", "").strip() or "(no message)")
            add("```")
            add("")

    known_tests = [t for t in tests if t["outcome"] == "known_issue"]
    if known_tests:
        add("## Known issues")
        add("")
        add("These tests check for weaknesses that are known and not fixed yet. They are reported here and do not fail the run. "
            "When one is fixed, its test passes and it leaves this list.")
        add("")
        rows = []
        for t in known_tests:
            row = [t["area"], t["title"], t.get("known_issue") or t.get("message", "")]
            if row not in rows:
                rows.append(row)
        add(table(["Area", "Check", "What is wrong"], rows))
        add("")
    fixed = [t for t in tests if t["outcome"] == "fixed"]
    if fixed:
        add("These checks are marked as known issues but passed in this run; the marker can be removed: " +
            ", ".join("`%s`" % t["nodeid"] for t in fixed) + ".")
        add("")
    skipped_tests = [t for t in tests if t["outcome"] == "skipped"]
    if skipped_tests:
        add("## Skipped")
        add("")
        add(table(["Area", "Check", "Reason"], [[t["area"], t["title"], t.get("message", "")] for t in skipped_tests]))
        add("")

    # Environment
    add("## Environment")
    add("")
    add("All services run in one docker compose project on one host. Every credential is a throwaway value.")
    add("")
    roles = {"cluster": "Main target: distributed cluster behind an nginx load balancer",
             "site2": "Second site: replication and tiering target, FTP/SFTP, started with the legacy `minio server` command and `MINIO_*` variables",
             "ldap": "Server using OpenLDAP for identity", "oidc": "Server using an OpenID Connect provider (Dex) for identity",
             "tls": "Server with TLS and certificate-based credentials",
             "upgrade": "OneBucket started on drives written by upstream MinIO %s" % (env.get("upstream_version") or "(last open-source release)")}
    rows = []
    for name, role in roles.items():
        s = env.get("servers", {}).get(name)
        if s:
            rows.append([name, role, "%d node%s, %d drive%s" % (s["nodes"], "" if s["nodes"] == 1 else "s", s["drives"], "" if s["drives"] == 1 else "s"),
                         s["backend"] + ("" if s.get("parity") is None else ", parity %s" % s["parity"]), s["version"]])
    if rows:
        add(table(["Deployment", "Role", "Size", "Backend", "Version"], rows))
        add("")
    add("Supporting services: nginx (load balancer), OpenLDAP, Dex (OpenID Connect), a webhook receiver for bucket notifications, a private certificate authority, and the last open-source MinIO release built from source (it writes the data for the upgrade tests, then stops).")
    add("")

    # Benchmark
    add("## Benchmark")
    add("")
    if not bench:
        add("Not run. Start it with `./run.sh` (without `--skip-bench`).")
        add("")
    else:
        add("Load generator: the suite's own `bench` tool (`regression/bench`), %d concurrent workers, %s per workload, "
            "against `%s`. Payloads are random bytes. Client and servers share one host (%s client CPUs visible), so these numbers "
            "show relative changes between runs on the same machine; they are not the capacity of a production deployment."
            % (bench["concurrency"], bench["duration_per_workload"], bench["endpoint"], bench.get("client_cpus", "?")))
        add("")
        single = [r for r in bench["results"] if r["workload"] == "single"]
        sizes = []
        for r in single:
            if r["size_label"] not in sizes:
                sizes.append(r["size_label"])
        add("### Throughput")
        add("")
        rows = []
        for size in sizes:
            for r in [x for x in single if x["size_label"] == size]:
                rows.append([size, r["operation"], num(r["ops_per_sec"]), num(r["mib_per_sec"]) if r["bytes"] else "-",
                             num(r["ops"], 0), num(r["errors"], 0), r.get("note", "")])
        add(table(["Object size", "Operation", "Operations/s", "MiB/s", "Operations", "Errors", "Note"], rows,
                  ["---", "---", "---:", "---:", "---:", "---:", "---"]))
        add("")
        add("### Latency")
        add("")
        add("Time to complete one operation, in milliseconds. For GET, time to first byte is shown as well.")
        add("")
        rows = []
        for size in sizes:
            for r in [x for x in single if x["size_label"] == size]:
                lat, ttfb = r["latency"], r.get("ttfb") or {}
                rows.append([size, r["operation"], num(lat["avg_ms"], 2), num(lat["p50_ms"], 2), num(lat["p90_ms"], 2), num(lat["p99_ms"], 2),
                             num(lat["max_ms"], 2), num(ttfb.get("p50_ms"), 2) if ttfb else "-", num(ttfb.get("p99_ms"), 2) if ttfb else "-"])
        add(table(["Object size", "Operation", "Average", "p50", "p90", "p99", "Max", "First byte p50", "First byte p99"], rows,
                  ["---", "---"] + ["---:"] * 7))
        add("")
        mixed = [r for r in bench["results"] if r["workload"] == "mixed"]
        if mixed:
            total_row = [r for r in mixed if r["operation"] == "ALL"]
            add("### Mixed workload")
            add("")
            if total_row:
                t = total_row[0]
                add("%s objects, %s: **%s operations/s** in total, %s errors." % (t["size_label"], t.get("note", ""), num(t["ops_per_sec"]), num(t["errors"], 0)))
                add("")
            rows = [[r["operation"], num(r["ops_per_sec"]), num(r["ops"], 0), num(r["latency"]["avg_ms"], 2), num(r["latency"]["p50_ms"], 2),
                     num(r["latency"]["p90_ms"], 2), num(r["latency"]["p99_ms"], 2)] for r in mixed if r["operation"] != "ALL"]
            add(table(["Operation", "Operations/s", "Operations", "Average ms", "p50 ms", "p90 ms", "p99 ms"], rows, ["---"] + ["---:"] * 6))
            add("")
        errs = [r for r in bench["results"] if r.get("first_error")]
        if errs:
            add("### Benchmark errors")
            add("")
            add(table(["Object size", "Operation", "Errors", "First error"], [[r["size_label"], r["operation"], r["errors"], r["first_error"]] for r in errs]))
            add("")

    # API coverage
    add("## API operations exercised")
    add("")
    by_service = OrderedDict()
    for op in sorted(api_ops):
        service, name = op.split(":", 1)
        by_service.setdefault(service, []).append(name)
    for service, names in by_service.items():
        add("**%s** (%d operations through the AWS SDK): %s" % (service.upper(), len(names), ", ".join("`%s`" % n for n in names)))
        add("")
    add("Beyond the SDK, the tests call the server directly over HTTP (health, metrics, presigned URLs, POST uploads, LDAP and "
        "OpenID Connect STS, the console API, forged requests for the security checks), through the `mc` client (administration, "
        "replication, tiering, quota, identity), and over FTP and SFTP.")
    add("")

    add("## Not covered")
    add("")
    add("The suite does not exercise the following. A pass above says nothing about them.")
    add("")
    add(table(["Area", "Why"], NOT_COVERED))
    add("")

    # Every test
    add("## All tests")
    add("")
    for area, ts in areas.items():
        c = sum(1 for t in ts if t["outcome"] in ("passed", "fixed"))
        add("<details><summary><b>%s</b>: %d of %d passed</summary>" % (area, c, len(ts)))
        add("")
        add(table(["Check", "Result", "Time"], [[t["title"] + (" `%s`" % t["nodeid"].split("[", 1)[1].rstrip("]") if "[" in t["nodeid"] else ""),
                                                 LABEL.get(t["outcome"], t["outcome"]), "%.1fs" % t["duration"]] for t in ts], ["---", "---", "---:"]))
        add("")
        add("</details>")
        add("")

    add("## How to reproduce")
    add("")
    add("```sh")
    add("git clone https://github.com/onebusiness-ai/onebucket.git")
    add("cd onebucket/regression")
    add("./run.sh                                          # build from this source tree and test it")
    add("./run.sh --image onebusinessai/onebucket:latest   # test a published image instead")
    add("```")
    add("")
    add("See `regression/README.md` for the options and for how to add tests.")
    add("")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write("\n".join(L))
    print("report written to reports/REPORT.md: %d tests, %d passed, %d failed, %d errors, %d known issues, %d skipped"
          % (total, passed, failed, errors, known, skipped))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
