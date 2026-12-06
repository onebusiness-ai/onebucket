import datetime
import time

from lib.util import expect_error

AREA = "Object lock, retention and legal hold"

# AWS answers AccessDenied for a protected version; OneBucket, like upstream,
# answers InvalidRequest ("Object is WORM protected and cannot be overwritten").
LOCKED = ("AccessDenied", "InvalidRequest")


def _until(seconds):
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)


def test_lock_bucket_configuration(s3, locked_bucket):
    """A bucket created with object lock is versioned and reports lock enabled"""
    assert s3.get_bucket_versioning(Bucket=locked_bucket)["Status"] == "Enabled"
    cfg = s3.get_object_lock_configuration(Bucket=locked_bucket)["ObjectLockConfiguration"]
    assert cfg["ObjectLockEnabled"] == "Enabled"


def test_default_retention(s3, locked_bucket):
    """A default retention rule is applied to new objects"""
    s3.put_object_lock_configuration(Bucket=locked_bucket, ObjectLockConfiguration={
        "ObjectLockEnabled": "Enabled", "Rule": {"DefaultRetention": {"Mode": "GOVERNANCE", "Days": 1}}})
    v = s3.put_object(Bucket=locked_bucket, Key="d", Body=b"x")["VersionId"]
    ret = s3.get_object_retention(Bucket=locked_bucket, Key="d", VersionId=v)["Retention"]
    assert ret["Mode"] == "GOVERNANCE" and ret["RetainUntilDate"] > _until(3600)


def test_governance_retention_blocks_delete(s3, locked_bucket):
    """A version under governance retention cannot be deleted without bypass"""
    v = s3.put_object(Bucket=locked_bucket, Key="g", Body=b"x", ObjectLockMode="GOVERNANCE",
                      ObjectLockRetainUntilDate=_until(3600))["VersionId"]
    with expect_error(*LOCKED):
        s3.delete_object(Bucket=locked_bucket, Key="g", VersionId=v)
    assert s3.get_object(Bucket=locked_bucket, Key="g", VersionId=v)["Body"].read() == b"x"
    s3.delete_object(Bucket=locked_bucket, Key="g", VersionId=v, BypassGovernanceRetention=True)
    with expect_error("NoSuchVersion", "NoSuchKey"):
        s3.get_object(Bucket=locked_bucket, Key="g", VersionId=v)


def test_plain_delete_of_locked_object_adds_marker(s3, locked_bucket):
    """A delete without version id only adds a delete marker; the locked version survives"""
    v = s3.put_object(Bucket=locked_bucket, Key="m", Body=b"keep", ObjectLockMode="GOVERNANCE",
                      ObjectLockRetainUntilDate=_until(3600))["VersionId"]
    assert s3.delete_object(Bucket=locked_bucket, Key="m")["DeleteMarker"] is True
    assert s3.get_object(Bucket=locked_bucket, Key="m", VersionId=v)["Body"].read() == b"keep"


def test_compliance_retention_cannot_be_bypassed(s3, locked_bucket):
    """A version under compliance retention cannot be deleted or shortened, even by root, until it expires"""
    v = s3.put_object(Bucket=locked_bucket, Key="c", Body=b"x", ObjectLockMode="COMPLIANCE",
                      ObjectLockRetainUntilDate=_until(8))["VersionId"]
    with expect_error(*LOCKED):
        s3.delete_object(Bucket=locked_bucket, Key="c", VersionId=v, BypassGovernanceRetention=True)
    with expect_error(*LOCKED):
        s3.put_object_retention(Bucket=locked_bucket, Key="c", VersionId=v, BypassGovernanceRetention=True,
                                Retention={"Mode": "COMPLIANCE", "RetainUntilDate": _until(2)})
    time.sleep(9)
    s3.delete_object(Bucket=locked_bucket, Key="c", VersionId=v)


