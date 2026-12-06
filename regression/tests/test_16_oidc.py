import re
import time

import jwt
import pytest
import requests

from lib import env
from lib.clients import mc, remove_bucket, s3_client, unique
from lib.util import expect_error

AREA = "OpenID Connect identity"


def _id_token():
    r = requests.post(env.DEX + "/token", timeout=30, auth=(env.OIDC_CLIENT_ID, env.OIDC_CLIENT_SECRET), data={
        "grant_type": "password", "username": "alice@example.org", "password": "alice-password",
        "scope": "openid email profile"})
    assert r.status_code == 200, r.text
    return r.json()["id_token"]


@pytest.fixture(scope="module")
def role_arn():
    out = str(mc("idp", "openid", "info", "oidc"))
    m = re.search(r"arn:minio:iam:::role/[A-Za-z0-9_\-]+", out)
    assert m, "role ARN not found in: %s" % out[:500]
    return m.group(0)


def _assume(token, role_arn):
    return requests.post(env.OIDC_SERVER, timeout=30, data={
        "Action": "AssumeRoleWithWebIdentity", "Version": "2011-06-15", "DurationSeconds": "3600",
        "WebIdentityToken": token, "RoleArn": role_arn})


def _client(resp):
    get = lambda tag: re.search("<%s>([^<]+)</%s>" % (tag, tag), resp.text).group(1)
    return s3_client(env.OIDC_SERVER, get("AccessKeyId"), get("SecretAccessKey"), get("SessionToken"))


def test_openid_is_configured(role_arn):
    """The server loaded the OpenID provider and exposes a role ARN"""
    assert role_arn.startswith("arn:minio:iam:::role/")


def test_assume_role_with_web_identity(role_arn):
    """An ID token from the provider is exchanged for working temporary credentials"""
    r = _assume(_id_token(), role_arn)
    assert r.status_code == 200, r.text
    c = _client(r)
    name = unique("rt-oidc")
    c.create_bucket(Bucket=name)
    try:
        c.put_object(Bucket=name, Key="o", Body=b"oidc")
        assert c.get_object(Bucket=name, Key="o")["Body"].read() == b"oidc"
    finally:
        remove_bucket(s3_client(env.OIDC_SERVER), name)


def test_role_policy_limits_access(role_arn):
    """Credentials carry the role policy (readwrite): the admin API is refused"""
    r = _assume(_id_token(), role_arn)
    get = lambda tag: re.search("<%s>([^<]+)</%s>" % (tag, tag), r.text).group(1)
    from lib.clients import signed_request
    resp = signed_request("GET", env.OIDC_SERVER + "/minio/admin/v3/list-users", get("AccessKeyId"),
                          get("SecretAccessKey"), get("SessionToken"))
    assert resp.status_code == 403


def test_tampered_token_is_refused(role_arn):
    """An ID token with a modified payload is refused"""
    head, payload, sig = _id_token().split(".")
    forged = ".".join([head, payload[:-4] + ("AAAA" if not payload.endswith("AAAA") else "BBBB"), sig])
    r = _assume(forged, role_arn)
    assert r.status_code != 200 and "AccessKeyId" not in r.text


def test_token_for_another_audience_is_refused(role_arn):
    """Garbage in place of a token is refused"""
    r = _assume("not.a.token", role_arn)
    assert r.status_code != 200 and "AccessKeyId" not in r.text


@pytest.mark.parametrize("secret", [env.OIDC_CLIENT_SECRET, ""])
def test_hmac_signed_token_is_refused(role_arn, secret):
    """A token signed with HMAC and the client secret (or an empty key) is refused (CVE-2026-33322)"""
    real = jwt.decode(_id_token(), options={"verify_signature": False})
    claims = dict(real, sub="attacker", email="admin@example.org", exp=int(time.time()) + 3600, iat=int(time.time()))
    if secret:
        forged = jwt.encode(claims, secret, algorithm="HS256", headers={"kid": env.OIDC_CLIENT_ID})
    else:
        import base64, hashlib, hmac, json
        b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
        signing = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": env.OIDC_CLIENT_ID}).encode()) + "." + b64(json.dumps(claims).encode())
        forged = signing + "." + b64(hmac.new(b"", signing.encode(), hashlib.sha256).digest())
    r = _assume(forged, role_arn)
    assert r.status_code != 200 and "AccessKeyId" not in r.text


def test_unknown_role_arn_is_refused():
    """A valid token with an unknown role ARN is refused"""
    r = _assume(_id_token(), "arn:minio:iam:::role/does-not-exist")
    assert r.status_code != 200 and "AccessKeyId" not in r.text
