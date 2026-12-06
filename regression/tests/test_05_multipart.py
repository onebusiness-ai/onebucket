import io

import boto3.s3.transfer
import pytest

from lib.util import data, expect_error, md5hex

AREA = "Multipart uploads"

MiB = 1024 * 1024


def _upload(s3, bucket, key, parts, **create_kw):
    up = s3.create_multipart_upload(Bucket=bucket, Key=key, **create_kw)["UploadId"]
    done = []
    for n, body in enumerate(parts, 1):
        etag = s3.upload_part(Bucket=bucket, Key=key, UploadId=up, PartNumber=n, Body=body)["ETag"]
        done.append({"PartNumber": n, "ETag": etag})
    return up, done


def test_multipart_upload_complete(s3, bucket):
    """A 3-part upload is assembled in order with a multipart ETag"""
    parts = [data(5 * MiB, seed="p1"), data(5 * MiB, seed="p2"), data(MiB + 3, seed="p3")]
    up, done = _upload(s3, bucket, "mp", parts, Metadata={"kind": "multipart"}, ContentType="application/x-mp")
    resp = s3.complete_multipart_upload(Bucket=bucket, Key="mp", UploadId=up, MultipartUpload={"Parts": done})
    assert resp["ETag"].strip('"').endswith("-3")
    got = s3.get_object(Bucket=bucket, Key="mp")
    assert got["Body"].read() == b"".join(parts)
    assert got["Metadata"] == {"kind": "multipart"} and got["ContentType"] == "application/x-mp"


def test_get_by_part_number(s3, bucket):
    """GET with partNumber returns one part of a multipart object"""
    parts = [data(5 * MiB, seed="a"), data(2 * MiB, seed="b")]
    up, done = _upload(s3, bucket, "mp", parts)
    s3.complete_multipart_upload(Bucket=bucket, Key="mp", UploadId=up, MultipartUpload={"Parts": done})
    got = s3.get_object(Bucket=bucket, Key="mp", PartNumber=2)
    assert got["Body"].read() == parts[1]
    assert got.get("PartsCount") == 2


def test_list_parts_and_uploads(s3, bucket):
    """ListParts and ListMultipartUploads show an upload in progress"""
    up, done = _upload(s3, bucket, "pending", [data(5 * MiB), data(5 * MiB)])
    listed = s3.list_parts(Bucket=bucket, Key="pending", UploadId=up)["Parts"]
    assert [p["PartNumber"] for p in listed] == [1, 2]
    assert [p["Size"] for p in listed] == [5 * MiB, 5 * MiB]
    uploads = s3.list_multipart_uploads(Bucket=bucket).get("Uploads", [])
    assert (("pending", up) in [(u["Key"], u["UploadId"]) for u in uploads])
    s3.abort_multipart_upload(Bucket=bucket, Key="pending", UploadId=up)


def test_abort(s3, bucket):
    """Abort discards the upload; the id is then unknown"""
    up, _ = _upload(s3, bucket, "aborted", [data(5 * MiB)])
    s3.abort_multipart_upload(Bucket=bucket, Key="aborted", UploadId=up)
    with expect_error("NoSuchUpload"):
        s3.list_parts(Bucket=bucket, Key="aborted", UploadId=up)
    with expect_error("NoSuchKey"):
        s3.get_object(Bucket=bucket, Key="aborted")


