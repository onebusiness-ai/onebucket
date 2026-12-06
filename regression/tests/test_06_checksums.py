import base64
import hashlib
import zlib

import pytest

from lib.util import data, expect_error

AREA = "Checksums"


@pytest.mark.parametrize("algo", ["CRC32", "CRC32C", "SHA1", "SHA256"])
def test_put_with_checksum_algorithm(s3, bucket, algo):
    """The server computes, stores and returns additional checksums"""
    body = data(70000, seed=algo)
    put = s3.put_object(Bucket=bucket, Key="c", Body=body, ChecksumAlgorithm=algo)
    field = "Checksum" + algo
    assert put.get(field)
    head = s3.head_object(Bucket=bucket, Key="c", ChecksumMode="ENABLED")
    assert head.get(field) == put[field]
    if algo == "SHA256":
        assert put[field] == base64.b64encode(hashlib.sha256(body).digest()).decode()
    if algo == "CRC32":
        assert put[field] == base64.b64encode(zlib.crc32(body).to_bytes(4, "big")).decode()


def test_wrong_checksum_is_rejected(s3, bucket):
    """An upload with a wrong SHA-256 checksum is rejected"""
    wrong = base64.b64encode(hashlib.sha256(b"something else").digest()).decode()
    with expect_error("XAmzContentChecksumMismatch", "BadDigest", "InvalidRequest", "XAmzContentSHA256Mismatch"):
        s3.put_object(Bucket=bucket, Key="bad", Body=b"payload", ChecksumSHA256=wrong)
    with expect_error("NoSuchKey"):
        s3.get_object(Bucket=bucket, Key="bad")


def test_checksum_in_get_object_attributes(s3, bucket):
    """GetObjectAttributes returns the stored checksum"""
    body = data(1000)
    put = s3.put_object(Bucket=bucket, Key="c", Body=body, ChecksumAlgorithm="SHA256")
    attrs = s3.get_object_attributes(Bucket=bucket, Key="c", ObjectAttributes=["Checksum", "ObjectSize"])
    assert attrs["Checksum"]["ChecksumSHA256"] == put["ChecksumSHA256"]


def test_multipart_checksums(s3, bucket):
    """A multipart upload with per-part CRC32C checksums completes with a composite checksum"""
    parts = [data(5 * 1024 * 1024, seed="c1"), data(1024, seed="c2")]
    up = s3.create_multipart_upload(Bucket=bucket, Key="mpc", ChecksumAlgorithm="CRC32C")["UploadId"]
    done = []
    for n, body in enumerate(parts, 1):
        r = s3.upload_part(Bucket=bucket, Key="mpc", UploadId=up, PartNumber=n, Body=body, ChecksumAlgorithm="CRC32C")
        done.append({"PartNumber": n, "ETag": r["ETag"], "ChecksumCRC32C": r["ChecksumCRC32C"]})
    resp = s3.complete_multipart_upload(Bucket=bucket, Key="mpc", UploadId=up, MultipartUpload={"Parts": done})
    assert resp.get("ChecksumCRC32C", "").endswith("-2")
    assert s3.get_object(Bucket=bucket, Key="mpc")["Body"].read() == b"".join(parts)


def test_sha256_payload_mismatch_is_rejected(bucket):
    """A signed request whose body does not match x-amz-content-sha256 is rejected"""
    from lib import env
    from lib.clients import signed_request
    import requests
    from botocore.auth import S3SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials
    req = AWSRequest(method="PUT", url="%s/%s/tampered" % (env.CLUSTER, bucket), data=b"original body")
    S3SigV4Auth(Credentials(env.ROOT_USER, env.ROOT_PASSWORD), "s3", env.REGION).add_auth(req)
    r = requests.put(req.url, data=b"tampered body", headers=dict(req.headers), timeout=30)
    assert r.status_code == 400 and "XAmzContentSHA256Mismatch" in r.text
    assert signed_request("GET", "%s/%s/tampered" % (env.CLUSTER, bucket)).status_code == 404
