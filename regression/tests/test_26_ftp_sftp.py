import ftplib
import io

import paramiko
import pytest

from lib import env
from lib.util import data

AREA = "FTP and SFTP access"


@pytest.fixture
def ftp():
    f = ftplib.FTP()
    f.connect(env.SITE2_HOST, env.SITE2_FTP_PORT, timeout=30)
    f.login(env.SITE2_USER, env.SITE2_PASSWORD)
    yield f
    try:
        f.quit()
    except Exception:
        pass


@pytest.fixture
def sftp():
    t = paramiko.Transport((env.SITE2_HOST, env.SITE2_SFTP_PORT))
    t.connect(username=env.SITE2_USER, password=env.SITE2_PASSWORD)
    client = paramiko.SFTPClient.from_transport(t)
    yield client
    client.close()
    t.close()


def test_ftp_login_with_wrong_password_is_refused():
    """FTP login with a wrong password is refused"""
    f = ftplib.FTP()
    f.connect(env.SITE2_HOST, env.SITE2_FTP_PORT, timeout=30)
    with pytest.raises(ftplib.all_errors):
        f.login(env.SITE2_USER, "wrong-password")


def test_ftp_upload_download_list_delete(ftp, s3_site2, site2_bucket):
    """FTP: upload, list, download and delete a file; the file is an S3 object"""
    body = data(300000, seed="ftp")
    ftp.storbinary("STOR /%s/via-ftp.bin" % site2_bucket, io.BytesIO(body))
    assert s3_site2.get_object(Bucket=site2_bucket, Key="via-ftp.bin")["Body"].read() == body
    assert "via-ftp.bin" in " ".join(ftp.nlst("/" + site2_bucket))
    out = io.BytesIO()
    ftp.retrbinary("RETR /%s/via-ftp.bin" % site2_bucket, out.write)
    assert out.getvalue() == body
    ftp.delete("/%s/via-ftp.bin" % site2_bucket)
    assert s3_site2.list_objects_v2(Bucket=site2_bucket).get("KeyCount", 0) == 0


def test_ftp_lists_buckets_as_directories(ftp, site2_bucket):
    """FTP: buckets appear as top-level directories"""
    assert site2_bucket in " ".join(ftp.nlst("/"))


def test_sftp_login_with_wrong_password_is_refused():
    """SFTP login with a wrong password is refused"""
    t = paramiko.Transport((env.SITE2_HOST, env.SITE2_SFTP_PORT))
    with pytest.raises(paramiko.AuthenticationException):
        t.connect(username=env.SITE2_USER, password="wrong-password")
    t.close()


def test_sftp_upload_download_list_delete(sftp, s3_site2, site2_bucket):
    """SFTP: upload, stat, list, download and delete a file; the file is an S3 object"""
    body = data(300000, seed="sftp")
    with sftp.open("/%s/dir/via-sftp.bin" % site2_bucket, "wb") as f:
        f.write(body)
    assert s3_site2.get_object(Bucket=site2_bucket, Key="dir/via-sftp.bin")["Body"].read() == body
    assert sftp.stat("/%s/dir/via-sftp.bin" % site2_bucket).st_size == len(body)
    assert "via-sftp.bin" in sftp.listdir("/%s/dir" % site2_bucket)
    with sftp.open("/%s/dir/via-sftp.bin" % site2_bucket, "rb") as f:
        assert f.read() == body
    sftp.remove("/%s/dir/via-sftp.bin" % site2_bucket)
    assert s3_site2.list_objects_v2(Bucket=site2_bucket).get("KeyCount", 0) == 0


def test_sftp_respects_user_policy(s3_site2, site2_bucket):
    """SFTP: a read-only user can download but not upload"""
    from lib.clients import mc, unique
    user, secret = unique("sftp-user"), "sftp-user-secret-pw"
    mc("admin", "user", "add", "site2", user, secret)
    mc("admin", "policy", "attach", "site2", "readonly", "--user", user)
    s3_site2.put_object(Bucket=site2_bucket, Key="ro.txt", Body=b"read only")
    t = paramiko.Transport((env.SITE2_HOST, env.SITE2_SFTP_PORT))
    try:
        t.connect(username=user, password=secret)
        client = paramiko.SFTPClient.from_transport(t)
        with client.open("/%s/ro.txt" % site2_bucket, "rb") as f:
            assert f.read() == b"read only"
        with pytest.raises(Exception):
            with client.open("/%s/denied.txt" % site2_bucket, "wb") as f:
                f.write(b"x")
        assert s3_site2.list_objects_v2(Bucket=site2_bucket, Prefix="denied").get("KeyCount", 0) == 0
    finally:
        t.close()
        mc("admin", "user", "remove", "site2", user, check=False)
