import json

import pytest
import requests

from lib import env
from lib.clients import s3_client
from lib.util import expect_error

AREA = "Bucket policies, anonymous access and CORS"


def _policy(bucket, actions, resource_suffix="/*", **extra):
    stmt = {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": actions,
            "Resource": ["arn:aws:s3:::%s%s" % (bucket, resource_suffix)]}
    stmt.update(extra)
    return json.dumps({"Version": "2012-10-17", "Statement": [stmt]})


def test_private_by_default(s3, bucket):
    """A new bucket refuses anonymous reads, writes and listing"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"secret")
    base = "%s/%s" % (env.CLUSTER, bucket)
    assert requests.get(base + "/o", timeout=30).status_code == 403
    assert requests.put(base + "/new", data=b"x", timeout=30).status_code == 403
    assert requests.get(base, timeout=30).status_code == 403


def test_public_read_policy(s3, bucket):
    """A public-read policy allows anonymous GET and still refuses anonymous PUT and DELETE"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"public")
    s3.put_bucket_policy(Bucket=bucket, Policy=_policy(bucket, ["s3:GetObject"]))
    base = "%s/%s" % (env.CLUSTER, bucket)
    r = requests.get(base + "/o", timeout=30)
    assert r.status_code == 200 and r.content == b"public"
    assert requests.put(base + "/new", data=b"x", timeout=30).status_code == 403
    assert requests.delete(base + "/o", timeout=30).status_code == 403
    assert requests.get(base, timeout=30).status_code == 403


def test_policy_roundtrip_and_delete(s3, bucket):
    """A bucket policy can be read back and deleted; access is then refused again"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    s3.put_bucket_policy(Bucket=bucket, Policy=_policy(bucket, ["s3:GetObject"]))
    stored = json.loads(s3.get_bucket_policy(Bucket=bucket)["Policy"])
    assert stored["Statement"][0]["Action"] == ["s3:GetObject"]
    s3.delete_bucket_policy(Bucket=bucket)
    with expect_error("NoSuchBucketPolicy"):
        s3.get_bucket_policy(Bucket=bucket)
    assert requests.get("%s/%s/o" % (env.CLUSTER, bucket), timeout=30).status_code == 403


def test_policy_status_of_private_bucket(s3, bucket):
    """GetBucketPolicyStatus reports a bucket without a public policy as not public"""
    assert s3.get_bucket_policy_status(Bucket=bucket)["PolicyStatus"]["IsPublic"] is False


@pytest.mark.known_issue("GetBucketPolicyStatus answers IsPublic=false for buckets that anyone can download from "
                         "(and for buckets that are anonymously readable and writable)")
@pytest.mark.parametrize("actions", [["s3:GetObject"], ["s3:GetObject", "s3:PutObject"]])
def test_policy_status_reports_public_bucket_as_public(s3, bucket, actions):
    """GetBucketPolicyStatus reports a bucket with anonymous access as public"""
    doc = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": actions, "Resource": ["arn:aws:s3:::%s/*" % bucket]},
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:ListBucket"], "Resource": ["arn:aws:s3:::%s" % bucket]}]}
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps(doc))
    assert s3.get_bucket_policy_status(Bucket=bucket)["PolicyStatus"]["IsPublic"] is True


def test_prefix_scoped_policy(s3, bucket):
    """A policy on a prefix exposes only that prefix"""
    s3.put_object(Bucket=bucket, Key="public/a", Body=b"a")
    s3.put_object(Bucket=bucket, Key="private/b", Body=b"b")
    s3.put_bucket_policy(Bucket=bucket, Policy=_policy(bucket, ["s3:GetObject"], "/public/*"))
    base = "%s/%s" % (env.CLUSTER, bucket)
    assert requests.get(base + "/public/a", timeout=30).status_code == 200
    assert requests.get(base + "/private/b", timeout=30).status_code == 403


def test_anonymous_upload_and_list_policy(s3, bucket):
    """A policy can allow anonymous upload and listing"""
    doc = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:PutObject"], "Resource": ["arn:aws:s3:::%s/*" % bucket]},
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:ListBucket"], "Resource": ["arn:aws:s3:::%s" % bucket]}]}
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps(doc))
    anon = s3_client(anonymous=True)
    anon.put_object(Bucket=bucket, Key="dropped", Body=b"anonymous upload")
    assert [o["Key"] for o in anon.list_objects_v2(Bucket=bucket)["Contents"]] == ["dropped"]
    with expect_error("AccessDenied"):
        anon.get_object(Bucket=bucket, Key="dropped")


def test_deny_statement_wins(s3, bucket):
    """An explicit Deny overrides an Allow"""
    s3.put_object(Bucket=bucket, Key="open", Body=b"x")
    s3.put_object(Bucket=bucket, Key="blocked", Body=b"x")
    doc = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::%s/*" % bucket]},
        {"Effect": "Deny", "Principal": {"AWS": ["*"]}, "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::%s/blocked" % bucket]}]}
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps(doc))
    base = "%s/%s" % (env.CLUSTER, bucket)
    assert requests.get(base + "/open", timeout=30).status_code == 200
    assert requests.get(base + "/blocked", timeout=30).status_code == 403


def test_invalid_policy_is_rejected(s3, bucket):
    """Malformed policies and policies naming another bucket are rejected"""
    with expect_error("MalformedPolicy", "InvalidArgument", "PolicyInvalid"):
        s3.put_bucket_policy(Bucket=bucket, Policy='{"Version":"2012-10-17","Statement":"nope"}')
    with expect_error("MalformedPolicy", "InvalidArgument", "PolicyInvalid"):
        s3.put_bucket_policy(Bucket=bucket, Policy=_policy("some-other-bucket", ["s3:GetObject"]))


def test_policy_condition_on_referer(s3, bucket):
    """A policy condition on the Referer header is enforced"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    s3.put_bucket_policy(Bucket=bucket, Policy=_policy(
        bucket, ["s3:GetObject"], Condition={"StringLike": {"aws:Referer": ["https://allowed.example/*"]}}))
    url = "%s/%s/o" % (env.CLUSTER, bucket)
    assert requests.get(url, headers={"Referer": "https://allowed.example/page"}, timeout=30).status_code == 200
    assert requests.get(url, headers={"Referer": "https://other.example/"}, timeout=30).status_code == 403
    assert requests.get(url, timeout=30).status_code == 403


def test_cors_preflight(s3, bucket):
    """A CORS preflight request is answered with allow headers"""
    r = requests.options("%s/%s/o" % (env.CLUSTER, bucket), timeout=30, headers={
        "Origin": "https://app.example", "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type"})
    assert r.status_code in (200, 204)
    assert r.headers.get("Access-Control-Allow-Origin") in ("*", "https://app.example")
    assert "PUT" in r.headers.get("Access-Control-Allow-Methods", "")


def test_acl_compatibility(s3, bucket):
    """ACL calls are accepted for compatibility: private is accepted, public-read is not implemented"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    grants = s3.get_object_acl(Bucket=bucket, Key="o")["Grants"]
    assert grants and grants[0]["Permission"] == "FULL_CONTROL"
    assert s3.get_bucket_acl(Bucket=bucket)["Grants"][0]["Permission"] == "FULL_CONTROL"
    s3.put_object_acl(Bucket=bucket, Key="o", ACL="private")
    with expect_error("NotImplemented"):
        s3.put_object_acl(Bucket=bucket, Key="o", ACL="public-read")
