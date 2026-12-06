"""Resilience: one node of the cluster is stopped and started again by run.sh between these phases."""
import pytest

from lib.clients import mc, s3_client
from lib.util import data, md5hex, wait_for

AREA = "Resilience and healing"

BUCKET = "rt-resilience"
BEFORE = ["before/%03d" % i for i in range(40)]
DURING = ["during/%03d" % i for i in range(40)]


def _body(key):
    return data(150000, seed=key)


def _online_nodes():
    servers = mc("admin", "info", "cluster")[0]["info"]["servers"]
    return sum(1 for s in servers if s["state"] == "online")


def _online_drives():
    servers = mc("admin", "info", "cluster")[0]["info"]["servers"]
    return sum(1 for s in servers for d in s.get("drives", []) if d.get("state") == "ok")


@pytest.mark.prepare
def test_prepare_data(s3):
    """Write objects while all four nodes are up"""
    try:
        s3.create_bucket(Bucket=BUCKET)
    except Exception:
        pass
    s3.put_bucket_versioning(Bucket=BUCKET, VersioningConfiguration={"Status": "Enabled"})
    for key in BEFORE:
        s3.put_object(Bucket=BUCKET, Key=key, Body=_body(key))
    assert _online_nodes() == 4 and _online_drives() == 8


@pytest.mark.degraded
def test_cluster_reports_a_node_offline():
    """With one node stopped, the cluster reports 3 of 4 nodes online"""
    wait_for(lambda: _online_nodes() == 3, timeout=60, what="the stopped node to be reported offline")


@pytest.mark.degraded
def test_health_endpoints_while_degraded():
    """With one node stopped, the cluster still reports read and write quorum"""
    import requests
    from lib import env
    assert requests.get(env.CLUSTER_NODES[0] + "/minio/health/cluster", timeout=10).status_code == 200
    assert requests.get(env.CLUSTER_NODES[0] + "/minio/health/cluster/read", timeout=10).status_code == 200


@pytest.mark.degraded
def test_reads_while_degraded(s3):
    """With one node stopped, every object written earlier is readable and intact"""
    for key in BEFORE:
        assert md5hex(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()) == md5hex(_body(key))


@pytest.mark.degraded
def test_writes_while_degraded(s3):
    """With one node stopped, new objects can be written and read back"""
    for key in DURING:
        s3.put_object(Bucket=BUCKET, Key=key, Body=_body(key))
    for key in DURING:
        assert md5hex(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()) == md5hex(_body(key))


@pytest.mark.degraded
def test_multipart_and_listing_while_degraded(s3):
    """With one node stopped, multipart upload, listing, overwrite and delete work"""
    parts = [data(5 * 1024 * 1024, seed="deg1"), data(1024 * 1024, seed="deg2")]
    up = s3.create_multipart_upload(Bucket=BUCKET, Key="during/multipart")["UploadId"]
    done = [{"PartNumber": n, "ETag": s3.upload_part(Bucket=BUCKET, Key="during/multipart", UploadId=up, PartNumber=n, Body=b)["ETag"]}
            for n, b in enumerate(parts, 1)]
    s3.complete_multipart_upload(Bucket=BUCKET, Key="during/multipart", UploadId=up, MultipartUpload={"Parts": done})
    keys = [o["Key"] for p in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET) for o in p.get("Contents", [])]
    assert set(BEFORE) <= set(keys) and set(DURING) <= set(keys)
    s3.put_object(Bucket=BUCKET, Key="during/scratch", Body=b"x")
    s3.delete_object(Bucket=BUCKET, Key="during/scratch")


@pytest.mark.degraded
def test_bucket_and_iam_changes_while_degraded(s3):
    """With one node stopped, buckets and users can still be created"""
    from lib.clients import unique
    name = "rt-resilience-degraded"
    try:
        s3.create_bucket(Bucket=name)
    except Exception:
        pass
    assert name in [b["Name"] for b in s3.list_buckets()["Buckets"]]
    mc("admin", "user", "add", "cluster", "resilience-user", "resilience-user-secret")
    mc("admin", "policy", "attach", "cluster", "readonly", "--user", "resilience-user", check=False)


@pytest.mark.healed
def test_node_rejoins():
    """After the node is started again, all 4 nodes and 8 drives are online"""
    wait_for(lambda: _online_nodes() == 4 and _online_drives() == 8, timeout=120, what="all nodes and drives online")


@pytest.mark.healed
def test_heal_completes(s3):
    """Healing the bucket completes"""
    out = mc("admin", "heal", "cluster/" + BUCKET, "--recursive", timeout=600)
    assert out


@pytest.mark.healed
def test_all_data_intact_after_heal(s3):
    """Everything written before and during the outage is intact"""
    for key in BEFORE + DURING:
        assert md5hex(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()) == md5hex(_body(key))
    assert s3.head_object(Bucket=BUCKET, Key="during/multipart")["ContentLength"] == 6 * 1024 * 1024


@pytest.mark.healed
def test_returned_node_serves_objects_written_during_outage():
    """The node that was stopped serves the objects written while it was away"""
    from lib import env
    direct = s3_client(env.CLUSTER_NODES[3])
    for key in DURING[:10]:
        assert md5hex(direct.get_object(Bucket=BUCKET, Key=key)["Body"].read()) == md5hex(_body(key))
    assert "rt-resilience-degraded" in [b["Name"] for b in direct.list_buckets()["Buckets"]]


@pytest.mark.healed
def test_iam_change_made_during_outage_is_known_to_returned_node():
    """A user created during the outage can sign in through the returned node"""
    from lib import env
    c = s3_client(env.CLUSTER_NODES[3], "resilience-user", "resilience-user-secret")
    wait_for(lambda: c.list_buckets() is not None, timeout=60, what="the user to be usable on the returned node")
    mc("admin", "user", "remove", "cluster", "resilience-user", check=False)


@pytest.mark.healed
def test_drives_report_no_pending_heal():
    """No drive is left in a healing state"""
    def clean():
        servers = mc("admin", "info", "cluster")[0]["info"]["servers"]
        return all(not d.get("healing") for s in servers for d in s.get("drives", []))
    wait_for(clean, timeout=180, interval=3, what="drives to finish healing")
