"""Fill the upstream MinIO deployment that OneBucket will be started on.

Writes reports/raw/upgrade-manifest.json: everything the upgrade tests check
after OneBucket has taken over the drives.

usage: python -m lib.upgrade_seed
"""
import datetime
import hashlib
import json
import os

from . import env
from .clients import mc, s3_client
from .util import data

USER, USER_SECRET = "upgrade-user", "upgrade-user-secret-pw"
SVC_KEY, SVC_SECRET = "upgradesvcaccount", "upgrade-svc-secret-pw"
GROUP, GROUP_USER, GROUP_USER_SECRET = "upgrade-readers", "upgrade-reader", "upgrade-reader-secret-pw"
POLICY = "upgrade-plain-rw"


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    s3 = s3_client(env.LEGACY, env.LEGACY_USER, env.LEGACY_PASSWORD)
    mc("alias", "set", "legacy", env.LEGACY, env.LEGACY_USER, env.LEGACY_PASSWORD)
    info = mc("admin", "info", "legacy")[0]["info"]
    m = {"upstream_version": os.environ.get("UPSTREAM_REF", "RELEASE.2025-10-15T17-29-55Z") + ", built from source", "objects": [], "versions": {}}

    def put(bucket, key, body, **kw):
        r = s3.put_object(Bucket=bucket, Key=key, Body=body, **kw)
        m["objects"].append({"bucket": bucket, "key": key, "md5": md5(body), "size": len(body),
                             "etag": r["ETag"], "version": r.get("VersionId"),
                             "metadata": kw.get("Metadata", {}), "content_type": kw.get("ContentType")})
        return r

    # Plain bucket: small (stored inline), large, multipart, unusual keys, metadata, tags.
    s3.create_bucket(Bucket="up-plain")
    put("up-plain", "small.txt", b"hello from upstream", ContentType="text/plain", Metadata={"origin": "upstream", "case": "inline"})
    put("up-plain", "large.bin", data(6 * 1024 * 1024, seed="up-large"))
    put("up-plain", "dir/sub dir/ключ-键.txt", data(70000, seed="up-unicode"))
    # With its own client: after an empty upload this SDK version misreads the
    # next response on the same connection (the server's replies are correct).
    r = s3_client(env.LEGACY, env.LEGACY_USER, env.LEGACY_PASSWORD).put_object(Bucket="up-plain", Key="empty", Body=b"")
    m["objects"].append({"bucket": "up-plain", "key": "empty", "md5": md5(b""), "size": 0, "etag": r["ETag"],
                         "version": None, "metadata": {}, "content_type": None})
    for i in range(120):
        put("up-plain", "many/%04d" % i, b"n%d" % i)
    s3.put_object_tagging(Bucket="up-plain", Key="small.txt", Tagging={"TagSet": [{"Key": "team", "Value": "storage"}]})
    parts_body = [data(5 * 1024 * 1024, seed="up-p1"), data(5 * 1024 * 1024, seed="up-p2"), data(1024 * 1024, seed="up-p3")]
    up = s3.create_multipart_upload(Bucket="up-plain", Key="multipart.bin", Metadata={"kind": "multipart"})
    parts = []
    for n, body in enumerate(parts_body, 1):
        r = s3.upload_part(Bucket="up-plain", Key="multipart.bin", UploadId=up["UploadId"], PartNumber=n, Body=body)
        parts.append({"PartNumber": n, "ETag": r["ETag"]})
    r = s3.complete_multipart_upload(Bucket="up-plain", Key="multipart.bin", UploadId=up["UploadId"], MultipartUpload={"Parts": parts})
    whole = b"".join(parts_body)
    m["objects"].append({"bucket": "up-plain", "key": "multipart.bin", "md5": md5(whole), "size": len(whole), "etag": r["ETag"],
                         "version": None, "metadata": {"kind": "multipart"}, "content_type": None})
    m["multipart"] = {"bucket": "up-plain", "key": "multipart.bin", "etag": r["ETag"], "part2_md5": md5(parts_body[1])}
    # An upload left unfinished.
    pending = s3.create_multipart_upload(Bucket="up-plain", Key="unfinished.bin")
    s3.upload_part(Bucket="up-plain", Key="unfinished.bin", UploadId=pending["UploadId"], PartNumber=1, Body=parts_body[0])
    m["pending_upload"] = {"bucket": "up-plain", "key": "unfinished.bin", "upload_id": pending["UploadId"],
                           "part1_md5": md5(parts_body[0]), "part2_md5": md5(parts_body[1])}

    # Bucket configuration.
    s3.put_bucket_tagging(Bucket="up-plain", Tagging={"TagSet": [{"Key": "env", "Value": "legacy"}]})
    s3.put_bucket_lifecycle_configuration(Bucket="up-plain", LifecycleConfiguration={"Rules": [
        {"ID": "expire-tmp", "Status": "Enabled", "Filter": {"Prefix": "tmp/"}, "Expiration": {"Days": 30}}]})
    mc("quota", "set", "legacy/up-plain", "--size", "1GiB")
    s3.create_bucket(Bucket="up-public")
    put("up-public", "pub/readme.txt", b"anyone may read this")
    put("up-public", "private/secret.txt", b"not this")
    s3.put_bucket_policy(Bucket="up-public", Policy=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::up-public/pub/*"]}]}))

    # Versions and delete markers.
    s3.create_bucket(Bucket="up-versioned")
    s3.put_bucket_versioning(Bucket="up-versioned", VersioningConfiguration={"Status": "Enabled"})
    chain = []
    for i in range(3):
        body = b"version %d of the object" % i
        chain.append({"id": put("up-versioned", "doc.txt", body)["VersionId"], "md5": md5(body)})
    put("up-versioned", "gone.txt", b"deleted later")
    marker = s3.delete_object(Bucket="up-versioned", Key="gone.txt")["VersionId"]
    m["versions"] = {"bucket": "up-versioned", "key": "doc.txt", "chain": chain, "deleted_key": "gone.txt", "delete_marker": marker}

    # Object lock.
    s3.create_bucket(Bucket="up-locked", ObjectLockEnabledForBucket=True)
    until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)
    v = put("up-locked", "retained.txt", b"under compliance retention", ObjectLockMode="COMPLIANCE", ObjectLockRetainUntilDate=until)["VersionId"]
    h = put("up-locked", "held.txt", b"under legal hold", ObjectLockLegalHoldStatus="ON")["VersionId"]
    m["locked"] = {"bucket": "up-locked", "retained": {"key": "retained.txt", "version": v}, "held": {"key": "held.txt", "version": h}}

    # Encryption: bucket default (SSE-S3), and an SSE-KMS object.
    s3.create_bucket(Bucket="up-encrypted")
    s3.put_bucket_encryption(Bucket="up-encrypted", ServerSideEncryptionConfiguration={
        "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
    put("up-encrypted", "default.bin", data(300000, seed="up-enc"))
    put("up-encrypted", "kms.bin", data(2 * 1024 * 1024, seed="up-kms"), ServerSideEncryption="aws:kms")
    m["encrypted"] = {"bucket": "up-encrypted", "sse_s3": "default.bin", "sse_kms": "kms.bin"}

    # Identity: a policy, a user with it, a service account of that user, a group.
    path = "/tmp/%s.json" % POLICY
    with open(path, "w") as f:
        json.dump({"Version": "2012-10-17", "Statement": [
            {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:ListBucket"],
             "Resource": ["arn:aws:s3:::up-plain", "arn:aws:s3:::up-plain/*"]}]}, f)
    mc("admin", "policy", "create", "legacy", POLICY, path)
    mc("admin", "user", "add", "legacy", USER, USER_SECRET)
    mc("admin", "policy", "attach", "legacy", POLICY, "--user", USER)
    mc("admin", "user", "svcacct", "add", "legacy", USER, "--access-key", SVC_KEY, "--secret-key", SVC_SECRET)
    mc("admin", "user", "add", "legacy", GROUP_USER, GROUP_USER_SECRET)
    mc("admin", "group", "add", "legacy", GROUP, GROUP_USER)
    mc("admin", "policy", "attach", "legacy", "readonly", "--group", GROUP)
    mc("admin", "user", "add", "legacy", "upgrade-disabled", "upgrade-disabled-secret-pw")
    mc("admin", "user", "disable", "legacy", "upgrade-disabled")
    # A stored configuration setting.
    mc("admin", "config", "set", "legacy", "api", "cors_allow_origin=https://upgrade.example.org")
    m["iam"] = {"policy": POLICY, "user": [USER, USER_SECRET], "svc": [SVC_KEY, SVC_SECRET],
                "group": GROUP, "group_user": [GROUP_USER, GROUP_USER_SECRET], "disabled": ["upgrade-disabled", "upgrade-disabled-secret-pw"]}
    m["buckets"] = sorted(b["Name"] for b in s3.list_buckets()["Buckets"])

    os.makedirs(env.REPORTS, exist_ok=True)
    with open(env.UPGRADE_MANIFEST, "w") as f:
        json.dump(m, f, indent=1)
    print("seeded upstream MinIO %s: %d objects in %d buckets" % (m["upstream_version"], len(m["objects"]), len(m["buckets"])))


if __name__ == "__main__":
    main()
