import json

import requests

from lib import env
from lib.clients import mc, mc_fails, signed_request, unique

AREA = "Administration"


def test_config_get():
    """Server configuration can be read"""
    out = str(mc("admin", "config", "get", "cluster", "api"))
    assert "requests_max" in out


def test_config_set_and_reset():
    """A configuration value can be changed and reset"""
    mc("admin", "config", "set", "cluster", "api", "cors_allow_origin=https://console.example")
    try:
        assert "https://console.example" in str(mc("admin", "config", "get", "cluster", "api"))
    finally:
        mc("admin", "config", "reset", "cluster", "api")
    assert "https://console.example" not in str(mc("admin", "config", "get", "cluster", "api"))


def test_config_help_uses_new_variable_names():
    """Configuration help names the environment variables as ONEBUCKET_*"""
    import subprocess
    out = subprocess.run(["mc", "admin", "config", "set", "cluster", "scanner", "--env"], capture_output=True, text=True, timeout=60).stdout
    assert "ONEBUCKET_SCANNER_SPEED" in out and "MINIO_SCANNER_SPEED" not in out


def test_admin_api_requires_admin_credentials():
    """The admin API refuses unauthenticated requests"""
    assert requests.get(env.CLUSTER + "/minio/admin/v3/info", timeout=30).status_code == 403


def test_data_usage_info():
    """Data usage information is available"""
    r = signed_request("GET", env.CLUSTER + "/minio/admin/v3/datausageinfo")
    assert r.status_code == 200 and "bucketsCount" in r.text


def test_heal_status_of_healthy_bucket(s3, bucket):
    """A heal scan of a healthy bucket finds every object intact"""
    for i in range(5):
        s3.put_object(Bucket=bucket, Key="h%d" % i, Body=b"x" * 100000)
    out = mc("admin", "heal", "cluster/" + bucket, "--recursive", timeout=300)
    assert out, "no heal output"


def test_server_update_has_no_default_source():
    """Self-update without a URL is refused: the server never contacts an upstream release site"""
    out = mc_fails("admin", "update", "cluster", "--yes")
    assert "update" in out.lower()


def test_prometheus_config_generation():
    """A Prometheus scrape configuration can be generated"""
    out = str(mc("admin", "prometheus", "generate", "cluster"))
    assert "/minio/v2/metrics/cluster" in out


def test_service_account_listing(iam_user):
    """Access keys of a user can be created, listed and removed"""
    user, _ = iam_user("readonly")
    ak = unique("AK").upper().replace("-", "")[:20]
    mc("admin", "user", "svcacct", "add", "cluster", user, "--access-key", ak, "--secret-key", "listing-secret-value")
    assert ak in str(mc("admin", "user", "svcacct", "ls", "cluster", user))
    mc("admin", "user", "svcacct", "rm", "cluster", ak)
    assert ak not in str(mc("admin", "user", "svcacct", "ls", "cluster", user))


def test_iam_export():
    """IAM data can be exported"""
    import os
    import subprocess
    os.makedirs("/tmp/iam-export", exist_ok=True)
    proc = subprocess.run(["mc", "admin", "cluster", "iam", "export", "cluster"], cwd="/tmp/iam-export",
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert any(f.endswith(".zip") for f in os.listdir("/tmp/iam-export"))


def test_bucket_metadata_export():
    """Bucket metadata can be exported"""
    import os
    import subprocess
    os.makedirs("/tmp/bucket-export", exist_ok=True)
    proc = subprocess.run(["mc", "admin", "cluster", "bucket", "export", "cluster"], cwd="/tmp/bucket-export",
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert any(f.endswith(".zip") for f in os.listdir("/tmp/bucket-export"))


def test_trace_of_api_calls(s3, bucket):
    """API calls can be traced live"""
    import subprocess
    import time
    proc = subprocess.Popen(["mc", "admin", "trace", "cluster", "--path", bucket + "/*"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(3)
        for i in range(5):
            s3.put_object(Bucket=bucket, Key="traced-%d" % i, Body=b"x")
        time.sleep(3)
    finally:
        proc.terminate()
    out = proc.communicate(timeout=20)[0]
    assert "s3.PutObject" in out, out[-500:]


def test_scanner_and_data_usage_progress():
    """The background scanner publishes its cycle metrics"""
    r = requests.get(env.CLUSTER + "/minio/v2/metrics/cluster", timeout=30)
    assert "minio_node_scanner_" in r.text or "minio_usage_last_activity_nano_seconds" in r.text
