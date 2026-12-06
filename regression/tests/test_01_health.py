import requests

from lib import env
from lib.clients import mc

AREA = "Health, server information and metrics"


def test_liveness_endpoint():
    """Liveness endpoint answers on every node"""
    for node in env.CLUSTER_NODES:
        assert requests.get(node + "/minio/health/live", timeout=10).status_code == 200


def test_readiness_endpoint():
    """Readiness endpoint answers"""
    assert requests.get(env.CLUSTER + "/minio/health/ready", timeout=10).status_code == 200


def test_cluster_write_quorum_endpoint():
    """Cluster health endpoint reports write quorum"""
    r = requests.get(env.CLUSTER + "/minio/health/cluster", timeout=10)
    assert r.status_code == 200
    assert r.headers.get("X-Minio-Write-Quorum")


def test_cluster_read_quorum_endpoint():
    """Cluster read-health endpoint reports read quorum"""
    assert requests.get(env.CLUSTER + "/minio/health/cluster/read", timeout=10).status_code == 200


def test_admin_info_reports_all_nodes_and_drives():
    """Admin info shows 4 nodes and 8 drives online"""
    info = mc("admin", "info", "cluster")[0]["info"]
    assert info["mode"] == "online"
    servers = info["servers"]
    assert len(servers) == 4
    assert all(s["state"] == "online" for s in servers)
    drives = [d for s in servers for d in s.get("drives", [])]
    assert len(drives) == 8
    assert all(d.get("state") == "ok" for d in drives)


def test_version_is_reported():
    """Every node reports the same server version"""
    servers = mc("admin", "info", "cluster")[0]["info"]["servers"]
    versions = {s["version"] for s in servers}
    assert len(versions) == 1 and versions.pop()


def test_erasure_coding_backend():
    """Backend is erasure coded with parity configured"""
    backend = mc("admin", "info", "cluster")[0]["info"]["backend"]
    assert backend["backendType"] == "Erasure"
    assert backend["standardSCParity"] >= 2


def test_prometheus_cluster_metrics():
    """Prometheus cluster metrics (v2) are served with minio_ metric names"""
    r = requests.get(env.CLUSTER + "/minio/v2/metrics/cluster", timeout=30)
    assert r.status_code == 200
    assert "minio_cluster_capacity_raw_total_bytes" in r.text
    assert "minio_cluster_nodes_online_total" in r.text


def test_prometheus_node_and_bucket_metrics():
    """Prometheus node and bucket metrics (v2) are served"""
    assert requests.get(env.CLUSTER + "/minio/v2/metrics/node", timeout=30).status_code == 200
    assert requests.get(env.CLUSTER + "/minio/v2/metrics/bucket", timeout=30).status_code == 200


def test_prometheus_v3_metrics():
    """Prometheus v3 metrics are served"""
    r = requests.get(env.CLUSTER + "/minio/metrics/v3/api/requests", timeout=30)
    assert r.status_code == 200
    assert "minio_api_requests" in r.text


def test_unauthenticated_request_gets_xml_error():
    """An unauthenticated S3 request is refused with an XML AccessDenied error"""
    r = requests.get(env.CLUSTER + "/", timeout=10)
    assert r.status_code == 403
    assert "<Code>AccessDenied</Code>" in r.text


def test_request_id_headers():
    """Responses carry request-id headers"""
    r = requests.get(env.CLUSTER + "/", timeout=10)
    assert r.headers.get("x-amz-request-id")
    assert r.headers.get("x-amz-id-2")
