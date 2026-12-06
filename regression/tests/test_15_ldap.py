import re

import pytest
import requests

from lib import env
from lib.clients import mc, remove_bucket, s3_client, unique
from lib.util import expect_error

AREA = "LDAP identity"

ALICE = "uid=alice,ou=people,dc=example,dc=org"
READERS = "cn=readers,ou=groups,dc=example,dc=org"


def _login(username, password):
    return requests.post(env.LDAP_SERVER, timeout=30, data={
        "Action": "AssumeRoleWithLDAPIdentity", "Version": "2011-06-15",
        "LDAPUsername": username, "LDAPPassword": password})


def _client(resp):
    get = lambda tag: re.search("<%s>([^<]+)</%s>" % (tag, tag), resp.text).group(1)
    return s3_client(env.LDAP_SERVER, get("AccessKeyId"), get("SecretAccessKey"), get("SessionToken"))


@pytest.fixture(scope="module", autouse=True)
def ldap_policies():
    mc("idp", "ldap", "policy", "attach", "ldap", "readwrite", "--user", ALICE, check=False)
    mc("idp", "ldap", "policy", "attach", "ldap", "readonly", "--group", READERS, check=False)


@pytest.fixture
def ldap_bucket():
    root = s3_client(env.LDAP_SERVER)
    name = unique("rt-ldap")
    root.create_bucket(Bucket=name)
    root.put_object(Bucket=name, Key="o", Body=b"ldap")
    yield name
    remove_bucket(root, name)


def test_ldap_is_configured():
    """The server reports LDAP as its identity provider"""
    out = str(mc("idp", "ldap", "info", "ldap"))
    assert "openldap:389" in out


def test_login_with_user_policy(ldap_bucket):
    """An LDAP user with a policy logs in and gets working temporary credentials"""
    r = _login("alice", "alice-password")
    assert r.status_code == 200, r.text
    c = _client(r)
    c.put_object(Bucket=ldap_bucket, Key="by-alice", Body=b"x")
    assert c.get_object(Bucket=ldap_bucket, Key="o")["Body"].read() == b"ldap"


def test_login_with_group_policy(ldap_bucket):
    """An LDAP user gets the policy attached to their group"""
    r = _login("bob", "bob-password")
    assert r.status_code == 200, r.text
    c = _client(r)
    assert c.get_object(Bucket=ldap_bucket, Key="o")["Body"].read() == b"ldap"
    with expect_error("AccessDenied"):
        c.put_object(Bucket=ldap_bucket, Key="by-bob", Body=b"x")


def test_login_without_policy_is_refused():
    """A valid LDAP user with no policy mapped gets no credentials"""
    r = _login("carol", "carol-password")
    assert r.status_code != 200 and "AccessKeyId" not in r.text


def test_wrong_password_is_refused():
    """A wrong password is refused"""
    r = _login("alice", "not-her-password")
    assert r.status_code == 400 and "AccessKeyId" not in r.text


def test_policy_entities_listing():
    """Policy mappings for LDAP users and groups are listed"""
    out = str(mc("idp", "ldap", "policy", "entities", "ldap"))
    assert ALICE in out and READERS in out


def test_internal_users_are_disabled():
    """With LDAP enabled, built-in users cannot be created"""
    from lib.clients import mc_fails
    mc_fails("admin", "user", "add", "ldap", unique("user"), "some-long-password")


def test_failures_do_not_reveal_whether_user_exists():
    """Unknown user and wrong password produce the same response (CVE-2026-33419)"""
    unknown = _login(unique("nobody"), "whatever-password")
    wrong = _login("alice", "wrong-" + unique("pw"))
    assert unknown.status_code == wrong.status_code == 400
    strip = lambda t: re.sub(r"<RequestId>[^<]*</RequestId>", "", t)
    assert strip(unknown.text) == strip(wrong.text)
    assert "DN" not in unknown.text and "uid=" not in wrong.text


def test_failed_logins_are_rate_limited():
    """After 5 failed logins for one user, further attempts are refused with 429 (CVE-2026-33419)"""
    codes = [_login("bob", "bad-password-%d" % i).status_code for i in range(8)]
    assert codes[:5] == [400] * 5, codes
    assert set(codes[5:]) == {429}, codes
    # Even the right password is refused while the user is blocked from this address.
    assert _login("bob", "bob-password").status_code == 429
    # Another user from the same address is not affected.
    assert _login("alice", "alice-password").status_code == 200
