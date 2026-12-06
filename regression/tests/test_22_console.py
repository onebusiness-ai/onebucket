import re

import pytest
import requests

from lib import env
from lib.clients import remove_bucket, unique

AREA = "Web console"

BASE = env.CLUSTER_CONSOLE


@pytest.fixture
def session():
    s = requests.Session()
    r = s.post(BASE + "/api/v1/login", json={"accessKey": env.ROOT_USER, "secretKey": env.ROOT_PASSWORD}, timeout=30)
    assert r.status_code == 204, r.text
    return s


def test_console_is_served_and_branded():
    """The console page loads and is titled OneBucket Console"""
    r = requests.get(BASE + "/", timeout=30)
    assert r.status_code == 200 and "<title>OneBucket Console</title>" in r.text


def test_console_assets_load():
    """The script and style bundles referenced by the page load"""
    html = requests.get(BASE + "/", timeout=30).text
    assets = re.findall(r'(?:src|href)="\.?(/static/[^"]+)"', html)
    assert assets, "no bundles referenced"
    for path in assets:
        assert requests.get(BASE + path, timeout=60).status_code == 200, path


def test_console_page_references_no_external_host():
    """The console page loads nothing from another host"""
    html = requests.get(BASE + "/", timeout=30).text
    external = [u for u in re.findall(r'(?:src|href)="(https?://[^"]+)"', html)]
    assert external == []


def test_login_with_wrong_password_is_refused():
    """Login with a wrong password is refused"""
    r = requests.post(BASE + "/api/v1/login", json={"accessKey": env.ROOT_USER, "secretKey": "wrong-password"}, timeout=30)
    assert r.status_code in (401, 403)


def test_api_requires_session():
    """The console API refuses requests without a session"""
    assert requests.get(BASE + "/api/v1/buckets", timeout=30).status_code in (401, 403)


def test_session_details(session):
    """After login the session reports the user's status and permissions"""
    r = session.get(BASE + "/api/v1/session", timeout=30)
    assert r.status_code == 200
    doc = r.json()
    assert doc["status"] == "ok" and doc.get("permissions")


def test_bucket_management_through_console(session, s3):
    """A bucket created through the console API exists in S3, is listed, and can be deleted"""
    name = unique("rt-console")
    try:
        r = session.post(BASE + "/api/v1/buckets", json={"name": name, "versioning": {"enabled": True}}, timeout=30)
        assert r.status_code in (200, 201), r.text
        assert s3.get_bucket_versioning(Bucket=name).get("Status") == "Enabled"
        from lib.util import wait_for
        wait_for(lambda: name in [b["name"] for b in session.get(BASE + "/api/v1/buckets", timeout=30).json()["buckets"]],
                 timeout=60, what="the new bucket in the console's bucket list")
        assert session.delete(BASE + "/api/v1/buckets/" + name, timeout=30).status_code == 204
        assert name not in [b["Name"] for b in s3.list_buckets()["Buckets"]]
    finally:
        remove_bucket(s3, name)


def test_object_listing_through_console(session, s3, bucket):
    """Objects uploaded through S3 are visible through the console API"""
    s3.put_object(Bucket=bucket, Key="seen-by-console.txt", Body=b"x")
    r = session.get(BASE + "/api/v1/buckets/%s/objects" % bucket, timeout=30)
    assert r.status_code == 200
    assert "seen-by-console.txt" in [o["name"] for o in r.json().get("objects", [])]


def test_admin_pages_api(session):
    """The console's administration endpoints answer: users, policies, server info, configuration"""
    for path in ("/api/v1/users", "/api/v1/policies", "/api/v1/admin/info", "/api/v1/configs", "/api/v1/groups", "/api/v1/service-accounts"):
        r = session.get(BASE + path, timeout=60)
        assert r.status_code == 200, "%s -> %s %s" % (path, r.status_code, r.text[:200])


def test_user_management_through_console(session, s3, bucket):
    """A user created through the console API can sign in to S3 with the policy it was given, and is removed again"""
    from lib.clients import s3_client
    from lib.util import expect_error, wait_for
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    name, secret = unique("console-user"), "console-user-secret-pw"
    r = session.post(BASE + "/api/v1/users", json={"accessKey": name, "secretKey": secret, "groups": [], "policies": ["readonly"]}, timeout=30)
    assert r.status_code in (200, 201), r.text
    try:
        client = s3_client(access_key=name, secret_key=secret)
        # The user is created on one node and becomes known to the others shortly after.
        wait_for(lambda: client.get_object(Bucket=bucket, Key="o")["Body"].read() == b"x", timeout=30,
                 what="the new user to be able to read")
        with expect_error("AccessDenied"):
            client.put_object(Bucket=bucket, Key="n", Body=b"x")
    finally:
        assert session.delete(BASE + "/api/v1/user/" + name, timeout=30).status_code == 204


def test_logout(session):
    """After logout the session no longer works"""
    assert session.post(BASE + "/api/v1/logout", json={}, timeout=30).status_code == 200
    assert session.get(BASE + "/api/v1/buckets", timeout=30).status_code in (401, 403)


def test_security_headers():
    """The console sets clickjacking and content-type protections"""
    r = requests.get(BASE + "/", timeout=30)
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") or "frame-ancestors" in r.headers.get("Content-Security-Policy", "")
