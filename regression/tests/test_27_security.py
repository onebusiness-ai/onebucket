"""Regression tests for vulnerabilities fixed in OneBucket, and checks for known open weaknesses."""
import datetime
import io
import json
import tarfile

import pytest
import requests

from lib import env
from lib.clients import s3_client, signed_request
from lib.util import expect_error, wait_for

AREA = "Security regressions"

TRAILER = "STREAMING-UNSIGNED-PAYLOAD-TRAILER"


def _now():
    t = datetime.datetime.now(datetime.timezone.utc)
    return t.strftime("%Y%m%d"), t.strftime("%Y%m%dT%H%M%SZ")


def _chunked(body):
    return b"%x\r\n%s\r\n0\r\n\r\n" % (len(body), body)


def _absent(s3, bucket, key):
    with expect_error("NoSuchKey", "404"):
        s3.head_object(Bucket=bucket, Key=key)


def test_unsigned_trailer_upload_with_query_credential(s3, bucket):
    """An unsigned-trailer upload naming an access key in the query string, with no signature, is refused (CVE-2026-41145)"""
    day, stamp = _now()
    url = "%s/%s/forged?X-Amz-Credential=%s%%2F%s%%2Fus-east-1%%2Fs3%%2Faws4_request" % (env.CLUSTER, bucket, env.ROOT_USER, day)
    r = requests.put(url, data=_chunked(b"forged"), timeout=30, headers={
        "X-Amz-Content-Sha256": TRAILER, "X-Amz-Decoded-Content-Length": "6", "X-Amz-Date": stamp})
    assert r.status_code in (400, 403), r.text
    _absent(s3, bucket, "forged")


def test_unsigned_trailer_upload_with_forged_signature(s3, bucket):
    """An unsigned-trailer upload with a made-up signature is refused"""
    day, stamp = _now()
    auth = ("AWS4-HMAC-SHA256 Credential=%s/%s/us-east-1/s3/aws4_request, "
            "SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature=%s" % (env.ROOT_USER, day, "0" * 64))
    r = requests.put("%s/%s/forged" % (env.CLUSTER, bucket), data=_chunked(b"forged"), timeout=30, headers={
        "X-Amz-Content-Sha256": TRAILER, "X-Amz-Decoded-Content-Length": "6", "X-Amz-Date": stamp, "Authorization": auth})
    assert r.status_code == 403, r.text
    _absent(s3, bucket, "forged")


def test_unsigned_trailer_multipart_part_with_query_credential(s3, bucket):
    """The same forgery against UploadPart is refused (CVE-2026-41145)"""
    up = s3.create_multipart_upload(Bucket=bucket, Key="mp")["UploadId"]
    day, stamp = _now()
    url = ("%s/%s/mp?partNumber=1&uploadId=%s&X-Amz-Credential=%s%%2F%s%%2Fus-east-1%%2Fs3%%2Faws4_request"
           % (env.CLUSTER, bucket, up, env.ROOT_USER, day))
    r = requests.put(url, data=_chunked(b"forged"), timeout=30, headers={
        "X-Amz-Content-Sha256": TRAILER, "X-Amz-Decoded-Content-Length": "6", "X-Amz-Date": stamp})
    assert r.status_code in (400, 403), r.text
    assert s3.list_parts(Bucket=bucket, Key="mp", UploadId=up).get("Parts", []) == []


def test_archive_extract_with_forged_signature(s3, bucket):
    """An auto-extract archive upload with a made-up signature is refused (CVE-2026-40344)"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        info = tarfile.TarInfo("planted.txt")
        info.size = 6
        tar.addfile(info, io.BytesIO(b"pwned\n"))
    archive = buf.getvalue()
    day, stamp = _now()
    auth = ("AWS4-HMAC-SHA256 Credential=%s/%s/us-east-1/s3/aws4_request, "
            "SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature=%s" % (env.ROOT_USER, day, "0" * 64))
    r = requests.put("%s/%s/archive.tar" % (env.CLUSTER, bucket), data=archive, timeout=30, headers={
        "X-Amz-Content-Sha256": TRAILER, "X-Amz-Decoded-Content-Length": str(len(archive)), "X-Amz-Date": stamp,
        "X-Amz-Meta-Snowball-Auto-Extract": "true", "Authorization": auth})
    assert r.status_code == 403, r.text
    assert s3.list_objects_v2(Bucket=bucket).get("KeyCount", 0) == 0


def test_archive_extract_with_valid_signature(s3, bucket):
    """A correctly signed auto-extract archive upload still works"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in ("a.txt", "dir/b.txt"):
            info = tarfile.TarInfo(name)
            info.size = len(name)
            tar.addfile(info, io.BytesIO(name.encode()))
    s3.put_object(Bucket=bucket, Key="archive.tar", Body=buf.getvalue(), Metadata={"snowball-auto-extract": "true"})
    assert sorted(o["Key"] for o in s3.list_objects_v2(Bucket=bucket)["Contents"]) == ["a.txt", "dir/b.txt"]
    assert s3.get_object(Bucket=bucket, Key="dir/b.txt")["Body"].read() == b"dir/b.txt"


