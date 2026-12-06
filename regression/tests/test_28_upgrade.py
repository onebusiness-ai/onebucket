"""OneBucket started on drives written by the last open-source MinIO release.

run.sh starts upstream MinIO, fills it (lib/upgrade_seed.py), stops it, and
starts OneBucket on the same drives with the same MINIO_* settings. These
tests compare what OneBucket serves with what upstream was given.
"""
import hashlib
import json
import os

import pytest
import requests

from lib import env
from lib.clients import mc, s3_client
from lib.util import expect_error

AREA = "Upgrade from upstream MinIO"

_FAILED = os.path.join(env.REPORTS, "upgrade-failed.json")
pytestmark = pytest.mark.skipif(not os.path.exists(env.UPGRADE_MANIFEST) and not os.path.exists(_FAILED),
                                reason="the upgrade phase was not run (--skip-upgrade or --only)")


@pytest.fixture(scope="module")
def m():
    assert os.path.exists(env.UPGRADE_MANIFEST), "the upgrade environment could not be prepared; see the run output"
    with open(env.UPGRADE_MANIFEST) as f:
        return json.load(f)


@pytest.fixture(scope="module")
def up(m):
    mc("alias", "set", "upgraded", env.UPGRADED, env.LEGACY_USER, env.LEGACY_PASSWORD)
    return s3_client(env.UPGRADED, env.LEGACY_USER, env.LEGACY_PASSWORD)


def _md5(b):
    return hashlib.md5(b).hexdigest()


def test_onebucket_serves_the_upstream_drives(m, up):
    """OneBucket starts on the drives, is healthy, and reports all of them online"""
    assert requests.get(env.UPGRADED + "/minio/health/cluster", timeout=30).status_code == 200
    info = mc("admin", "info", "upgraded")[0]["info"]
    server = info["servers"][0]
    assert server["version"] != m["upstream_version"], "still the upstream binary"
    drives = server["drives"]
    assert len(drives) == 4 and all(d["state"] == "ok" for d in drives), drives
    assert sorted(b["Name"] for b in up.list_buckets()["Buckets"]) == m["buckets"]


def test_every_object_is_intact(m, up):
    """Every object written by upstream is returned byte for byte, with its ETag, metadata and content type"""
    for o in m["objects"]:
        kw = {"VersionId": o["version"]} if o["version"] else {}
        r = up.get_object(Bucket=o["bucket"], Key=o["key"], **kw)
        body = r["Body"].read()
        where = "%s/%s" % (o["bucket"], o["key"])
        assert len(body) == o["size"] and _md5(body) == o["md5"], where
        assert r["ETag"] == o["etag"], where
        assert r["Metadata"] == o["metadata"], where
        if o["content_type"]:
            assert r["ContentType"] == o["content_type"], where


def test_listing_matches(m, up):
    """Listings return exactly the keys upstream stored"""
    for bucket in ("up-plain", "up-public", "up-encrypted"):
        want = sorted(o["key"] for o in m["objects"] if o["bucket"] == bucket)
        got = [o["Key"] for page in up.get_paginator("list_objects_v2").paginate(Bucket=bucket, PaginationConfig={"PageSize": 50})
               for o in page.get("Contents", [])]
        assert got == want, bucket


def test_object_tags_survive(up):
    """Object tags are preserved"""
    assert up.get_object_tagging(Bucket="up-plain", Key="small.txt")["TagSet"] == [{"Key": "team", "Value": "storage"}]


def test_multipart_object_keeps_its_parts(m, up):
    """A multipart object keeps its multipart ETag and its parts can be read by number"""
    mp = m["multipart"]
    head = up.head_object(Bucket=mp["bucket"], Key=mp["key"], PartNumber=2)
    assert head["PartsCount"] == 3 and head["ContentLength"] == 5 * 1024 * 1024
    part = up.get_object(Bucket=mp["bucket"], Key=mp["key"], PartNumber=2)["Body"].read()
    assert _md5(part) == mp["part2_md5"]
    assert up.head_object(Bucket=mp["bucket"], Key=mp["key"])["ETag"] == mp["etag"] and mp["etag"].endswith('-3"')


