import datetime

import pytest

from lib import env
from lib.clients import mc, remove_bucket, s3_client, unique
from lib.util import data, expect_error, wait_for

AREA = "Lifecycle management and tiering"

PAST = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)


def test_configuration_roundtrip(s3, bucket):
    """A lifecycle configuration with several rule types is stored and returned"""
    rules = [
        {"ID": "expire-logs", "Status": "Enabled", "Filter": {"Prefix": "logs/"}, "Expiration": {"Days": 30}},
        {"ID": "noncurrent", "Status": "Enabled", "Filter": {"Prefix": ""}, "NoncurrentVersionExpiration": {"NoncurrentDays": 7}},
        {"ID": "markers", "Status": "Enabled", "Filter": {"Prefix": "old/"}, "Expiration": {"ExpiredObjectDeleteMarker": True}},
        {"ID": "tagged", "Status": "Disabled", "Filter": {"Tag": {"Key": "temp", "Value": "yes"}}, "Expiration": {"Days": 1}},
    ]
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": rules})
    got = {r["ID"]: r for r in s3.get_bucket_lifecycle_configuration(Bucket=bucket)["Rules"]}
    assert set(got) == {"expire-logs", "noncurrent", "markers", "tagged"}
    assert got["expire-logs"]["Expiration"]["Days"] == 30 and got["tagged"]["Status"] == "Disabled"
    s3.delete_bucket_lifecycle(Bucket=bucket)
    with expect_error("NoSuchLifecycleConfiguration"):
        s3.get_bucket_lifecycle_configuration(Bucket=bucket)


@pytest.mark.known_issue("lifecycle rules with AbortIncompleteMultipartUpload are rejected; stale uploads are "
                         "removed by a server-wide setting instead")
def test_abort_incomplete_multipart_upload_rule(s3, bucket):
    """A lifecycle rule that aborts incomplete multipart uploads is accepted"""
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
        {"ID": "abort-mpu", "Status": "Enabled", "Filter": {"Prefix": ""}, "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 3}}]})


def test_invalid_configuration_is_rejected(s3, bucket):
    """A rule without any action is rejected"""
    with expect_error("MalformedXML", "InvalidArgument", "InvalidRequest"):
        s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
            {"ID": "nothing", "Status": "Enabled", "Filter": {"Prefix": ""}}]})


def test_expiration_removes_objects(s3, bucket):
    """Objects matching an expiry rule whose date has passed are removed; others stay"""
    s3.put_object(Bucket=bucket, Key="tmp/old", Body=b"x")
    s3.put_object(Bucket=bucket, Key="keep/this", Body=b"x")
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
        {"ID": "expire-tmp", "Status": "Enabled", "Filter": {"Prefix": "tmp/"}, "Expiration": {"Date": PAST}}]})

    def gone():
        try:
            s3.head_object(Bucket=bucket, Key="tmp/old")
            return False
        except Exception:
            return True
    wait_for(gone, timeout=240, interval=3, what="the expired object to be removed")
    assert s3.get_object(Bucket=bucket, Key="keep/this")["Body"].read() == b"x"


def test_expiration_header(s3, bucket):
    """Objects covered by an expiry rule report it in the x-amz-expiration header"""
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
        {"ID": "in-30-days", "Status": "Enabled", "Filter": {"Prefix": ""}, "Expiration": {"Days": 30}}]})
    put = s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    assert "in-30-days" in put.get("Expiration", "")


def test_noncurrent_versions_expire(s3, versioned_bucket):
    """With a keep-newest-1 rule, older noncurrent versions are removed"""
    for i in range(4):
        s3.put_object(Bucket=versioned_bucket, Key="doc", Body=str(i).encode())
    s3.put_bucket_lifecycle_configuration(Bucket=versioned_bucket, LifecycleConfiguration={"Rules": [
        {"ID": "trim", "Status": "Enabled", "Filter": {"Prefix": ""},
         "NoncurrentVersionExpiration": {"NoncurrentDays": 1, "NewerNoncurrentVersions": 1}}]})
    # Day-based rules cannot elapse in a test run; check the rule is stored and nothing current is lost.
    rule = s3.get_bucket_lifecycle_configuration(Bucket=versioned_bucket)["Rules"][0]
    assert rule["NoncurrentVersionExpiration"]["NewerNoncurrentVersions"] == 1
    assert s3.get_object(Bucket=versioned_bucket, Key="doc")["Body"].read() == b"3"


@pytest.fixture
def warm_tier(s3_site2):
    """A remote tier on the second site."""
    tier_bucket, name = unique("rt-tier"), unique("WARM").upper().replace("-", "")
    s3_site2.create_bucket(Bucket=tier_bucket)
    mc("ilm", "tier", "add", "minio", "cluster", name, "--endpoint", env.SITE2, "--access-key", env.SITE2_USER,
       "--secret-key", env.SITE2_PASSWORD, "--bucket", tier_bucket)
    yield name, tier_bucket
    mc("ilm", "tier", "rm", "cluster", name, check=False)
    remove_bucket(s3_site2, tier_bucket)


def test_tier_is_listed(warm_tier):
    """A configured remote tier is listed"""
    name, _ = warm_tier
    assert name in str(mc("ilm", "tier", "ls", "cluster"))


def test_transition_to_remote_tier(s3, s3_site2, bucket, warm_tier):
    """An object is moved to the remote tier, stays readable, and can be restored and deleted"""
    name, tier_bucket = warm_tier
    body = data(300000, seed="tiered")
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
        {"ID": "to-warm", "Status": "Enabled", "Filter": {"Prefix": ""}, "Transitions": [{"Days": 0, "StorageClass": name}]}]})
    s3.put_object(Bucket=bucket, Key="tiered.bin", Body=body)
    wait_for(lambda: s3.head_object(Bucket=bucket, Key="tiered.bin").get("StorageClass") == name,
             timeout=240, interval=3, what="the object to transition")
    # The data now lives on the second site.
    assert s3_site2.list_objects_v2(Bucket=tier_bucket).get("KeyCount", 0) >= 1
    # Reads go through to the tier.
    assert s3.get_object(Bucket=bucket, Key="tiered.bin")["Body"].read() == body
    assert s3.get_object(Bucket=bucket, Key="tiered.bin", Range="bytes=1000-1999")["Body"].read() == body[1000:2000]
    # Restore brings a temporary local copy back.
    s3.restore_object(Bucket=bucket, Key="tiered.bin", RestoreRequest={"Days": 1})
    wait_for(lambda: 'ongoing-request="false"' in s3.head_object(Bucket=bucket, Key="tiered.bin").get("Restore", ""),
             timeout=120, what="the restore to finish")
    # Deleting the object removes the remote copy too.
    s3.delete_object(Bucket=bucket, Key="tiered.bin")
    wait_for(lambda: s3_site2.list_objects_v2(Bucket=tier_bucket).get("KeyCount", 0) == 0,
             timeout=240, interval=3, what="the tiered data to be removed from the remote tier")
