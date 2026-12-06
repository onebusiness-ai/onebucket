from lib.util import expect_error

AREA = "Versioning"


def test_enable_and_status(s3, bucket):
    """Versioning can be enabled and suspended"""
    assert s3.get_bucket_versioning(Bucket=bucket).get("Status") is None
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    assert s3.get_bucket_versioning(Bucket=bucket)["Status"] == "Enabled"
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Suspended"})
    assert s3.get_bucket_versioning(Bucket=bucket)["Status"] == "Suspended"


def test_versions_are_kept(s3, versioned_bucket):
    """Each put creates a version; old versions stay readable"""
    v1 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"one")["VersionId"]
    v2 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"two")["VersionId"]
    assert v1 and v2 and v1 != v2
    assert s3.get_object(Bucket=versioned_bucket, Key="k")["Body"].read() == b"two"
    assert s3.get_object(Bucket=versioned_bucket, Key="k", VersionId=v1)["Body"].read() == b"one"
    versions = s3.list_object_versions(Bucket=versioned_bucket)["Versions"]
    assert [(v["VersionId"], v["IsLatest"]) for v in versions] == [(v2, True), (v1, False)]


def test_delete_creates_marker(s3, versioned_bucket):
    """Delete adds a delete marker; the object reads as missing but versions remain"""
    v1 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"data")["VersionId"]
    d = s3.delete_object(Bucket=versioned_bucket, Key="k")
    assert d["DeleteMarker"] is True and d["VersionId"]
    with expect_error("NoSuchKey", status=404):
        s3.get_object(Bucket=versioned_bucket, Key="k")
    assert "Contents" not in s3.list_objects_v2(Bucket=versioned_bucket)
    listing = s3.list_object_versions(Bucket=versioned_bucket)
    assert [m["VersionId"] for m in listing["DeleteMarkers"]] == [d["VersionId"]]
    assert s3.get_object(Bucket=versioned_bucket, Key="k", VersionId=v1)["Body"].read() == b"data"


def test_removing_marker_restores_object(s3, versioned_bucket):
    """Deleting the delete marker brings the object back"""
    s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"back")
    marker = s3.delete_object(Bucket=versioned_bucket, Key="k")["VersionId"]
    s3.delete_object(Bucket=versioned_bucket, Key="k", VersionId=marker)
    assert s3.get_object(Bucket=versioned_bucket, Key="k")["Body"].read() == b"back"


def test_delete_specific_version(s3, versioned_bucket):
    """Deleting a version id removes that version only"""
    v1 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"one")["VersionId"]
    v2 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"two")["VersionId"]
    s3.delete_object(Bucket=versioned_bucket, Key="k", VersionId=v2)
    assert s3.get_object(Bucket=versioned_bucket, Key="k")["Body"].read() == b"one"
    with expect_error("NoSuchVersion", "NoSuchKey", status=404):
        s3.get_object(Bucket=versioned_bucket, Key="k", VersionId=v2)
    assert [v["VersionId"] for v in s3.list_object_versions(Bucket=versioned_bucket)["Versions"]] == [v1]


def test_get_delete_marker_by_version(s3, versioned_bucket):
    """Reading a delete marker by version id returns MethodNotAllowed"""
    s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"x")
    marker = s3.delete_object(Bucket=versioned_bucket, Key="k")["VersionId"]
    with expect_error("MethodNotAllowed", "405", status=405):
        s3.get_object(Bucket=versioned_bucket, Key="k", VersionId=marker)


def test_suspended_versioning_uses_null_version(s3, bucket):
    """With versioning suspended, puts overwrite the null version and older versions stay"""
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    v1 = s3.put_object(Bucket=bucket, Key="k", Body=b"versioned")["VersionId"]
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Suspended"})
    s3.put_object(Bucket=bucket, Key="k", Body=b"null-1")
    s3.put_object(Bucket=bucket, Key="k", Body=b"null-2")
    ids = [v["VersionId"] for v in s3.list_object_versions(Bucket=bucket)["Versions"]]
    assert ids == ["null", v1]
    assert s3.get_object(Bucket=bucket, Key="k")["Body"].read() == b"null-2"
    assert s3.get_object(Bucket=bucket, Key="k", VersionId=v1)["Body"].read() == b"versioned"


def test_copy_specific_version(s3, versioned_bucket):
    """CopyObject can copy an older version"""
    v1 = s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"old")["VersionId"]
    s3.put_object(Bucket=versioned_bucket, Key="k", Body=b"new")
    s3.copy_object(Bucket=versioned_bucket, Key="restored",
                   CopySource={"Bucket": versioned_bucket, "Key": "k", "VersionId": v1})
    assert s3.get_object(Bucket=versioned_bucket, Key="restored")["Body"].read() == b"old"


def test_version_listing_pagination(s3, versioned_bucket):
    """ListObjectVersions paginates over many versions"""
    for i in range(25):
        s3.put_object(Bucket=versioned_bucket, Key="k%d" % (i % 5), Body=str(i).encode())
    seen = []
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=versioned_bucket, PaginationConfig={"PageSize": 7}):
        seen += [(v["Key"], v["VersionId"]) for v in page.get("Versions", [])]
    assert len(seen) == 25 and len(set(seen)) == 25


def test_bulk_delete_versions(s3, versioned_bucket):
    """DeleteObjects removes specific versions"""
    ids = [s3.put_object(Bucket=versioned_bucket, Key="k", Body=str(i).encode())["VersionId"] for i in range(4)]
    resp = s3.delete_objects(Bucket=versioned_bucket,
                             Delete={"Objects": [{"Key": "k", "VersionId": v} for v in ids[:3]]})
    assert len(resp["Deleted"]) == 3
    assert [v["VersionId"] for v in s3.list_object_versions(Bucket=versioned_bucket)["Versions"]] == [ids[3]]
