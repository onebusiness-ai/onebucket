import json

from lib import env
from lib.clients import mc, mc_fails, s3_client, unique
from lib.util import expect_error, wait_for

AREA = "Users, groups, policies and access keys"


def _client(user, secret, token=None):
    return s3_client(access_key=user, secret_key=secret, token=token)


def _bucket_policy(bucket, actions=("s3:*",)):
    return {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": list(actions),
            "Resource": ["arn:aws:s3:::%s" % bucket, "arn:aws:s3:::%s/*" % bucket]}]}


def test_builtin_policies_exist():
    """The built-in policies are present"""
    names = {d.get("policy") for d in mc("admin", "policy", "list", "cluster")}
    assert {"readonly", "readwrite", "writeonly", "diagnostics", "consoleAdmin"} <= names


def test_user_without_policy_is_denied(s3, bucket, iam_user):
    """A new user without a policy can do nothing"""
    user, secret = iam_user()
    c = _client(user, secret)
    with expect_error("AccessDenied"):
        c.list_buckets()
    with expect_error("AccessDenied"):
        c.put_object(Bucket=bucket, Key="x", Body=b"x")


def test_readonly_policy(s3, bucket, iam_user):
    """readonly: can read and list, cannot write or delete"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"data")
    user, secret = iam_user("readonly")
    c = _client(user, secret)
    assert c.get_object(Bucket=bucket, Key="o")["Body"].read() == b"data"
    assert bucket in [b["Name"] for b in c.list_buckets()["Buckets"]]
    with expect_error("AccessDenied"):
        c.put_object(Bucket=bucket, Key="new", Body=b"x")
    with expect_error("AccessDenied"):
        c.delete_object(Bucket=bucket, Key="o")
    with expect_error("AccessDenied"):
        c.create_bucket(Bucket=unique("rt-denied"))


def test_writeonly_policy(s3, bucket, iam_user):
    """writeonly: can write, cannot read"""
    user, secret = iam_user("writeonly")
    c = _client(user, secret)
    c.put_object(Bucket=bucket, Key="w", Body=b"x")
    with expect_error("AccessDenied"):
        c.get_object(Bucket=bucket, Key="w")


def test_custom_policy_limits_to_one_bucket(s3, bucket, iam_user, iam_policy):
    """A custom policy grants one bucket only"""
    from lib.clients import remove_bucket
    other = unique("rt")
    s3.create_bucket(Bucket=other)
    try:
        user, secret = iam_user(iam_policy(_bucket_policy(bucket)))
        c = _client(user, secret)
        c.put_object(Bucket=bucket, Key="mine", Body=b"x")
        assert c.get_object(Bucket=bucket, Key="mine")["Body"].read() == b"x"
        assert [b["Name"] for b in c.list_buckets()["Buckets"]] == [bucket]
        with expect_error("AccessDenied"):
            c.put_object(Bucket=other, Key="x", Body=b"x")
        with expect_error("AccessDenied"):
            c.list_objects_v2(Bucket=other)
    finally:
        remove_bucket(s3, other)


def test_object_grant_does_not_allow_bucket_operations(s3, bucket, iam_user, iam_policy):
    """A grant on objects only does not allow deleting the bucket or changing its policy"""
    doc = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
           "Resource": ["arn:aws:s3:::%s/*" % bucket]}]}
    user, secret = iam_user(iam_policy(doc))
    c = _client(user, secret)
    c.put_object(Bucket=bucket, Key="ok", Body=b"x")
    c.delete_object(Bucket=bucket, Key="ok")
    with expect_error("AccessDenied"):
        c.delete_bucket(Bucket=bucket)
    with expect_error("AccessDenied"):
        c.put_bucket_policy(Bucket=bucket, Policy=json.dumps({"Version": "2012-10-17", "Statement": [
            {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::%s/*" % bucket]}]}))
    with expect_error("AccessDenied"):
        c.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    with expect_error("AccessDenied"):
        c.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [
            {"ID": "x", "Status": "Enabled", "Filter": {"Prefix": ""}, "Expiration": {"Days": 1}}]})
    with expect_error("AccessDenied"):
        c.list_objects_v2(Bucket=bucket)


def test_prefix_condition_on_listing(s3, bucket, iam_user, iam_policy):
    """A policy condition on s3:prefix limits listing to that prefix"""
    for k in ("home/alice/a", "home/bob/b"):
        s3.put_object(Bucket=bucket, Key=k, Body=b"x")
    doc = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:ListBucket"],
           "Resource": ["arn:aws:s3:::%s" % bucket], "Condition": {"StringLike": {"s3:prefix": ["home/alice/*"]}}}]}
    user, secret = iam_user(iam_policy(doc))
    c = _client(user, secret)
    assert [o["Key"] for o in c.list_objects_v2(Bucket=bucket, Prefix="home/alice/")["Contents"]] == ["home/alice/a"]
    with expect_error("AccessDenied"):
        c.list_objects_v2(Bucket=bucket, Prefix="home/bob/")
    with expect_error("AccessDenied"):
        c.list_objects_v2(Bucket=bucket)


def test_group_policy(s3, bucket, iam_user):
    """A user inherits the policy of their group, and loses it when removed"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    user, secret = iam_user()
    group = unique("group")
    mc("admin", "group", "add", "cluster", group, user)
    try:
        mc("admin", "policy", "attach", "cluster", "readonly", "--group", group)
        c = _client(user, secret)
        assert c.get_object(Bucket=bucket, Key="o")["Body"].read() == b"x"
        mc("admin", "group", "rm", "cluster", group, user)
        with expect_error("AccessDenied"):
            _client(user, secret).get_object(Bucket=bucket, Key="o")
    finally:
        mc("admin", "group", "rm", "cluster", group, check=False)


