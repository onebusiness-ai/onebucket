from lib.util import expect_error

AREA = "Object tagging"


def test_put_get_delete_tags(s3, bucket):
    """Object tags can be set, read and deleted"""
    s3.put_object(Bucket=bucket, Key="t", Body=b"x")
    s3.put_object_tagging(Bucket=bucket, Key="t", Tagging={"TagSet": [{"Key": "a", "Value": "1"}, {"Key": "b", "Value": "2"}]})
    tags = {t["Key"]: t["Value"] for t in s3.get_object_tagging(Bucket=bucket, Key="t")["TagSet"]}
    assert tags == {"a": "1", "b": "2"}
    s3.delete_object_tagging(Bucket=bucket, Key="t")
    assert s3.get_object_tagging(Bucket=bucket, Key="t")["TagSet"] == []


def test_tags_at_upload(s3, bucket):
    """Tags given at upload are stored and counted on GET"""
    s3.put_object(Bucket=bucket, Key="t", Body=b"x", Tagging="project=onebucket&stage=test")
    tags = {t["Key"]: t["Value"] for t in s3.get_object_tagging(Bucket=bucket, Key="t")["TagSet"]}
    assert tags == {"project": "onebucket", "stage": "test"}
    assert s3.get_object(Bucket=bucket, Key="t").get("TagCount") == 2


def test_more_than_ten_tags_rejected(s3, bucket):
    """More than 10 tags on an object are rejected"""
    s3.put_object(Bucket=bucket, Key="t", Body=b"x")
    with expect_error("BadRequest", "InvalidTag", "InvalidArgument"):
        s3.put_object_tagging(Bucket=bucket, Key="t",
                              Tagging={"TagSet": [{"Key": "k%d" % i, "Value": "v"} for i in range(11)]})


def test_tags_per_version(s3, versioned_bucket):
    """Tags belong to a version"""
    v1 = s3.put_object(Bucket=versioned_bucket, Key="t", Body=b"1")["VersionId"]
    v2 = s3.put_object(Bucket=versioned_bucket, Key="t", Body=b"2")["VersionId"]
    s3.put_object_tagging(Bucket=versioned_bucket, Key="t", VersionId=v1, Tagging={"TagSet": [{"Key": "v", "Value": "one"}]})
    assert s3.get_object_tagging(Bucket=versioned_bucket, Key="t", VersionId=v1)["TagSet"] == [{"Key": "v", "Value": "one"}]
    assert s3.get_object_tagging(Bucket=versioned_bucket, Key="t", VersionId=v2)["TagSet"] == []


def test_tags_survive_copy(s3, bucket):
    """CopyObject copies tags by default and replaces them on request"""
    s3.put_object(Bucket=bucket, Key="src", Body=b"x", Tagging="a=1")
    s3.copy_object(Bucket=bucket, Key="same", CopySource={"Bucket": bucket, "Key": "src"})
    assert s3.get_object_tagging(Bucket=bucket, Key="same")["TagSet"] == [{"Key": "a", "Value": "1"}]
    s3.copy_object(Bucket=bucket, Key="new", CopySource={"Bucket": bucket, "Key": "src"},
                   TaggingDirective="REPLACE", Tagging="b=2")
    assert s3.get_object_tagging(Bucket=bucket, Key="new")["TagSet"] == [{"Key": "b", "Value": "2"}]


def test_tagging_missing_object(s3, bucket):
    """Tagging a missing object returns NoSuchKey"""
    with expect_error("NoSuchKey"):
        s3.put_object_tagging(Bucket=bucket, Key="missing", Tagging={"TagSet": [{"Key": "a", "Value": "1"}]})