def test_unfinished_upload_can_be_completed(m, up):
    """A multipart upload started on upstream can be continued and completed"""
    p = m["pending_upload"]
    # (the server lists unfinished uploads only for an exact object name)
    uploads = up.list_multipart_uploads(Bucket=p["bucket"], Prefix=p["key"]).get("Uploads", [])
    assert p["upload_id"] in [u["UploadId"] for u in uploads]
    listed = up.list_parts(Bucket=p["bucket"], Key=p["key"], UploadId=p["upload_id"])["Parts"]
    assert [x["PartNumber"] for x in listed] == [1]
    from lib.util import data
    second = data(5 * 1024 * 1024, seed="up-p2")
    r = up.upload_part(Bucket=p["bucket"], Key=p["key"], UploadId=p["upload_id"], PartNumber=2, Body=second)
    up.complete_multipart_upload(Bucket=p["bucket"], Key=p["key"], UploadId=p["upload_id"], MultipartUpload={"Parts": [
        {"PartNumber": 1, "ETag": listed[0]["ETag"]}, {"PartNumber": 2, "ETag": r["ETag"]}]})
    body = up.get_object(Bucket=p["bucket"], Key=p["key"])["Body"].read()
    assert _md5(body[:5 * 1024 * 1024]) == p["part1_md5"] and _md5(body[5 * 1024 * 1024:]) == p["part2_md5"]
    up.delete_object(Bucket=p["bucket"], Key=p["key"])


def test_versions_and_delete_markers_survive(m, up):
    """Version history, version IDs and delete markers are preserved"""
    v = m["versions"]
    listed = up.list_object_versions(Bucket=v["bucket"])
    ids = [x["VersionId"] for x in listed["Versions"] if x["Key"] == v["key"]]
    assert ids == [c["id"] for c in reversed(v["chain"])]
    for c in v["chain"]:
        assert _md5(up.get_object(Bucket=v["bucket"], Key=v["key"], VersionId=c["id"])["Body"].read()) == c["md5"]
    markers = [x for x in listed.get("DeleteMarkers", []) if x["Key"] == v["deleted_key"]]
    assert [x["VersionId"] for x in markers] == [v["delete_marker"]] and markers[0]["IsLatest"]
    with expect_error("NoSuchKey"):
        up.get_object(Bucket=v["bucket"], Key=v["deleted_key"])
    assert up.get_bucket_versioning(Bucket=v["bucket"])["Status"] == "Enabled"


def test_retention_and_legal_hold_still_protect(m, up):
    """Objects locked on upstream are still locked: retention and legal hold refuse deletion"""
    k = m["locked"]
    assert up.get_object_lock_configuration(Bucket=k["bucket"])["ObjectLockConfiguration"]["ObjectLockEnabled"] == "Enabled"
    assert up.get_object_retention(Bucket=k["bucket"], Key=k["retained"]["key"])["Retention"]["Mode"] == "COMPLIANCE"
    assert up.get_object_legal_hold(Bucket=k["bucket"], Key=k["held"]["key"])["LegalHold"]["Status"] == "ON"
    for which in ("retained", "held"):
        with expect_error("AccessDenied", "InvalidRequest"):
            up.delete_object(Bucket=k["bucket"], Key=k[which]["key"], VersionId=k[which]["version"], BypassGovernanceRetention=True)
        assert up.head_object(Bucket=k["bucket"], Key=k[which]["key"], VersionId=k[which]["version"])


