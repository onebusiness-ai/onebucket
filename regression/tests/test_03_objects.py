import datetime
import hashlib
import base64

import pytest

from lib.util import data, expect_error, md5hex

AREA = "Objects"


@pytest.mark.parametrize("size", [0, 1, 1024, 1024 * 1024, 6 * 1024 * 1024 + 17])
def test_put_get_roundtrip(s3, bucket, size):
    """Objects of several sizes are stored and returned unchanged"""
    body = data(size, seed=size)
    put = s3.put_object(Bucket=bucket, Key="obj", Body=body)
    assert put["ETag"].strip('"') == md5hex(body)
    got = s3.get_object(Bucket=bucket, Key="obj")
    assert got["ContentLength"] == size
    assert got["Body"].read() == body


def test_head_object(s3, bucket):
    """HeadObject returns size, ETag and last-modified"""
    body = data(4096)
    s3.put_object(Bucket=bucket, Key="h", Body=body)
    head = s3.head_object(Bucket=bucket, Key="h")
    assert head["ContentLength"] == 4096
    assert head["ETag"].strip('"') == md5hex(body)
    assert head["LastModified"] is not None


def test_metadata_and_standard_headers(s3, bucket):
    """User metadata and standard headers are stored and returned"""
    s3.put_object(Bucket=bucket, Key="m", Body=b"x", ContentType="application/x-test",
                  CacheControl="max-age=60", ContentDisposition='attachment; filename="a.txt"',
                  ContentEncoding="identity", ContentLanguage="en",
                  Metadata={"color": "blue", "owner": "regression"})
    head = s3.head_object(Bucket=bucket, Key="m")
    assert head["ContentType"] == "application/x-test"
    assert head["CacheControl"] == "max-age=60"
    assert head["ContentDisposition"] == 'attachment; filename="a.txt"'
    assert head["ContentLanguage"] == "en"
    assert head["Metadata"] == {"color": "blue", "owner": "regression"}


def test_range_requests(s3, bucket):
    """Byte ranges: prefix, middle, suffix and open-ended"""
    body = data(100000, seed="range")
    s3.put_object(Bucket=bucket, Key="r", Body=body)
    for rng, expected in [("bytes=0-99", body[:100]), ("bytes=5000-5999", body[5000:6000]),
                          ("bytes=-250", body[-250:]), ("bytes=99990-", body[99990:])]:
        got = s3.get_object(Bucket=bucket, Key="r", Range=rng)
        assert got["ResponseMetadata"]["HTTPStatusCode"] == 206
        assert got["Body"].read() == expected
        assert got["ContentRange"].endswith("/100000")


def test_invalid_range_is_rejected(s3, bucket):
    """A range beyond the object returns InvalidRange"""
    s3.put_object(Bucket=bucket, Key="r", Body=b"0123456789")
    with expect_error("InvalidRange", status=416):
        s3.get_object(Bucket=bucket, Key="r", Range="bytes=100-200")


def test_conditional_get(s3, bucket):
    """If-Match, If-None-Match, If-Modified-Since and If-Unmodified-Since"""
    etag = s3.put_object(Bucket=bucket, Key="c", Body=b"conditional")["ETag"]
    assert s3.get_object(Bucket=bucket, Key="c", IfMatch=etag)["Body"].read() == b"conditional"
    with expect_error("PreconditionFailed", status=412):
        s3.get_object(Bucket=bucket, Key="c", IfMatch='"0000"')
    with expect_error("304", "NotModified", status=304):
        s3.get_object(Bucket=bucket, Key="c", IfNoneMatch=etag)
    future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)
    with expect_error("304", "NotModified", status=304):
        s3.get_object(Bucket=bucket, Key="c", IfModifiedSince=future)
    with expect_error("PreconditionFailed", status=412):
        s3.get_object(Bucket=bucket, Key="c", IfUnmodifiedSince=past)


def test_conditional_put_if_none_match(s3, bucket):
    """PutObject with If-None-Match: * does not overwrite an existing object"""
    s3.put_object(Bucket=bucket, Key="once", Body=b"first", IfNoneMatch="*")
    with expect_error("PreconditionFailed", status=412):
        s3.put_object(Bucket=bucket, Key="once", Body=b"second", IfNoneMatch="*")
    assert s3.get_object(Bucket=bucket, Key="once")["Body"].read() == b"first"


@pytest.mark.parametrize("key", ["simple.txt", "dir/sub/deep/file.bin", "with space.txt", "plus+sign&amp=eq.txt",
                                 "unicode-éèü-日本語-\U0001F600.txt", "trailing.dot.", "/".join(["segment-%02d-" % i + "x" * 80 for i in range(10)]),
                                 "semi;colon,comma!bang'quote(paren)*star", "percent%20encoded"])
def test_special_keys(s3, bucket, key):
    """Keys with spaces, unicode and special characters round-trip"""
    s3.put_object(Bucket=bucket, Key=key, Body=key.encode())
    assert s3.get_object(Bucket=bucket, Key=key)["Body"].read() == key.encode()
    assert key in [o["Key"] for o in s3.list_objects_v2(Bucket=bucket)["Contents"]]
    s3.delete_object(Bucket=bucket, Key=key)


def test_key_too_long_is_rejected(s3, bucket):
    """A key longer than 1024 bytes is rejected"""
    with expect_error("KeyTooLongError", "XMinioInvalidObjectName", "InvalidArgument", "400"):
        s3.put_object(Bucket=bucket, Key="k" * 1100, Body=b"x")


