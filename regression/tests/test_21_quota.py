import time

import pytest

from lib.clients import mc
from lib.util import data

AREA = "Bucket quota"


def test_quota_is_stored(s3, bucket):
    """A bucket quota can be set, read and cleared"""
    mc("quota", "set", "cluster/" + bucket, "--size", "5MiB")
    info = mc("quota", "info", "cluster/" + bucket)[0]
    assert info.get("quota") == 5 * 1024 * 1024
    mc("quota", "clear", "cluster/" + bucket)
    assert not mc("quota", "info", "cluster/" + bucket)[0].get("quota")


def test_quota_is_enforced(s3, bucket):
    """Uploads are refused once the bucket is over its quota"""
    mc("quota", "set", "cluster/" + bucket, "--size", "2MiB")
    body = data(700 * 1024)
    deadline, refused, i = time.time() + 240, None, 0
    while time.time() < deadline and refused is None:
        try:
            s3.put_object(Bucket=bucket, Key="q/%04d" % i, Body=body)
            i += 1
            if i > 3:
                time.sleep(3)  # usage is accounted by the background scanner
        except Exception as e:
            refused = str(e)
    assert refused and "quota" in refused.lower(), "uploads were never refused (%d accepted): %s" % (i, refused)
    assert i >= 2, "the first uploads, under the quota, must be accepted"
