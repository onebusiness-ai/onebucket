import pytest

from lib import env
from lib.clients import mc, remove_bucket, unique
from lib.util import data, wait_for

AREA = "Bucket replication"


@pytest.fixture
def replicated(s3, s3_site2):
    """A versioned bucket on the cluster replicating to a versioned bucket on the second site."""
    src, dst = unique("rt-src"), unique("rt-dst")
    for client, name in ((s3, src), (s3_site2, dst)):
        client.create_bucket(Bucket=name)
        client.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
    remote = "http://%s:%s@site2:9000/%s" % (env.SITE2_USER, env.SITE2_PASSWORD, dst)
    mc("replicate", "add", "cluster/" + src, "--remote-bucket", remote,
       "--replicate", "delete,delete-marker,existing-objects,metadata-sync")
    yield src, dst
    mc("replicate", "rm", "cluster/" + src, "--all", "--force", check=False)
    remove_bucket(s3, src)
    remove_bucket(s3_site2, dst)


def _replicated(s3_site2, dst, key, body=None):
    def check():
        got = s3_site2.get_object(Bucket=dst, Key=key)
        return body is None or got["Body"].read() == body
    return wait_for(check, timeout=90, what="%s to appear on the second site" % key)


def test_replication_configuration(s3, replicated):
    """The replication rule is stored on the source bucket"""
    src, _ = replicated
    rules = s3.get_bucket_replication(Bucket=src)["ReplicationConfiguration"]["Rules"]
    assert len(rules) == 1 and rules[0]["Status"] == "Enabled"


def test_objects_replicate(s3, s3_site2, replicated):
    """New objects appear on the target with the same content, version id and metadata"""
    src, dst = replicated
    body = data(400000, seed="repl")
    put = s3.put_object(Bucket=src, Key="doc.bin", Body=body, Metadata={"origin": "cluster"}, ContentType="application/x-repl",
                        Tagging="team=storage")
    _replicated(s3_site2, dst, "doc.bin", body)
    head = s3_site2.head_object(Bucket=dst, Key="doc.bin")
    assert head["VersionId"] == put["VersionId"]
    assert head["Metadata"] == {"origin": "cluster"} and head["ContentType"] == "application/x-repl"
    assert head.get("ReplicationStatus") == "REPLICA"
    assert s3_site2.get_object_tagging(Bucket=dst, Key="doc.bin")["TagSet"] == [{"Key": "team", "Value": "storage"}]
    wait_for(lambda: s3.head_object(Bucket=src, Key="doc.bin").get("ReplicationStatus") == "COMPLETED",
             timeout=60, what="source status COMPLETED")


def test_multipart_objects_replicate(s3, s3_site2, replicated):
    """A multipart object replicates intact"""
    src, dst = replicated
    parts = [data(5 * 1024 * 1024, seed="r1"), data(2 * 1024 * 1024, seed="r2")]
    up = s3.create_multipart_upload(Bucket=src, Key="big")["UploadId"]
    done = [{"PartNumber": n, "ETag": s3.upload_part(Bucket=src, Key="big", UploadId=up, PartNumber=n, Body=b)["ETag"]}
            for n, b in enumerate(parts, 1)]
    s3.complete_multipart_upload(Bucket=src, Key="big", UploadId=up, MultipartUpload={"Parts": done})
    _replicated(s3_site2, dst, "big", b"".join(parts))


def test_encrypted_objects_replicate(s3, s3_site2, replicated):
    """An SSE-S3 object replicates and is encrypted on the target"""
    src, dst = replicated
    body = data(100000, seed="enc-repl")
    s3.put_object(Bucket=src, Key="secret", Body=body, ServerSideEncryption="AES256")
    _replicated(s3_site2, dst, "secret", body)
    assert s3_site2.head_object(Bucket=dst, Key="secret").get("ServerSideEncryption") == "AES256"


def test_delete_markers_replicate(s3, s3_site2, replicated):
    """Deleting on the source hides the object on the target too"""
    src, dst = replicated
    s3.put_object(Bucket=src, Key="gone", Body=b"x")
    _replicated(s3_site2, dst, "gone", b"x")
    s3.delete_object(Bucket=src, Key="gone")

    def hidden():
        try:
            s3_site2.head_object(Bucket=dst, Key="gone")
            return False
        except Exception:
            return True
    wait_for(hidden, timeout=90, what="the delete marker to replicate")
    assert len(s3_site2.list_object_versions(Bucket=dst, Prefix="gone").get("DeleteMarkers", [])) == 1


def test_version_deletes_replicate(s3, s3_site2, replicated):
    """Permanently deleting a version on the source removes it on the target"""
    src, dst = replicated
    v = s3.put_object(Bucket=src, Key="purge", Body=b"x")["VersionId"]
    _replicated(s3_site2, dst, "purge", b"x")
    s3.delete_object(Bucket=src, Key="purge", VersionId=v)
    wait_for(lambda: not s3_site2.list_object_versions(Bucket=dst, Prefix="purge").get("Versions"),
             timeout=90, what="the version delete to replicate")


def test_tag_changes_replicate(s3, s3_site2, replicated):
    """Changing tags on the source updates the target"""
    src, dst = replicated
    s3.put_object(Bucket=src, Key="tagged", Body=b"x")
    _replicated(s3_site2, dst, "tagged", b"x")
    s3.put_object_tagging(Bucket=src, Key="tagged", Tagging={"TagSet": [{"Key": "state", "Value": "reviewed"}]})
    wait_for(lambda: s3_site2.get_object_tagging(Bucket=dst, Key="tagged")["TagSet"] == [{"Key": "state", "Value": "reviewed"}],
             timeout=90, what="the tag change to replicate")


def test_existing_objects_replicate_after_resync(s3, s3_site2):
    """Objects written before replication was configured are copied by a resync"""
    src, dst = unique("rt-src"), unique("rt-dst")
    try:
        for client, name in ((s3, src), (s3_site2, dst)):
            client.create_bucket(Bucket=name)
            client.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
        s3.put_object(Bucket=src, Key="early", Body=b"before replication")
        remote = "http://%s:%s@site2:9000/%s" % (env.SITE2_USER, env.SITE2_PASSWORD, dst)
        mc("replicate", "add", "cluster/" + src, "--remote-bucket", remote, "--replicate", "existing-objects,delete,delete-marker")
        arn = s3.get_bucket_replication(Bucket=src)["ReplicationConfiguration"]["Rules"][0]["Destination"]["Bucket"]
        mc("replicate", "resync", "start", "cluster/" + src, "--remote-bucket", arn, check=False)
        _replicated(s3_site2, dst, "early", b"before replication")
    finally:
        mc("replicate", "rm", "cluster/" + src, "--all", "--force", check=False)
        remove_bucket(s3, src)
        remove_bucket(s3_site2, dst)


def test_replication_status_command(replicated, s3):
    """Replication status is reported"""
    src, _ = replicated
    s3.put_object(Bucket=src, Key="s", Body=b"x")
    assert mc("replicate", "status", "cluster/" + src)