def test_replication_headers_on_ordinary_upload_are_ignored(s3, bucket):
    """Replication headers on a normal upload do not make the object unreadable (CVE-2026-34204)"""
    url = "%s/%s/injected" % (env.CLUSTER, bucket)
    r = signed_request("PUT", url, data=b"still readable", headers={
        "X-Minio-Replication-Server-Side-Encryption-Sealed-Key": "AAAA",
        "X-Minio-Replication-Server-Side-Encryption-Seal-Algorithm": "DAREv2-HMAC-SHA256",
        "X-Minio-Replication-Server-Side-Encryption-Iv": "AAAA",
        "X-Minio-Replication-Actual-Object-Size": "1"})
    assert r.status_code == 200, r.text
    got = s3.get_object(Bucket=bucket, Key="injected")
    assert got["Body"].read() == b"still readable" and "ServerSideEncryption" not in got


def test_replica_status_needs_replication_permission(s3, bucket, iam_user):
    """Marking an upload as a replica needs the ReplicateObject permission (CVE-2026-34204)"""
    user, secret = iam_user("readwrite")
    doc = {"Version": "2012-10-17", "Statement": [{"Effect": "Deny", "Action": ["s3:ReplicateObject"], "Resource": ["arn:aws:s3:::*"]}]}
    from lib.clients import mc, unique
    name, path = unique("deny-repl"), "/tmp/deny-repl.json"
    with open(path, "w") as f:
        json.dump(doc, f)
    mc("admin", "policy", "create", "cluster", name, path)
    try:
        mc("admin", "policy", "attach", "cluster", name, "--user", user)
        url = "%s/%s/replica" % (env.CLUSTER, bucket)
        r = signed_request("PUT", url, user, secret, data=b"x", headers={"X-Amz-Replication-Status": "REPLICA"})
        assert r.status_code == 403, r.text
        r = signed_request("POST", url + "?uploads", user, secret, headers={"X-Amz-Replication-Status": "REPLICA"})
        assert r.status_code == 403, r.text
        assert signed_request("PUT", url, user, secret, data=b"x").status_code == 200
    finally:
        mc("admin", "policy", "detach", "cluster", name, "--user", user, check=False)
        mc("admin", "policy", "remove", "cluster", name, check=False)


def test_anonymous_delete_tagging_is_refused(s3, bucket):
    """Anonymous DeleteObjectTagging is refused the same way whether or not the object exists"""
    s3.put_object(Bucket=bucket, Key="tagged", Body=b"x", Tagging="a=1")
    base = "%s/%s" % (env.CLUSTER, bucket)
    existing = requests.delete(base + "/tagged?tagging", timeout=30)
    missing = requests.delete(base + "/does-not-exist?tagging", timeout=30)
    assert existing.status_code == 403 and missing.status_code == 403
    assert s3.get_object_tagging(Bucket=bucket, Key="tagged")["TagSet"] == [{"Key": "a", "Value": "1"}]


def test_path_traversal_in_object_keys(s3, bucket):
    """Keys with .. segments are refused and never reach outside the bucket"""
    for key in ("../escape", "a/../../escape", "a/./b", "..", "a/.."):
        r = signed_request("PUT", "%s/%s/%s" % (env.CLUSTER, bucket, key), data=b"x")
        assert r.status_code in (400, 403, 404, 405), "%r -> %s" % (key, r.status_code)
    assert s3.list_objects_v2(Bucket=bucket).get("KeyCount", 0) == 0


def test_internal_storage_api_requires_cluster_credentials():
    """The inter-node storage and peer APIs refuse requests without the cluster's own token"""
    for node in env.CLUSTER_NODES[:2]:
        for path in ("/minio/storage/data1/v63/rmpl", "/minio/peer/v39/serverinfo", "/minio/grid/v1", "/minio/lock/v7/health"):
            r = requests.post(node + path, data=b"", timeout=10)
            assert 400 <= r.status_code < 500, "%s%s -> %s" % (node, path, r.status_code)


