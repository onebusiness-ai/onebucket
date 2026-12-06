import base64
import hashlib
import os

from lib import env
from lib.clients import mc
from lib.util import data, expect_error

AREA = "Server-side encryption"

KEY = os.urandom(32)
OTHER_KEY = os.urandom(32)


def _ssec(key):
    return {"SSECustomerAlgorithm": "AES256", "SSECustomerKey": base64.b64encode(key).decode(),
            "SSECustomerKeyMD5": base64.b64encode(hashlib.md5(key).digest()).decode()}


def test_kms_is_configured():
    """The server reports a working KMS key"""
    out = mc("admin", "kms", "key", "status", "cluster")
    assert any("regression-key" in str(d) for d in out)


def test_sse_s3(s3, bucket):
    """SSE-S3: object is encrypted at rest and readable transparently"""
    body = data(200000, seed="sse-s3")
    put = s3.put_object(Bucket=bucket, Key="e", Body=body, ServerSideEncryption="AES256")
    assert put["ServerSideEncryption"] == "AES256"
    got = s3.get_object(Bucket=bucket, Key="e")
    assert got["ServerSideEncryption"] == "AES256" and got["Body"].read() == body


def test_sse_kms(s3, bucket):
    """SSE-KMS: object is encrypted with the configured key"""
    body = data(50000, seed="sse-kms")
    put = s3.put_object(Bucket=bucket, Key="k", Body=body, ServerSideEncryption="aws:kms")
    assert put["ServerSideEncryption"] == "aws:kms"
    assert "regression-key" in put.get("SSEKMSKeyId", "")
    assert s3.get_object(Bucket=bucket, Key="k")["Body"].read() == body


def test_sse_c_requires_tls(s3, bucket):
    """SSE-C is refused over plain HTTP"""
    with expect_error("InvalidRequest"):
        s3.put_object(Bucket=bucket, Key="c", Body=b"x", **_ssec(KEY))


def test_bucket_default_encryption(s3, bucket):
    """Bucket default encryption encrypts objects uploaded without encryption headers"""
    s3.put_bucket_encryption(Bucket=bucket, ServerSideEncryptionConfiguration={
        "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
    rules = s3.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"]["Rules"]
    assert rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256"
    s3.put_object(Bucket=bucket, Key="auto", Body=b"auto-encrypted")
    assert s3.head_object(Bucket=bucket, Key="auto")["ServerSideEncryption"] == "AES256"
    s3.delete_bucket_encryption(Bucket=bucket)
    with expect_error("ServerSideEncryptionConfigurationNotFoundError"):
        s3.get_bucket_encryption(Bucket=bucket)
    s3.put_object(Bucket=bucket, Key="plain", Body=b"plain")
    assert "ServerSideEncryption" not in s3.head_object(Bucket=bucket, Key="plain")


def test_encrypted_multipart(s3, bucket):
    """A multipart upload with SSE-S3 is readable, including ranges across parts"""
    parts = [data(5 * 1024 * 1024, seed="e1"), data(3 * 1024 * 1024, seed="e2")]
    up = s3.create_multipart_upload(Bucket=bucket, Key="mpe", ServerSideEncryption="AES256")["UploadId"]
    done = [{"PartNumber": n, "ETag": s3.upload_part(Bucket=bucket, Key="mpe", UploadId=up, PartNumber=n, Body=b)["ETag"]}
            for n, b in enumerate(parts, 1)]
    s3.complete_multipart_upload(Bucket=bucket, Key="mpe", UploadId=up, MultipartUpload={"Parts": done})
    whole = b"".join(parts)
    assert s3.get_object(Bucket=bucket, Key="mpe")["Body"].read() == whole
    lo, hi = 5 * 1024 * 1024 - 1000, 5 * 1024 * 1024 + 1000
    assert s3.get_object(Bucket=bucket, Key="mpe", Range="bytes=%d-%d" % (lo, hi))["Body"].read() == whole[lo:hi + 1]


def test_copy_encrypted_object(s3, bucket):
    """Copying an encrypted object keeps the content; the copy can be encrypted too"""
    body = data(100000, seed="copy-enc")
    s3.put_object(Bucket=bucket, Key="src", Body=body, ServerSideEncryption="AES256")
    s3.copy_object(Bucket=bucket, Key="dst", CopySource={"Bucket": bucket, "Key": "src"}, ServerSideEncryption="aws:kms")
    got = s3.get_object(Bucket=bucket, Key="dst")
    assert got["Body"].read() == body and got["ServerSideEncryption"] == "aws:kms"


def test_data_on_disk_is_not_plaintext(s3, bucket):
    """The ETag of an SSE-KMS object is not the MD5 of the plaintext"""
    body = data(1000, seed="etag")
    put = s3.put_object(Bucket=bucket, Key="e", Body=body, ServerSideEncryption="aws:kms")
    assert put["ETag"].strip('"') != hashlib.md5(body).hexdigest()


def test_encrypted_object_range(s3, bucket):
    """Range reads work on an encrypted object"""
    body = data(300000, seed="enc-range")
    s3.put_object(Bucket=bucket, Key="r", Body=body, ServerSideEncryption="AES256")
    assert s3.get_object(Bucket=bucket, Key="r", Range="bytes=70000-200000")["Body"].read() == body[70000:200001]