def test_put_and_extend_retention(s3, locked_bucket):
    """Retention can be set on an existing version and extended"""
    v = s3.put_object(Bucket=locked_bucket, Key="r", Body=b"x")["VersionId"]
    s3.put_object_retention(Bucket=locked_bucket, Key="r", VersionId=v,
                            Retention={"Mode": "GOVERNANCE", "RetainUntilDate": _until(600)})
    s3.put_object_retention(Bucket=locked_bucket, Key="r", VersionId=v,
                            Retention={"Mode": "GOVERNANCE", "RetainUntilDate": _until(7200)})
    assert s3.get_object_retention(Bucket=locked_bucket, Key="r", VersionId=v)["Retention"]["RetainUntilDate"] > _until(3600)
    with expect_error(*LOCKED):
        s3.put_object_retention(Bucket=locked_bucket, Key="r", VersionId=v,
                                Retention={"Mode": "GOVERNANCE", "RetainUntilDate": _until(60)})


def test_legal_hold(s3, locked_bucket):
    """A legal hold blocks deletion until it is released"""
    v = s3.put_object(Bucket=locked_bucket, Key="h", Body=b"x")["VersionId"]
    s3.put_object_legal_hold(Bucket=locked_bucket, Key="h", VersionId=v, LegalHold={"Status": "ON"})
    assert s3.get_object_legal_hold(Bucket=locked_bucket, Key="h", VersionId=v)["LegalHold"]["Status"] == "ON"
    with expect_error(*LOCKED):
        s3.delete_object(Bucket=locked_bucket, Key="h", VersionId=v, BypassGovernanceRetention=True)
    s3.put_object_legal_hold(Bucket=locked_bucket, Key="h", VersionId=v, LegalHold={"Status": "OFF"})
    s3.delete_object(Bucket=locked_bucket, Key="h", VersionId=v)


def test_bulk_delete_respects_retention(s3, locked_bucket):
    """DeleteObjects does not remove versions under retention or legal hold"""
    locked = s3.put_object(Bucket=locked_bucket, Key="locked", Body=b"x", ObjectLockMode="GOVERNANCE",
                           ObjectLockRetainUntilDate=_until(3600))["VersionId"]
    held = s3.put_object(Bucket=locked_bucket, Key="held", Body=b"x")["VersionId"]
    s3.put_object_legal_hold(Bucket=locked_bucket, Key="held", VersionId=held, LegalHold={"Status": "ON"})
    free = s3.put_object(Bucket=locked_bucket, Key="free", Body=b"x")["VersionId"]
    resp = s3.delete_objects(Bucket=locked_bucket, Delete={"Objects": [
        {"Key": "locked", "VersionId": locked}, {"Key": "held", "VersionId": held}, {"Key": "free", "VersionId": free}]})
    assert {d["Key"] for d in resp.get("Deleted", [])} == {"free"}
    assert {e["Key"] for e in resp.get("Errors", [])} == {"locked", "held"}
    assert s3.get_object(Bucket=locked_bucket, Key="locked", VersionId=locked)["Body"].read() == b"x"
    assert s3.get_object(Bucket=locked_bucket, Key="held", VersionId=held)["Body"].read() == b"x"
    s3.put_object_legal_hold(Bucket=locked_bucket, Key="held", VersionId=held, LegalHold={"Status": "OFF"})


def test_lock_requires_lock_enabled_bucket(s3, bucket):
    """Retention is refused on a bucket created without object lock"""
    with expect_error("InvalidRequest", "ObjectLockConfigurationNotFoundError", "InvalidBucketState"):
        s3.put_object(Bucket=bucket, Key="x", Body=b"x", ObjectLockMode="GOVERNANCE", ObjectLockRetainUntilDate=_until(600))


def test_versioning_cannot_be_suspended_on_lock_bucket(s3, locked_bucket):
    """Versioning cannot be suspended on an object-lock bucket"""
    with expect_error("InvalidBucketState", "InvalidRequest"):
        s3.put_bucket_versioning(Bucket=locked_bucket, VersioningConfiguration={"Status": "Suspended"})