def test_internal_storage_api_refuses_user_signed_requests():
    """A token signed with ordinary S3 credentials is not accepted by the inter-node API"""
    import jwt
    token = jwt.encode({"accessKey": "someuser", "exp": 9999999999}, "some-user-secret", algorithm="HS512")
    r = requests.post(env.CLUSTER_NODES[0] + "/minio/storage/data1/v63/rmpl", data=b"", timeout=10,
                      headers={"Authorization": "Bearer " + token})
    assert r.status_code in (401, 403), r.status_code


def test_metadata_bucket_is_not_reachable(s3):
    """The internal metadata bucket cannot be read or written through S3, even by root"""
    with expect_error():
        s3.list_objects_v2(Bucket=".minio.sys")
    r = signed_request("GET", env.CLUSTER + "/.minio.sys/config/iam/format.json")
    assert r.status_code in (400, 403, 404)
    r = signed_request("PUT", env.CLUSTER + "/.minio.sys/config/planted", data=b"x")
    assert r.status_code in (400, 403, 404, 405)


def test_no_information_leak_in_error_for_unknown_key(bucket):
    """Signature errors do not reveal the secret key or internal paths"""
    r = signed_request("GET", "%s/%s" % (env.CLUSTER, bucket), env.ROOT_USER, "wrong-secret-key")
    assert r.status_code == 403
    assert env.ROOT_PASSWORD not in r.text and "/data" not in r.text


def test_bulk_delete_cannot_remove_compliance_locked_versions(s3, locked_bucket):
    """A multi-object delete cannot remove a version under compliance retention"""
    until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=20)
    v = s3.put_object(Bucket=locked_bucket, Key="worm", Body=b"x", ObjectLockMode="COMPLIANCE",
                      ObjectLockRetainUntilDate=until)["VersionId"]
    resp = s3.delete_objects(Bucket=locked_bucket, BypassGovernanceRetention=True,
                             Delete={"Objects": [{"Key": "worm", "VersionId": v}]})
    assert not resp.get("Deleted") and resp.get("Errors")
    assert s3.get_object(Bucket=locked_bucket, Key="worm", VersionId=v)["Body"].read() == b"x"


def test_user_cannot_bypass_governance_without_permission(s3, locked_bucket, iam_user, iam_policy):
    """A user without s3:BypassGovernanceRetention cannot delete a governance-locked version"""
    until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
    v = s3.put_object(Bucket=locked_bucket, Key="g", Body=b"x", ObjectLockMode="GOVERNANCE", ObjectLockRetainUntilDate=until)["VersionId"]
    doc = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:DeleteObject", "s3:DeleteObjectVersion", "s3:GetObject", "s3:ListBucket"],
           "Resource": ["arn:aws:s3:::%s" % locked_bucket, "arn:aws:s3:::%s/*" % locked_bucket]}]}
    user, secret = iam_user(iam_policy(doc))
    c = s3_client(access_key=user, secret_key=secret)
    with expect_error("AccessDenied"):
        c.delete_object(Bucket=locked_bucket, Key="g", VersionId=v, BypassGovernanceRetention=True)
    resp = c.delete_objects(Bucket=locked_bucket, BypassGovernanceRetention=True, Delete={"Objects": [{"Key": "g", "VersionId": v}]})
    assert not resp.get("Deleted")
    assert s3.get_object(Bucket=locked_bucket, Key="g", VersionId=v)["Body"].read() == b"x"


def _my_address():
    """This container's address on the test network."""
    import socket
    with socket.create_connection(("node1", 9000), timeout=10) as c:
        return c.getsockname()[0]


def _only_from(bucket, address):
    return json.dumps({"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::%s/*" % bucket],
        "Condition": {"IpAddress": {"aws:SourceIp": ["%s/32" % address]}}}]})


SPOOF = {"X-Forwarded-For": "203.0.113.77", "X-Real-IP": "203.0.113.77", "Forwarded": "for=203.0.113.77"}


def test_source_ip_condition_cannot_be_spoofed(s3, bucket):
    """A policy limited to one source address cannot be satisfied by sending forwarding headers to a server directly"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"restricted")
    s3.put_bucket_policy(Bucket=bucket, Policy=_only_from(bucket, "203.0.113.77"))
    for node in env.CLUSTER_NODES:
        url = "%s/%s/o" % (node, bucket)
        assert requests.get(url, timeout=30).status_code == 403
        for name, value in SPOOF.items():
            spoofed = requests.get(url, timeout=30, headers={name: value})
            assert spoofed.status_code == 403, "%s sent by the client satisfied the aws:SourceIp condition" % name
        assert requests.get(url, timeout=30, headers=SPOOF).status_code == 403


def test_source_ip_condition_cannot_be_spoofed_through_the_proxy(s3, bucket):
    """Forwarding headers added by a client in front of the trusted load balancer do not change its address"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"restricted")
    s3.put_bucket_policy(Bucket=bucket, Policy=_only_from(bucket, "203.0.113.77"))
    url = "%s/%s/o" % (env.CLUSTER, bucket)
    assert requests.get(url, timeout=30).status_code == 403
    assert requests.get(url, timeout=30, headers={"X-Forwarded-For": "203.0.113.77"}).status_code == 403
    assert requests.get(url, timeout=30, headers={"X-Forwarded-For": "203.0.113.77, 203.0.113.77"}).status_code == 403