def test_overwrite_part(s3, bucket):
    """Uploading a part number again replaces the earlier part"""
    up = s3.create_multipart_upload(Bucket=bucket, Key="re")["UploadId"]
    s3.upload_part(Bucket=bucket, Key="re", UploadId=up, PartNumber=1, Body=data(5 * MiB, seed="old"))
    new = data(5 * MiB, seed="new")
    e1 = s3.upload_part(Bucket=bucket, Key="re", UploadId=up, PartNumber=1, Body=new)["ETag"]
    last = b"tail"
    e2 = s3.upload_part(Bucket=bucket, Key="re", UploadId=up, PartNumber=2, Body=last)["ETag"]
    s3.complete_multipart_upload(Bucket=bucket, Key="re", UploadId=up,
                                 MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": e1}, {"PartNumber": 2, "ETag": e2}]})
    assert s3.get_object(Bucket=bucket, Key="re")["Body"].read() == new + last


def test_complete_with_wrong_etag(s3, bucket):
    """Completing with a wrong part ETag returns InvalidPart"""
    up, done = _upload(s3, bucket, "bad", [data(5 * MiB), b"end"])
    done[0]["ETag"] = '"00000000000000000000000000000000"'
    with expect_error("InvalidPart"):
        s3.complete_multipart_upload(Bucket=bucket, Key="bad", UploadId=up, MultipartUpload={"Parts": done})
    s3.abort_multipart_upload(Bucket=bucket, Key="bad", UploadId=up)


def test_part_too_small(s3, bucket):
    """A non-final part under 5 MiB makes completion fail with EntityTooSmall"""
    up, done = _upload(s3, bucket, "small", [data(1024), data(1024)])
    with expect_error("EntityTooSmall"):
        s3.complete_multipart_upload(Bucket=bucket, Key="small", UploadId=up, MultipartUpload={"Parts": done})
    s3.abort_multipart_upload(Bucket=bucket, Key="small", UploadId=up)


def test_complete_unknown_upload(s3, bucket):
    """Completing an unknown upload id returns NoSuchUpload"""
    with expect_error("NoSuchUpload"):
        s3.complete_multipart_upload(Bucket=bucket, Key="x", UploadId="does-not-exist",
                                     MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": '"abc"'}]})


def test_upload_part_copy(s3, bucket):
    """UploadPartCopy builds an object from ranges of another object"""
    src = data(11 * MiB, seed="src")
    s3.put_object(Bucket=bucket, Key="src", Body=src)
    up = s3.create_multipart_upload(Bucket=bucket, Key="assembled")["UploadId"]
    parts = []
    for n, (a, b) in enumerate([(0, 6 * MiB - 1), (6 * MiB, 11 * MiB - 1)], 1):
        r = s3.upload_part_copy(Bucket=bucket, Key="assembled", UploadId=up, PartNumber=n,
                                CopySource={"Bucket": bucket, "Key": "src"}, CopySourceRange="bytes=%d-%d" % (a, b))
        parts.append({"PartNumber": n, "ETag": r["CopyPartResult"]["ETag"]})
    s3.complete_multipart_upload(Bucket=bucket, Key="assembled", UploadId=up, MultipartUpload={"Parts": parts})
    assert md5hex(s3.get_object(Bucket=bucket, Key="assembled")["Body"].read()) == md5hex(src)


def test_transfer_manager_large_object(s3, bucket):
    """The SDK transfer manager uploads and downloads a 40 MiB object in parallel parts"""
    body = data(40 * MiB, seed="big")
    cfg = boto3.s3.transfer.TransferConfig(multipart_threshold=8 * MiB, multipart_chunksize=8 * MiB, max_concurrency=8)
    s3.upload_fileobj(io.BytesIO(body), bucket, "big", Config=cfg)
    assert s3.head_object(Bucket=bucket, Key="big")["ContentLength"] == 40 * MiB
    out = io.BytesIO()
    s3.download_fileobj(bucket, "big", out, Config=cfg)
    assert md5hex(out.getvalue()) == md5hex(body)


@pytest.mark.parametrize("count", [1, 12])
def test_many_parts(s3, bucket, count):
    """Uploads with 1 and 12 parts complete correctly"""
    parts = [data(5 * MiB, seed="mp%d" % i) for i in range(count)]
    up, done = _upload(s3, bucket, "n", parts)
    s3.complete_multipart_upload(Bucket=bucket, Key="n", UploadId=up, MultipartUpload={"Parts": done})
    assert md5hex(s3.get_object(Bucket=bucket, Key="n")["Body"].read()) == md5hex(b"".join(parts))