def test_overwrite(s3, bucket):
    """A second put replaces the object"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"one")
    s3.put_object(Bucket=bucket, Key="o", Body=b"two-two")
    assert s3.get_object(Bucket=bucket, Key="o")["Body"].read() == b"two-two"


def test_missing_key(s3, bucket):
    """Get and head of a missing key return 404"""
    with expect_error("NoSuchKey", status=404):
        s3.get_object(Bucket=bucket, Key="nope")
    with expect_error("404", "NoSuchKey", status=404):
        s3.head_object(Bucket=bucket, Key="nope")


def test_delete_is_idempotent(s3, bucket):
    """Deleting a key twice succeeds both times"""
    s3.put_object(Bucket=bucket, Key="d", Body=b"x")
    assert s3.delete_object(Bucket=bucket, Key="d")["ResponseMetadata"]["HTTPStatusCode"] == 204
    assert s3.delete_object(Bucket=bucket, Key="d")["ResponseMetadata"]["HTTPStatusCode"] == 204


def test_delete_objects_bulk(s3, bucket):
    """DeleteObjects removes many keys and reports missing ones as deleted"""
    keys = ["bulk/%03d" % i for i in range(150)]
    for k in keys:
        s3.put_object(Bucket=bucket, Key=k, Body=b"x")
    resp = s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in keys + ["bulk/missing"]]})
    assert len(resp["Deleted"]) == 151
    assert not resp.get("Errors")
    assert s3.list_objects_v2(Bucket=bucket).get("KeyCount", 0) == 0


def test_content_md5_mismatch_is_rejected(s3, bucket):
    """A wrong Content-MD5 is rejected and nothing is stored"""
    wrong = base64.b64encode(hashlib.md5(b"other").digest()).decode()
    with expect_error("BadDigest", "InvalidDigest"):
        s3.put_object(Bucket=bucket, Key="md5", Body=b"payload", ContentMD5=wrong)
    with expect_error("NoSuchKey"):
        s3.get_object(Bucket=bucket, Key="md5")


def test_copy_object(s3, bucket):
    """CopyObject within a bucket keeps content and metadata"""
    body = data(300000, seed="copy")
    s3.put_object(Bucket=bucket, Key="src", Body=body, Metadata={"a": "1"}, ContentType="text/x-src")
    s3.copy_object(Bucket=bucket, Key="dst", CopySource={"Bucket": bucket, "Key": "src"})
    got = s3.get_object(Bucket=bucket, Key="dst")
    assert got["Body"].read() == body
    assert got["Metadata"] == {"a": "1"} and got["ContentType"] == "text/x-src"


def test_copy_object_across_buckets_with_replaced_metadata(s3, bucket):
    """CopyObject to another bucket with MetadataDirective=REPLACE"""
    from lib.clients import remove_bucket, unique
    other = unique("rt")
    s3.create_bucket(Bucket=other)
    try:
        s3.put_object(Bucket=bucket, Key="src", Body=b"copy me", Metadata={"a": "1"})
        s3.copy_object(Bucket=other, Key="dst", CopySource={"Bucket": bucket, "Key": "src"},
                       MetadataDirective="REPLACE", Metadata={"b": "2"}, ContentType="text/x-new")
        got = s3.get_object(Bucket=other, Key="dst")
        assert got["Body"].read() == b"copy me"
        assert got["Metadata"] == {"b": "2"} and got["ContentType"] == "text/x-new"
    finally:
        remove_bucket(s3, other)


def test_copy_missing_source(s3, bucket):
    """CopyObject from a missing key returns NoSuchKey"""
    with expect_error("NoSuchKey"):
        s3.copy_object(Bucket=bucket, Key="dst", CopySource={"Bucket": bucket, "Key": "missing"})


def test_get_object_attributes(s3, bucket):
    """GetObjectAttributes returns size, ETag and storage class"""
    body = data(2048)
    s3.put_object(Bucket=bucket, Key="attr", Body=body)
    attrs = s3.get_object_attributes(Bucket=bucket, Key="attr", ObjectAttributes=["ETag", "ObjectSize", "StorageClass"])
    assert attrs["ObjectSize"] == 2048
    assert attrs["ETag"].strip('"') == md5hex(body)


def test_response_header_overrides(s3, bucket):
    """response-content-type and response-content-disposition override headers on GET"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x", ContentType="text/plain")
    got = s3.get_object(Bucket=bucket, Key="o", ResponseContentType="application/json",
                        ResponseContentDisposition="attachment; filename=x.json")
    assert got["ContentType"] == "application/json"
    assert got["ContentDisposition"] == "attachment; filename=x.json"


def test_storage_class_reduced_redundancy(s3, bucket):
    """An object can be stored with the REDUCED_REDUNDANCY storage class"""
    s3.put_object(Bucket=bucket, Key="rrs", Body=data(100000), StorageClass="REDUCED_REDUNDANCY")
    assert s3.get_object(Bucket=bucket, Key="rrs")["ContentLength"] == 100000


def test_directory_marker_objects(s3, bucket):
    """A zero-byte key ending in a slash behaves as a directory marker"""
    s3.put_object(Bucket=bucket, Key="folder/", Body=b"")
    assert s3.head_object(Bucket=bucket, Key="folder/")["ContentLength"] == 0
    listed = s3.list_objects_v2(Bucket=bucket, Delimiter="/")
    assert [p["Prefix"] for p in listed.get("CommonPrefixes", [])] == ["folder/"]
