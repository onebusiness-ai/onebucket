import pytest

from lib.clients import remove_bucket, unique
from lib.util import expect_error

AREA = "Buckets"


def test_create_head_list_delete(s3):
    """Create, head, list and delete a bucket"""
    name = unique("rt")
    s3.create_bucket(Bucket=name)
    try:
        s3.head_bucket(Bucket=name)
        assert name in [b["Name"] for b in s3.list_buckets()["Buckets"]]
    finally:
        s3.delete_bucket(Bucket=name)
    with expect_error("404", "NoSuchBucket"):
        s3.head_bucket(Bucket=name)


def test_create_existing_bucket_fails(s3, bucket):
    """Creating a bucket that exists returns BucketAlreadyOwnedByYou"""
    with expect_error("BucketAlreadyOwnedByYou"):
        s3.create_bucket(Bucket=bucket)


@pytest.mark.parametrize("name", ["ab", "UPPERCASE", "has_underscore", "-leadingdash", "a" * 64, "192.168.1.1"])
def test_invalid_bucket_names_are_rejected(s3, name):
    """Invalid bucket names are rejected"""
    import botocore.exceptions
    try:
        s3.create_bucket(Bucket=name)
    except (botocore.exceptions.ClientError, botocore.exceptions.ParamValidationError):
        return
    remove_bucket(s3, name)
    pytest.fail("bucket name %r was accepted" % name)


def test_delete_non_empty_bucket_fails(s3, bucket):
    """Deleting a non-empty bucket returns BucketNotEmpty"""
    s3.put_object(Bucket=bucket, Key="k", Body=b"x")
    with expect_error("BucketNotEmpty"):
        s3.delete_bucket(Bucket=bucket)


def test_missing_bucket_errors(s3):
    """Operations on a missing bucket return NoSuchBucket"""
    name = unique("missing")
    with expect_error("NoSuchBucket"):
        s3.list_objects_v2(Bucket=name)
    with expect_error("NoSuchBucket"):
        s3.put_object(Bucket=name, Key="k", Body=b"x")
    with expect_error("NoSuchBucket"):
        s3.delete_bucket(Bucket=name)


def test_bucket_location(s3, bucket):
    """GetBucketLocation returns the region"""
    loc = s3.get_bucket_location(Bucket=bucket).get("LocationConstraint")
    assert loc in (None, "", "us-east-1")


def test_bucket_tagging(s3, bucket):
    """Bucket tags can be set, read and deleted"""
    s3.put_bucket_tagging(Bucket=bucket, Tagging={"TagSet": [{"Key": "team", "Value": "storage"}, {"Key": "env", "Value": "test"}]})
    tags = {t["Key"]: t["Value"] for t in s3.get_bucket_tagging(Bucket=bucket)["TagSet"]}
    assert tags == {"team": "storage", "env": "test"}
    s3.delete_bucket_tagging(Bucket=bucket)
    with expect_error("NoSuchTagSet"):
        s3.get_bucket_tagging(Bucket=bucket)


def test_many_buckets_are_listed(s3):
    """Twenty new buckets all appear in ListBuckets"""
    names = [unique("rt-many") for _ in range(20)]
    try:
        for n in names:
            s3.create_bucket(Bucket=n)
        listed = {b["Name"] for b in s3.list_buckets()["Buckets"]}
        assert set(names) <= listed
    finally:
        for n in names:
            remove_bucket(s3, n)


def test_list_buckets_has_creation_date(s3, bucket):
    """ListBuckets returns a creation date and an owner"""
    resp = s3.list_buckets()
    entry = [b for b in resp["Buckets"] if b["Name"] == bucket][0]
    assert entry["CreationDate"] is not None
    assert "Owner" in resp
