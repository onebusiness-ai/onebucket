import json

from lib.clients import s3_client, sts_client
from lib.util import expect_error

AREA = "Temporary credentials (STS AssumeRole)"


def _creds(resp):
    c = resp["Credentials"]
    return c["AccessKeyId"], c["SecretAccessKey"], c["SessionToken"]


def test_assume_role(s3, bucket, iam_user):
    """AssumeRole returns temporary credentials with the user's permissions"""
    user, secret = iam_user("readwrite")
    resp = sts_client(access_key=user, secret_key=secret).assume_role(RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt", DurationSeconds=900)
    ak, sk, tok = _creds(resp)
    assert resp["Credentials"]["Expiration"] is not None
    c = s3_client(access_key=ak, secret_key=sk, token=tok)
    c.put_object(Bucket=bucket, Key="sts", Body=b"temporary")
    assert c.get_object(Bucket=bucket, Key="sts")["Body"].read() == b"temporary"


def test_session_token_is_required(s3, bucket, iam_user):
    """Temporary credentials do not work without, or with a modified, session token"""
    user, secret = iam_user("readwrite")
    ak, sk, tok = _creds(sts_client(access_key=user, secret_key=secret).assume_role(RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt"))
    with expect_error("InvalidTokenId", "AccessDenied", "InvalidAccessKeyId"):
        s3_client(access_key=ak, secret_key=sk).list_buckets()
    with expect_error("InvalidTokenId", "AccessDenied", "InvalidAccessKeyId"):
        s3_client(access_key=ak, secret_key=sk, token=tok[:-6] + "AAAAAA").list_buckets()


def test_session_policy_restricts(s3, bucket, iam_user):
    """A session policy narrows the temporary credentials"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    user, secret = iam_user("readwrite")
    policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"],
              "Resource": ["arn:aws:s3:::%s/*" % bucket]}]}
    ak, sk, tok = _creds(sts_client(access_key=user, secret_key=secret).assume_role(
        RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt", Policy=json.dumps(policy)))
    c = s3_client(access_key=ak, secret_key=sk, token=tok)
    assert c.get_object(Bucket=bucket, Key="o")["Body"].read() == b"x"
    with expect_error("AccessDenied"):
        c.put_object(Bucket=bucket, Key="n", Body=b"x")


def test_session_policy_cannot_escalate(s3, bucket, iam_user):
    """A session policy cannot grant more than the user has"""
    user, secret = iam_user("readonly")
    policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:*"], "Resource": ["arn:aws:s3:::*"]}]}
    ak, sk, tok = _creds(sts_client(access_key=user, secret_key=secret).assume_role(
        RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt", Policy=json.dumps(policy)))
    with expect_error("AccessDenied"):
        s3_client(access_key=ak, secret_key=sk, token=tok).put_object(Bucket=bucket, Key="n", Body=b"x")


def test_assume_role_with_wrong_secret(iam_user):
    """AssumeRole with a wrong secret key is refused"""
    user, _ = iam_user("readwrite")
    with expect_error("SignatureDoesNotMatch", "AccessDenied", "InvalidClientTokenId"):
        sts_client(access_key=user, secret_key="wrong-secret-key-value").assume_role(RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt")


def test_temporary_credentials_die_with_user(s3, bucket, iam_user):
    """Temporary credentials stop working when their user is removed"""
    from lib.clients import mc
    user, secret = iam_user("readwrite")
    ak, sk, tok = _creds(sts_client(access_key=user, secret_key=secret).assume_role(RoleArn="arn:aws:iam::123456789012:role/any", RoleSessionName="rt"))
    c = s3_client(access_key=ak, secret_key=sk, token=tok)
    c.put_object(Bucket=bucket, Key="o", Body=b"x")
    mc("admin", "user", "remove", "cluster", user)
    with expect_error("AccessDenied", "InvalidAccessKeyId", "InvalidTokenId"):
        s3_client(access_key=ak, secret_key=sk, token=tok).get_object(Bucket=bucket, Key="o")
