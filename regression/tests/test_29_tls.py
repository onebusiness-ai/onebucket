"""A server with TLS: HTTPS, protocol versions, SSE-C (which needs TLS) and
certificate-based temporary credentials."""
import base64
import hashlib
import os
import re
import shutil
import socket
import ssl
import subprocess
import xml.etree.ElementTree as ET

import pytest
import requests

from lib import env
from lib.clients import remove_bucket, unique
from lib.util import data, expect_error

AREA = "TLS, SSE-C and certificate-based credentials"

HOST, PORT = "ob-tls", 9000


@pytest.fixture(scope="module")
def tls():
    return _client()


def _client(**kw):
    import boto3
    from botocore.config import Config
    from lib.clients import _record
    c = boto3.client("s3", endpoint_url=env.TLS_SERVER, region_name=env.REGION, verify=env.CA_FILE,
                     aws_access_key_id=kw.get("access_key", env.ROOT_USER),
                     aws_secret_access_key=kw.get("secret_key", env.ROOT_PASSWORD),
                     aws_session_token=kw.get("token"),
                     config=Config(s3={"addressing_style": "path"}, signature_version="s3v4", retries={"max_attempts": 1}))
    c.meta.events.register("before-call.s3", _record)
    return c


@pytest.fixture
def tbucket(tls):
    name = unique("rt-tls")
    tls.create_bucket(Bucket=name)
    yield name
    remove_bucket(tls, name)


def _ssec(seed):
    key = hashlib.sha256(seed.encode()).digest()
    return {"SSECustomerAlgorithm": "AES256", "SSECustomerKey": base64.b64encode(key).decode(),
            "SSECustomerKeyMD5": base64.b64encode(hashlib.md5(key).digest()).decode()}


def _handshake(minimum, maximum):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(env.CA_FILE)
    ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    ctx.minimum_version, ctx.maximum_version = minimum, maximum
    with socket.create_connection((HOST, PORT), timeout=10) as raw:
        with ctx.wrap_socket(raw, server_hostname=HOST) as s:
            return s.version()


# --- HTTPS ---------------------------------------------------------------------

def test_certificate_is_served_and_verifies():
    """The server presents its certificate, and it verifies against the CA for its host name"""
    r = requests.get(env.TLS_SERVER + "/minio/health/live", timeout=30, verify=env.CA_FILE)
    assert r.status_code == 200
    with pytest.raises(requests.exceptions.SSLError):
        requests.get(env.TLS_SERVER + "/minio/health/live", timeout=30)  # system CAs do not know the test CA


def test_plain_http_is_refused_on_the_tls_port():
    """A plain HTTP request to the TLS port gets no S3 answer"""
    try:
        r = requests.get("http://%s:%d/minio/health/live" % (HOST, PORT), timeout=30)
    except requests.exceptions.ConnectionError:
        return
    assert r.status_code == 400, r.status_code


@pytest.mark.parametrize("version", ["TLSv1", "TLSv1_1"])
def test_old_protocol_versions_are_refused(version):
    """TLS 1.0 and 1.1 handshakes are refused"""
    v = getattr(ssl.TLSVersion, version)
    with pytest.raises((ssl.SSLError, OSError)):
        _handshake(v, v)


@pytest.mark.parametrize("version,name", [("TLSv1_2", "TLSv1.2"), ("TLSv1_3", "TLSv1.3")])
def test_current_protocol_versions_are_accepted(version, name):
    """TLS 1.2 and 1.3 handshakes succeed"""
    v = getattr(ssl.TLSVersion, version)
    assert _handshake(v, v) == name


def test_responses_carry_hsts():
    """Responses over TLS carry a Strict-Transport-Security header"""
    r = requests.get(env.TLS_SERVER + "/", timeout=30, verify=env.CA_FILE)
    assert "max-age=" in r.headers.get("Strict-Transport-Security", "")


def test_s3_over_tls(tls, tbucket):
    """Objects, multipart uploads and presigned URLs work over HTTPS"""
    body = data(11 * 1024 * 1024, seed="tls")
    tls.put_object(Bucket=tbucket, Key="one", Body=body[:100000])
    assert tls.get_object(Bucket=tbucket, Key="one")["Body"].read() == body[:100000]
    import io
    from boto3.s3.transfer import TransferConfig
    tls.upload_fileobj(io.BytesIO(body), tbucket, "multi", Config=TransferConfig(multipart_threshold=5 * 1024 * 1024, multipart_chunksize=5 * 1024 * 1024))
    assert hashlib.md5(tls.get_object(Bucket=tbucket, Key="multi")["Body"].read()).digest() == hashlib.md5(body).digest()
    url = tls.generate_presigned_url("get_object", Params={"Bucket": tbucket, "Key": "one"}, ExpiresIn=60)
    assert url.startswith("https://")
    assert requests.get(url, timeout=30, verify=env.CA_FILE).content == body[:100000]