def test_disable_and_enable_user(s3, bucket, iam_user):
    """A disabled user is refused; enabling restores access"""
    user, secret = iam_user("readwrite")
    c = _client(user, secret)
    c.put_object(Bucket=bucket, Key="o", Body=b"x")
    mc("admin", "user", "disable", "cluster", user)
    with expect_error("AccessDenied", "InvalidAccessKeyId"):
        _client(user, secret).get_object(Bucket=bucket, Key="o")
    mc("admin", "user", "enable", "cluster", user)
    assert _client(user, secret).get_object(Bucket=bucket, Key="o")["Body"].read() == b"x"


def test_removed_user_is_refused(s3, bucket, iam_user):
    """Credentials of a removed user stop working"""
    user, secret = iam_user("readwrite")
    _client(user, secret).put_object(Bucket=bucket, Key="o", Body=b"x")
    mc("admin", "user", "remove", "cluster", user)
    with expect_error("InvalidAccessKeyId"):
        _client(user, secret).get_object(Bucket=bucket, Key="o")


def test_wrong_credentials(s3, bucket):
    """A wrong secret key and an unknown access key are refused with distinct S3 errors"""
    with expect_error("SignatureDoesNotMatch"):
        _client(env.ROOT_USER, "not-the-secret-key").list_buckets()
    with expect_error("InvalidAccessKeyId"):
        _client("unknown-access-key", "whatever-secret").list_buckets()


def test_service_account_inherits_user_policy(s3, bucket, iam_user):
    """An access key created for a user has the user's permissions"""
    user, secret = iam_user("readonly")
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    ak, sk = unique("AK").upper().replace("-", "")[:20], unique("sk") + "-secret-value"
    mc("admin", "user", "svcacct", "add", "cluster", user, "--access-key", ak, "--secret-key", sk)
    c = _client(ak, sk)
    assert c.get_object(Bucket=bucket, Key="o")["Body"].read() == b"x"
    with expect_error("AccessDenied"):
        c.put_object(Bucket=bucket, Key="n", Body=b"x")


def test_service_account_with_restricting_policy(s3, bucket, iam_user):
    """An access key with its own policy has at most the intersection with the user's policy"""
    user, secret = iam_user("readwrite")
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    path = "/tmp/%s.json" % unique("sa")
    with open(path, "w") as f:
        json.dump(_bucket_policy(bucket, ["s3:GetObject"]), f)
    ak, sk = unique("AK").upper().replace("-", "")[:20], unique("sk") + "-secret-value"
    mc("admin", "user", "svcacct", "add", "cluster", user, "--access-key", ak, "--secret-key", sk, "--policy", path)
    c = _client(ak, sk)
    assert c.get_object(Bucket=bucket, Key="o")["Body"].read() == b"x"
    with expect_error("AccessDenied"):
        c.put_object(Bucket=bucket, Key="n", Body=b"x")
    mc("admin", "user", "svcacct", "disable", "cluster", ak)
    with expect_error("AccessDenied", "InvalidAccessKeyId"):
        _client(ak, sk).get_object(Bucket=bucket, Key="o")
    mc("admin", "user", "svcacct", "rm", "cluster", ak)


def test_service_account_cannot_exceed_parent(s3, bucket, iam_user):
    """An access key cannot be given more rights than its user has (CVE-2025-62506 class)"""
    user, secret = iam_user("readonly")
    path = "/tmp/%s.json" % unique("sa")
    with open(path, "w") as f:
        json.dump(_bucket_policy(bucket, ["s3:*"]), f)
    ak, sk = unique("AK").upper().replace("-", "")[:20], unique("sk") + "-secret-value"
    mc("admin", "user", "svcacct", "add", "cluster", user, "--access-key", ak, "--secret-key", sk, "--policy", path)
    with expect_error("AccessDenied"):
        _client(ak, sk).put_object(Bucket=bucket, Key="escalated", Body=b"x")


def test_non_admin_cannot_use_admin_api(iam_user):
    """A user with only S3 rights cannot call the admin API"""
    user, secret = iam_user("readwrite")
    alias = unique("alias")
    mc("alias", "set", alias, env.CLUSTER, user, secret)
    try:
        mc_fails("admin", "user", "list", alias)
        mc_fails("admin", "user", "add", alias, unique("u"), "some-long-password")
        mc_fails("admin", "policy", "attach", alias, "consoleAdmin", "--user", user)
        mc_fails("admin", "config", "get", alias, "region")
    finally:
        mc("alias", "rm", alias, check=False)


def test_policy_change_takes_effect(s3, bucket, iam_user):
    """Detaching a policy removes access without recreating the user"""
    user, secret = iam_user("readwrite")
    c = _client(user, secret)
    c.put_object(Bucket=bucket, Key="o", Body=b"x")
    mc("admin", "policy", "detach", "cluster", "readwrite", "--user", user)

    def denied():
        try:
            _client(user, secret).get_object(Bucket=bucket, Key="o")
            return False
        except Exception:
            return True
    wait_for(denied, timeout=20, what="policy detach to take effect")


def test_user_listing_and_info(iam_user):
    """Users are listed with their status and policy"""
    user, _ = iam_user("readonly")
    listed = {d.get("accessKey"): d for d in mc("admin", "user", "list", "cluster")}
    assert user in listed and listed[user]["userStatus"] == "enabled"
    info = mc("admin", "user", "info", "cluster", user)[0]
    assert "readonly" in info.get("policyName", "")
