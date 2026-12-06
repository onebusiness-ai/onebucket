import os
import subprocess

import requests

from lib.clients import mc, unique
from lib.util import data, md5hex

AREA = "Command-line client (mc)"


def _write(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)


def test_copy_cat_stat(bucket):
    """cp uploads, cat reads back, stat shows size and metadata"""
    body = data(250000, seed="mc")
    _write("/tmp/mc/one.bin", body)
    mc("cp", "/tmp/mc/one.bin", "cluster/%s/dir/one.bin" % bucket, "--attr", "purpose=regression")
    out = subprocess.run(["mc", "cat", "cluster/%s/dir/one.bin" % bucket], capture_output=True, timeout=60).stdout
    assert md5hex(out) == md5hex(body)
    stat = mc("stat", "cluster/%s/dir/one.bin" % bucket)[0]
    assert stat["size"] == 250000 and "purpose" in str(stat).lower()


def test_ls_find_du(s3, bucket):
    """ls, find and du report the bucket contents"""
    for k, size in (("a/1.txt", 10), ("a/2.log", 20), ("b/3.txt", 30)):
        s3.put_object(Bucket=bucket, Key=k, Body=b"x" * size)
    listed = [d["key"] for d in mc("ls", "--recursive", "cluster/" + bucket)]
    assert sorted(listed) == ["a/1.txt", "a/2.log", "b/3.txt"]
    found = [d["key"] for d in mc("find", "cluster/" + bucket, "--name", "*.txt")]
    assert len(found) == 2 and all(k.endswith(".txt") for k in found)
    du = mc("du", "cluster/" + bucket)[-1]
    assert du["size"] == 60 and du["objects"] == 3


def test_mirror_and_diff(bucket):
    """mirror copies a directory tree; diff then reports no differences"""
    root = "/tmp/mc/%s" % unique("tree")
    files = {"x.bin": data(1000), "sub/y.bin": data(2000), "sub/deep/z.bin": data(3000)}
    for name, body in files.items():
        _write(os.path.join(root, name), body)
    mc("mirror", root, "cluster/%s/mirrored" % bucket)
    assert not mc("diff", root, "cluster/%s/mirrored" % bucket)
    back = root + "-back"
    mc("mirror", "cluster/%s/mirrored" % bucket, back)
    for name, body in files.items():
        with open(os.path.join(back, name), "rb") as f:
            assert f.read() == body


def test_pipe_and_rm(bucket):
    """pipe uploads from standard input; rm --recursive empties a prefix"""
    proc = subprocess.run(["mc", "pipe", "cluster/%s/piped/in.txt" % bucket], input=b"from stdin", capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert subprocess.run(["mc", "cat", "cluster/%s/piped/in.txt" % bucket], capture_output=True, timeout=60).stdout == b"from stdin"
    mc("rm", "--recursive", "--force", "cluster/%s/piped" % bucket)
    assert not mc("ls", "--recursive", "cluster/%s/piped" % bucket)


def test_share_download_link(s3, bucket):
    """share download produces a link that works without credentials"""
    s3.put_object(Bucket=bucket, Key="shared.txt", Body=b"shared")
    doc = mc("share", "download", "--expire", "1h", "cluster/%s/shared.txt" % bucket)[0]
    r = requests.get(doc["share"], timeout=30)
    assert r.status_code == 200 and r.content == b"shared"


def test_bucket_commands(s3):
    """mb, version enable, tag set, anonymous set and rb work"""
    name = unique("rt-mc")
    mc("mb", "cluster/" + name)
    try:
        mc("version", "enable", "cluster/" + name)
        assert s3.get_bucket_versioning(Bucket=name)["Status"] == "Enabled"
        mc("tag", "set", "cluster/" + name, "owner=regression")
        assert s3.get_bucket_tagging(Bucket=name)["TagSet"] == [{"Key": "owner", "Value": "regression"}]
        mc("anonymous", "set", "download", "cluster/" + name)
        s3.put_object(Bucket=name, Key="pub", Body=b"x")
        from lib import env
        assert requests.get("%s/%s/pub" % (env.CLUSTER, name), timeout=30).status_code == 200
        mc("anonymous", "set", "none", "cluster/" + name)
    finally:
        mc("rb", "--force", "cluster/" + name)
    assert name not in [b["Name"] for b in s3.list_buckets()["Buckets"]]


def test_large_upload_uses_multipart(s3, bucket):
    """A 70 MiB file is uploaded in parts and is intact"""
    body = data(70 * 1024 * 1024, seed="mc-big")
    _write("/tmp/mc/big.bin", body)
    mc("cp", "/tmp/mc/big.bin", "cluster/%s/big.bin" % bucket, timeout=600)
    head = s3.head_object(Bucket=bucket, Key="big.bin")
    assert head["ContentLength"] == len(body) and "-" in head["ETag"]
    mc("cp", "cluster/%s/big.bin" % bucket, "/tmp/mc/big.back", timeout=600)
    with open("/tmp/mc/big.back", "rb") as f:
        assert md5hex(f.read()) == md5hex(body)


def test_undo_with_versions(s3, versioned_bucket):
    """ls --versions shows history and rm --versions removes it"""
    for i in range(3):
        s3.put_object(Bucket=versioned_bucket, Key="doc", Body=str(i).encode())
    assert len(mc("ls", "--versions", "cluster/%s/doc" % versioned_bucket)) == 3
    mc("rm", "--versions", "--force", "cluster/%s/doc" % versioned_bucket)
    assert not s3.list_object_versions(Bucket=versioned_bucket).get("Versions")