def test_encrypted_objects_decrypt(m, up):
    """Objects encrypted by upstream decrypt with the same key, and still report their encryption"""
    e = m["encrypted"]
    assert up.head_object(Bucket=e["bucket"], Key=e["sse_s3"])["ServerSideEncryption"] == "AES256"
    assert up.head_object(Bucket=e["bucket"], Key=e["sse_kms"])["ServerSideEncryption"] == "aws:kms"
    rule = up.get_bucket_encryption(Bucket=e["bucket"])["ServerSideEncryptionConfiguration"]["Rules"][0]
    assert rule["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256"
    # (content is compared in test_every_object_is_intact)
    up.put_object(Bucket=e["bucket"], Key="after-upgrade.bin", Body=b"new")
    assert up.head_object(Bucket=e["bucket"], Key="after-upgrade.bin")["ServerSideEncryption"] == "AES256"
    up.delete_object(Bucket=e["bucket"], Key="after-upgrade.bin")


def test_bucket_configuration_survives(up):
    """Bucket tags, lifecycle rules, quota and bucket policy are preserved"""
    assert up.get_bucket_tagging(Bucket="up-plain")["TagSet"] == [{"Key": "env", "Value": "legacy"}]
    rules = up.get_bucket_lifecycle_configuration(Bucket="up-plain")["Rules"]
    assert [(r["ID"], r["Expiration"]["Days"]) for r in rules] == [("expire-tmp", 30)]
    assert mc("quota", "info", "upgraded/up-plain")[0]["quota"] == 1024 ** 3
    assert requests.get(env.UPGRADED + "/up-public/pub/readme.txt", timeout=30).content == b"anyone may read this"
    assert requests.get(env.UPGRADED + "/up-public/private/secret.txt", timeout=30).status_code == 403


def test_users_policies_groups_and_access_keys_survive(m, up):
    """Users, their policies, groups, disabled users and service accounts work as before"""
    iam = m["iam"]
    user = s3_client(env.UPGRADED, *iam["user"])
    assert user.get_object(Bucket="up-plain", Key="small.txt")["Body"].read() == b"hello from upstream"
    with expect_error("AccessDenied"):
        user.get_object(Bucket="up-versioned", Key="doc.txt")
    svc = s3_client(env.UPGRADED, *iam["svc"])
    assert svc.head_object(Bucket="up-plain", Key="small.txt")
    with expect_error("AccessDenied"):
        svc.list_objects_v2(Bucket="up-versioned")
    reader = s3_client(env.UPGRADED, *iam["group_user"])
    assert reader.get_object(Bucket="up-versioned", Key="doc.txt")
    with expect_error("AccessDenied"):
        reader.put_object(Bucket="up-plain", Key="nope", Body=b"x")
    with expect_error("InvalidAccessKeyId", "AccessDenied"):
        s3_client(env.UPGRADED, *iam["disabled"]).list_objects_v2(Bucket="up-plain")
    assert iam["policy"] in [p["policy"] for p in mc("admin", "policy", "list", "upgraded")]


def test_stored_configuration_survives():
    """A setting stored by upstream is still in effect"""
    out = json.dumps(mc("admin", "config", "get", "upgraded", "api"))
    assert "https://upgrade.example.org" in out


def test_new_writes_work_beside_old_data(up):
    """After the upgrade, new objects, versions and buckets can be written next to the old data"""
    r = up.put_object(Bucket="up-versioned", Key="doc.txt", Body=b"written by OneBucket")
    try:
        assert up.get_object(Bucket="up-versioned", Key="doc.txt")["Body"].read() == b"written by OneBucket"
        assert len([v for v in up.list_object_versions(Bucket="up-versioned", Prefix="doc.txt")["Versions"]]) == 4
    finally:
        up.delete_object(Bucket="up-versioned", Key="doc.txt", VersionId=r["VersionId"])
    up.create_bucket(Bucket="up-new")
    up.put_object(Bucket="up-new", Key="k", Body=b"v")
    assert up.get_object(Bucket="up-new", Key="k")["Body"].read() == b"v"
    up.delete_object(Bucket="up-new", Key="k")
    up.delete_bucket(Bucket="up-new")


def test_heal_finds_nothing_to_repair():
    """A deep heal scan of the upgraded data reports every object healthy"""
    docs = mc("admin", "heal", "--recursive", "--scan", "deep", "upgraded/up-plain", timeout=300)
    text = json.dumps(docs)
    assert '"status": "error"' not in text
    summary = [d for d in docs if isinstance(d, dict) and d.get("type") == "object"]
    bad = [d for d in summary if (d.get("after") or {}).get("color") not in (None, "green")]
    assert not bad, bad[:3]