def test_source_ip_is_the_client_behind_a_trusted_proxy(s3, bucket):
    """Behind the trusted load balancer, aws:SourceIp is the client's address, not the proxy's"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"restricted")
    s3.put_bucket_policy(Bucket=bucket, Policy=_only_from(bucket, _my_address()))
    for _ in range(8):  # reaches every node behind the balancer
        assert requests.get("%s/%s/o" % (env.CLUSTER, bucket), timeout=30).content == b"restricted"
    # Directly, the peer address is the client's as well.
    assert requests.get("%s/%s/o" % (env.CLUSTER_NODES[0], bucket), timeout=30).status_code == 200
    s3.put_bucket_policy(Bucket=bucket, Policy=_only_from(bucket, "10.89.77.10"))  # the proxy's own address
    assert requests.get("%s/%s/o" % (env.CLUSTER, bucket), timeout=30).status_code == 403


def test_source_ip_through_the_console(s3, bucket, iam_user, iam_policy):
    """A user limited to one source address can work through the console from that address, and forged headers do not help from another"""
    def policy(address):
        return iam_policy({"Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Action": ["s3:*"], "Resource": ["arn:aws:s3:::*"],
            "Condition": {"IpAddress": {"aws:SourceIp": ["%s/32" % address]}}}]})

    def bucket_names(user, secret, headers=None):
        session = requests.Session()
        r = session.post(env.CLUSTER_CONSOLE + "/api/v1/login", json={"accessKey": user, "secretKey": secret}, timeout=30, headers=headers)
        if r.status_code != 204:
            return None
        r = session.get(env.CLUSTER_CONSOLE + "/api/v1/buckets", timeout=30, headers=headers)
        return [b["name"] for b in (r.json().get("buckets") or [])] if r.status_code == 200 else None

    here, here_secret = iam_user(policy(_my_address()))
    wait_for(lambda: bucket in (bucket_names(here, here_secret) or []), timeout=60, what="the bucket in the console for the allowed address")
    there, there_secret = iam_user(policy("203.0.113.77"))
    import time
    time.sleep(3)  # let the user reach every node, so a refusal is the policy's doing
    assert bucket not in (bucket_names(there, there_secret) or [])
    assert bucket not in (bucket_names(there, there_secret, headers=SPOOF) or []), "forged headers were believed by the console"


def test_source_ip_through_ftp(s3_site2, site2_bucket):
    """Over FTP, aws:SourceIp is the address of the FTP client"""
    import ftplib
    from lib.clients import mc, unique

    def user_limited_to(address):
        name, secret, pol = unique("ftp-user"), "ftp-user-secret-pw", unique("ftp-policy")
        path = "/tmp/%s.json" % pol
        with open(path, "w") as f:
            json.dump({"Version": "2012-10-17", "Statement": [{
                "Effect": "Allow", "Action": ["s3:*"], "Resource": ["arn:aws:s3:::*"],
                "Condition": {"IpAddress": {"aws:SourceIp": ["%s/32" % address]}}}]}, f)
        mc("admin", "policy", "create", "site2", pol, path)
        mc("admin", "user", "add", "site2", name, secret)
        mc("admin", "policy", "attach", "site2", pol, "--user", name)
        return name, secret, pol

    def listing(name, secret):
        f = ftplib.FTP()
        f.connect(env.SITE2_HOST, env.SITE2_FTP_PORT, timeout=30)
        try:
            f.login(name, secret)
            return " ".join(f.nlst("/"))
        except ftplib.all_errors:
            return ""
        finally:
            f.close()

    made = [user_limited_to(_my_address()), user_limited_to("203.0.113.77")]
    try:
        assert site2_bucket in listing(*made[0][:2])
        assert site2_bucket not in listing(*made[1][:2])
    finally:
        for name, _, pol in made:
            mc("admin", "user", "remove", "site2", name, check=False)
            mc("admin", "policy", "remove", "site2", pol, check=False)

