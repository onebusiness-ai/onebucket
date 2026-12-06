import time

import requests

from lib.util import data

AREA = "Presigned URLs and browser uploads"


def test_presigned_get(s3, bucket):
    """A presigned GET URL returns the object without credentials"""
    s3.put_object(Bucket=bucket, Key="p", Body=b"presigned content")
    url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "p"}, ExpiresIn=300)
    r = requests.get(url, timeout=30)
    assert r.status_code == 200 and r.content == b"presigned content"


def test_presigned_put(s3, bucket):
    """A presigned PUT URL accepts an upload"""
    body = data(100000)
    url = s3.generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": "up"}, ExpiresIn=300)
    assert requests.put(url, data=body, timeout=30).status_code == 200
    assert s3.get_object(Bucket=bucket, Key="up")["Body"].read() == body


def test_presigned_head_and_delete(s3, bucket):
    """Presigned HEAD and DELETE URLs work"""
    s3.put_object(Bucket=bucket, Key="hd", Body=b"x")
    head = s3.generate_presigned_url("head_object", Params={"Bucket": bucket, "Key": "hd"}, ExpiresIn=300)
    assert requests.head(head, timeout=30).status_code == 200
    delete = s3.generate_presigned_url("delete_object", Params={"Bucket": bucket, "Key": "hd"}, ExpiresIn=300)
    assert requests.delete(delete, timeout=30).status_code == 204
    assert requests.head(head, timeout=30).status_code == 404


def test_presigned_url_expires(s3, bucket):
    """An expired presigned URL is refused"""
    s3.put_object(Bucket=bucket, Key="e", Body=b"x")
    url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "e"}, ExpiresIn=2)
    assert requests.get(url, timeout=30).status_code == 200
    time.sleep(4)
    r = requests.get(url, timeout=30)
    assert r.status_code == 403 and "expired" in r.text.lower()


def test_presigned_url_tampering(s3, bucket):
    """Changing the key or the signature of a presigned URL is refused"""
    s3.put_object(Bucket=bucket, Key="t1", Body=b"one")
    s3.put_object(Bucket=bucket, Key="t2", Body=b"two")
    url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "t1"}, ExpiresIn=300)
    assert requests.get(url.replace("/t1?", "/t2?"), timeout=30).status_code == 403
    broken = url[:-4] + ("0000" if not url.endswith("0000") else "1111")
    assert requests.get(broken, timeout=30).status_code == 403


def test_presigned_url_method_is_bound(s3, bucket):
    """A presigned GET URL cannot be used to PUT"""
    s3.put_object(Bucket=bucket, Key="m", Body=b"x")
    url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "m"}, ExpiresIn=300)
    assert requests.put(url, data=b"overwrite", timeout=30).status_code == 403
    assert s3.get_object(Bucket=bucket, Key="m")["Body"].read() == b"x"


def test_post_policy_upload(s3, bucket):
    """A browser-style POST upload with a signed policy is accepted"""
    post = s3.generate_presigned_post(bucket, "posted/${filename}", ExpiresIn=300,
                                      Fields={"Content-Type": "text/plain", "success_action_status": "201"},
                                      Conditions=[{"Content-Type": "text/plain"}, {"success_action_status": "201"},
                                                  ["content-length-range", 1, 1024]])
    r = requests.post(post["url"], data=post["fields"], files={"file": ("hello.txt", b"hello post")}, timeout=30)
    assert r.status_code == 201, r.text
    got = s3.get_object(Bucket=bucket, Key="posted/hello.txt")
    assert got["Body"].read() == b"hello post" and got["ContentType"] == "text/plain"


def test_post_policy_size_limit(s3, bucket):
    """A POST upload larger than the policy allows is refused"""
    post = s3.generate_presigned_post(bucket, "limited", ExpiresIn=300, Conditions=[["content-length-range", 1, 10]])
    r = requests.post(post["url"], data=post["fields"], files={"file": ("f", b"x" * 100)}, timeout=30)
    assert r.status_code == 400 and "EntityTooLarge" in r.text


def test_post_policy_condition_violation(s3, bucket):
    """A POST upload that breaks a policy condition is refused"""
    post = s3.generate_presigned_post(bucket, "exact-key", ExpiresIn=300)
    fields = dict(post["fields"], key="another-key")
    r = requests.post(post["url"], data=fields, files={"file": ("f", b"x")}, timeout=30)
    assert r.status_code == 403


def test_post_without_policy_is_refused(s3, bucket):
    """A POST upload without credentials is refused"""
    from lib import env
    r = requests.post("%s/%s" % (env.CLUSTER, bucket), data={"key": "anon"}, files={"file": ("f", b"x")}, timeout=30)
    assert r.status_code in (400, 403)
