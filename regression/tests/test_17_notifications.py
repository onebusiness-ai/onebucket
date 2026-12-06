import urllib.parse

import pytest
import requests

from lib import env
from lib.util import expect_error, wait_for

AREA = "Bucket notifications"


def _events(bucket):
    out = []
    for doc in requests.get(env.WEBHOOK + "/events", timeout=10).json():
        for rec in doc.get("Records", []):
            if rec["s3"]["bucket"]["name"] == bucket:
                out.append((rec["eventName"], urllib.parse.unquote_plus(rec["s3"]["object"]["key"])))
    return out


def _configure(s3, bucket, events, rules=None):
    cfg = {"QueueArn": env.WEBHOOK_ARN, "Events": events}
    if rules:
        cfg["Filter"] = {"Key": {"FilterRules": rules}}
    s3.put_bucket_notification_configuration(Bucket=bucket, NotificationConfiguration={"QueueConfigurations": [cfg]})


def test_configuration_roundtrip(s3, bucket):
    """A notification configuration is stored and returned"""
    _configure(s3, bucket, ["s3:ObjectCreated:*"], [{"Name": "suffix", "Value": ".jpg"}])
    got = s3.get_bucket_notification_configuration(Bucket=bucket)["QueueConfigurations"][0]
    assert got["QueueArn"] == env.WEBHOOK_ARN and got["Events"] == ["s3:ObjectCreated:*"]


def test_unknown_target_is_rejected(s3, bucket):
    """A configuration naming an unknown target is rejected"""
    with expect_error("InvalidArgument"):
        s3.put_bucket_notification_configuration(Bucket=bucket, NotificationConfiguration={"QueueConfigurations": [
            {"QueueArn": "arn:minio:sqs::DOESNOTEXIST:webhook", "Events": ["s3:ObjectCreated:*"]}]})


def test_create_and_delete_events(s3, bucket):
    """Upload, copy, multipart completion and delete each send an event to the webhook"""
    _configure(s3, bucket, ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"])
    s3.put_object(Bucket=bucket, Key="a b/put.txt", Body=b"x")
    s3.copy_object(Bucket=bucket, Key="copy.txt", CopySource={"Bucket": bucket, "Key": "a b/put.txt"})
    up = s3.create_multipart_upload(Bucket=bucket, Key="mp.bin")["UploadId"]
    etag = s3.upload_part(Bucket=bucket, Key="mp.bin", UploadId=up, PartNumber=1, Body=b"part")["ETag"]
    s3.complete_multipart_upload(Bucket=bucket, Key="mp.bin", UploadId=up, MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": etag}]})
    s3.delete_object(Bucket=bucket, Key="copy.txt")
    expected = {("s3:ObjectCreated:Put", "a b/put.txt"), ("s3:ObjectCreated:Copy", "copy.txt"),
                ("s3:ObjectCreated:CompleteMultipartUpload", "mp.bin"), ("s3:ObjectRemoved:Delete", "copy.txt")}
    wait_for(lambda: expected <= set(_events(bucket)), timeout=60, what="all four events at the webhook")


def test_event_filter(s3, bucket):
    """Prefix and suffix filters select which objects produce events"""
    _configure(s3, bucket, ["s3:ObjectCreated:*"], [{"Name": "prefix", "Value": "images/"}, {"Name": "suffix", "Value": ".jpg"}])
    s3.put_object(Bucket=bucket, Key="images/cat.jpg", Body=b"x")
    s3.put_object(Bucket=bucket, Key="images/notes.txt", Body=b"x")
    s3.put_object(Bucket=bucket, Key="other/dog.jpg", Body=b"x")
    s3.put_object(Bucket=bucket, Key="images/last.jpg", Body=b"x")
    wait_for(lambda: {k for _, k in _events(bucket)} >= {"images/cat.jpg", "images/last.jpg"}, timeout=60,
             what="events for both matching uploads")
    import time
    time.sleep(3)  # events are delivered asynchronously; give a wrong one time to arrive
    assert {k for _, k in _events(bucket)} == {"images/cat.jpg", "images/last.jpg"}


def test_event_content(s3, bucket):
    """An event carries bucket, key, size, ETag and the source of the request"""
    _configure(s3, bucket, ["s3:ObjectCreated:Put"])
    etag = s3.put_object(Bucket=bucket, Key="detail", Body=b"12345")["ETag"].strip('"')

    def find():
        for doc in requests.get(env.WEBHOOK + "/events", timeout=10).json():
            for rec in doc.get("Records", []):
                if rec["s3"]["bucket"]["name"] == bucket:
                    return rec
    rec = wait_for(find, timeout=60, what="the event")
    assert rec["eventSource"] == "minio:s3" and rec["s3"]["object"]["size"] == 5
    assert rec["s3"]["object"]["eTag"] == etag and rec["awsRegion"] in ("", "us-east-1")


def test_removing_configuration_stops_events(s3, bucket):
    """After the configuration is removed no more events are sent"""
    _configure(s3, bucket, ["s3:ObjectCreated:*"])
    s3.put_object(Bucket=bucket, Key="before", Body=b"x")
    wait_for(lambda: _events(bucket), timeout=60, what="the first event")
    s3.put_bucket_notification_configuration(Bucket=bucket, NotificationConfiguration={})
    s3.put_object(Bucket=bucket, Key="after", Body=b"x")
    import time
    time.sleep(5)
    assert "after" not in {k for _, k in _events(bucket)}