def test_console_over_tls():
    """The console is served over HTTPS, login works, and its session cookie is marked Secure"""
    assert "OneBucket Console" in requests.get(env.TLS_CONSOLE + "/", timeout=30, verify=env.CA_FILE).text
    s = requests.Session()
    s.verify = env.CA_FILE
    r = s.post(env.TLS_CONSOLE + "/api/v1/login", json={"accessKey": env.ROOT_USER, "secretKey": env.ROOT_PASSWORD}, timeout=30)
    assert r.status_code == 204, r.text
    assert re.search(r"(?i);\s*secure", r.headers.get("Set-Cookie", "")), r.headers.get("Set-Cookie")
    assert s.get(env.TLS_CONSOLE + "/api/v1/session", timeout=30).status_code == 200


def test_mc_over_tls(tls, tbucket):
    """The mc client works over HTTPS once it trusts the CA, and refuses the server before that"""
    conf = "/tmp/mc-tls-%s" % unique("c")
    run = lambda *a: subprocess.run(["mc", "--config-dir", conf, "--json"] + list(a), capture_output=True, text=True, timeout=120)
    refused = run("alias", "set", "tls", env.TLS_SERVER, env.ROOT_USER, env.ROOT_PASSWORD)
    assert refused.returncode != 0 or '"status":"error"' in refused.stdout.replace(" ", ""), refused.stdout
    os.makedirs(conf + "/certs/CAs", exist_ok=True)
    shutil.copy(env.CA_FILE, conf + "/certs/CAs/ca.crt")
    ok = run("alias", "set", "tls", env.TLS_SERVER, env.ROOT_USER, env.ROOT_PASSWORD)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    tls.put_object(Bucket=tbucket, Key="via-sdk", Body=b"x")
    assert "via-sdk" in run("ls", "tls/" + tbucket).stdout


# --- SSE-C -----------------------------------------------------------------------

def test_sse_c_roundtrip(tls, tbucket):
    """SSE-C: an object is stored with a client key and returned only with that key"""
    body, key = data(700000, seed="ssec"), _ssec("key-one")
    r = tls.put_object(Bucket=tbucket, Key="c", Body=body, **key)
    assert r["SSECustomerAlgorithm"] == "AES256"
    got = tls.get_object(Bucket=tbucket, Key="c", **key)
    assert got["Body"].read() == body and got["SSECustomerKeyMD5"] == key["SSECustomerKeyMD5"]
    assert tls.head_object(Bucket=tbucket, Key="c", **key)["ContentLength"] == len(body)
    assert tls.get_object(Bucket=tbucket, Key="c", Range="bytes=1000-1999", **key)["Body"].read() == body[1000:2000]


def test_sse_c_needs_the_right_key(tls, tbucket):
    """SSE-C: reading without the key or with another key is refused"""
    tls.put_object(Bucket=tbucket, Key="c", Body=b"secret", **_ssec("key-one"))
    with expect_error("InvalidRequest", "400"):
        tls.get_object(Bucket=tbucket, Key="c")
    with expect_error("AccessDenied", "403", "InvalidArgument"):
        tls.get_object(Bucket=tbucket, Key="c", **_ssec("key-two"))
    with expect_error("400", "InvalidRequest", "403", "AccessDenied"):
        tls.head_object(Bucket=tbucket, Key="c")


def test_sse_c_rejects_a_bad_key_checksum(tls, tbucket):
    """SSE-C: a key whose MD5 does not match is rejected"""
    bad = dict(_ssec("key-one"), SSECustomerKeyMD5=_ssec("key-two")["SSECustomerKeyMD5"])
    r = requests.put("%s/%s/c" % (env.TLS_SERVER, tbucket), data=b"x", verify=env.CA_FILE, timeout=30, headers={
        "x-amz-server-side-encryption-customer-algorithm": "AES256",
        "x-amz-server-side-encryption-customer-key": bad["SSECustomerKey"],
        "x-amz-server-side-encryption-customer-key-MD5": bad["SSECustomerKeyMD5"]})
    assert r.status_code in (400, 403)
    # Signed as well, so only the key checksum can be the reason.
    with expect_error("SSECustomerKeyMD5Mismatch", "InvalidArgument", "400"):
        tls.put_object(Bucket=tbucket, Key="c", Body=b"x", SSECustomerAlgorithm="AES256",
                       SSECustomerKey=bad["SSECustomerKey"], SSECustomerKeyMD5=bad["SSECustomerKeyMD5"])


