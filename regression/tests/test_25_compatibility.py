import requests

from lib import env
from lib.clients import mc, s3_client
from lib.util import data

AREA = "Compatibility with upstream MinIO deployments"


def test_legacy_environment_variables(s3_site2, site2_bucket):
    """A server configured with MINIO_ROOT_USER and MINIO_ROOT_PASSWORD accepts those credentials"""
    s3_site2.put_object(Bucket=site2_bucket, Key="o", Body=b"legacy")
    assert s3_site2.get_object(Bucket=site2_bucket, Key="o")["Body"].read() == b"legacy"


def test_default_credentials_are_not_active_when_configured():
    """The well-known default credentials do not work on a configured server"""
    import pytest
    with pytest.raises(Exception):
        s3_client(env.SITE2, "minioadmin", "minioadmin").list_buckets()


def test_legacy_entrypoint_command():
    """A container started as "minio server ..." runs the OneBucket server"""
    info = mc("admin", "info", "site2")[0]["info"]
    assert info["mode"] == "online" and len(info["servers"]) == 1


def test_legacy_kms_variable(s3_site2, site2_bucket):
    """MINIO_KMS_SECRET_KEY configures encryption"""
    put = s3_site2.put_object(Bucket=site2_bucket, Key="e", Body=b"x", ServerSideEncryption="AES256")
    assert put["ServerSideEncryption"] == "AES256"


def test_health_and_metrics_routes_keep_their_paths():
    """The /minio/health and /minio/v2/metrics routes and minio_ metric names are unchanged"""
    assert requests.get(env.SITE2 + "/minio/health/live", timeout=10).status_code == 200
    r = requests.get(env.SITE2 + "/minio/v2/metrics/cluster", timeout=30)
    assert r.status_code == 200 and "minio_cluster_" in r.text and "onebucket_cluster_" not in r.text


def test_internal_headers_keep_their_names():
    """Response headers keep the x-minio- prefix clients look for"""
    r = requests.get(env.SITE2 + "/minio/health/cluster", timeout=10)
    assert any(h.lower().startswith("x-minio-") for h in r.headers)


def test_metadata_bucket_is_hidden(s3_site2):
    """The internal .minio.sys bucket is not listed and cannot be read through S3"""
    assert ".minio.sys" not in [b["Name"] for b in s3_site2.list_buckets()["Buckets"]]
    import pytest
    with pytest.raises(Exception):
        s3_site2.list_objects_v2(Bucket=".minio.sys")


def test_transparent_compression(s3_site2, site2_bucket):
    """With compression enabled, compressible objects round-trip unchanged, including ranges"""
    body = (b"the quick brown fox jumps over the lazy dog\n" * 50000)
    s3_site2.put_object(Bucket=site2_bucket, Key="big.txt", Body=body, ContentType="text/plain")
    got = s3_site2.get_object(Bucket=site2_bucket, Key="big.txt")
    assert got["ContentLength"] == len(body) and got["Body"].read() == body
    assert s3_site2.get_object(Bucket=site2_bucket, Key="big.txt", Range="bytes=100000-100999")["Body"].read() == body[100000:101000]
    binary = data(200000)
    s3_site2.put_object(Bucket=site2_bucket, Key="random.bin", Body=binary)
    assert s3_site2.get_object(Bucket=site2_bucket, Key="random.bin")["Body"].read() == binary


def test_single_node_single_drive_mode(s3_site2, site2_bucket):
    """A single-node, single-drive server supports versioning and multipart"""
    s3_site2.put_bucket_versioning(Bucket=site2_bucket, VersioningConfiguration={"Status": "Enabled"})
    v1 = s3_site2.put_object(Bucket=site2_bucket, Key="k", Body=b"1")["VersionId"]
    s3_site2.put_object(Bucket=site2_bucket, Key="k", Body=b"2")
    assert s3_site2.get_object(Bucket=site2_bucket, Key="k", VersionId=v1)["Body"].read() == b"1"
    part = data(5 * 1024 * 1024)
    up = s3_site2.create_multipart_upload(Bucket=site2_bucket, Key="mp")["UploadId"]
    e = s3_site2.upload_part(Bucket=site2_bucket, Key="mp", UploadId=up, PartNumber=1, Body=part)["ETag"]
    s3_site2.complete_multipart_upload(Bucket=site2_bucket, Key="mp", UploadId=up, MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": e}]})
    assert s3_site2.get_object(Bucket=site2_bucket, Key="mp")["Body"].read() == part


def test_no_upstream_branding_in_version_output():
    """The server identifies its product as OneBucket in the console"""
    r = requests.get("http://site2:9001/", timeout=30)
    assert "OneBucket Console" in r.text and "MinIO Console" not in r.text