def test_sse_c_copy_changes_the_key(tls, tbucket):
    """SSE-C: a copy can re-encrypt an object under a new key"""
    body, old, new = data(200000, seed="ssec-copy"), _ssec("key-one"), _ssec("key-two")
    tls.put_object(Bucket=tbucket, Key="src", Body=body, **old)
    tls.copy_object(Bucket=tbucket, Key="dst", CopySource={"Bucket": tbucket, "Key": "src"},
                    CopySourceSSECustomerAlgorithm="AES256", CopySourceSSECustomerKey=old["SSECustomerKey"],
                    CopySourceSSECustomerKeyMD5=old["SSECustomerKeyMD5"], **new)
    assert tls.get_object(Bucket=tbucket, Key="dst", **new)["Body"].read() == body
    with expect_error("AccessDenied", "403", "InvalidArgument"):
        tls.get_object(Bucket=tbucket, Key="dst", **old)


def test_sse_c_multipart(tls, tbucket):
    """SSE-C: a multipart upload encrypted with a client key reads back whole and by range"""
    key = _ssec("key-mp")
    parts = [data(5 * 1024 * 1024, seed="ssec-p1"), data(1024 * 1024, seed="ssec-p2")]
    up = tls.create_multipart_upload(Bucket=tbucket, Key="mp", **key)
    done = []
    for n, body in enumerate(parts, 1):
        r = tls.upload_part(Bucket=tbucket, Key="mp", UploadId=up["UploadId"], PartNumber=n, Body=body, **key)
        done.append({"PartNumber": n, "ETag": r["ETag"]})
    tls.complete_multipart_upload(Bucket=tbucket, Key="mp", UploadId=up["UploadId"], MultipartUpload={"Parts": done})
    whole = b"".join(parts)
    assert tls.get_object(Bucket=tbucket, Key="mp", **key)["Body"].read() == whole
    edge = 5 * 1024 * 1024
    assert tls.get_object(Bucket=tbucket, Key="mp", Range="bytes=%d-%d" % (edge - 10, edge + 9), **key)["Body"].read() == whole[edge - 10:edge + 10]


# --- Certificate-based temporary credentials ----------------------------------------

def _assume_with_certificate(cert):
    return requests.post(env.TLS_SERVER + "/", params={"Action": "AssumeRoleWithCertificate", "Version": "2011-06-15",
                                                       "DurationSeconds": "900"},
                         cert=cert, verify=env.CA_FILE, timeout=30)


def test_assume_role_with_client_certificate(tls, tbucket):
    """A client certificate signed by the trusted CA yields temporary credentials with the policy named by its common name"""
    r = _assume_with_certificate(env.CLIENT_CERT)
    assert r.status_code == 200, r.text
    found = {el.tag.split("}")[-1]: el.text for el in ET.fromstring(r.text).iter()}
    c = _client(access_key=found["AccessKeyId"], secret_key=found["SecretAccessKey"], token=found["SessionToken"])
    c.put_object(Bucket=tbucket, Key="by-cert", Body=b"x")
    assert c.get_object(Bucket=tbucket, Key="by-cert")["Body"].read() == b"x"
    # The credentials carry that policy and no more: readwrite does not allow administration.
    from lib.clients import signed_request
    admin = signed_request("GET", env.TLS_SERVER + "/minio/admin/v3/list-users", access_key=found["AccessKeyId"],
                           secret_key=found["SecretAccessKey"], token=found["SessionToken"], verify=env.CA_FILE)
    assert admin.status_code == 403, admin.status_code


def test_assume_role_without_or_with_unknown_certificate_is_refused():
    """Certificate-based credentials are refused without a certificate and for a certificate from an unknown CA"""
    assert _assume_with_certificate(None).status_code in (400, 401, 403)
    try:
        r = _assume_with_certificate(env.ROGUE_CERT)
    except requests.exceptions.RequestException:
        return  # refused during the handshake
    assert r.status_code in (400, 401, 403), r.text
