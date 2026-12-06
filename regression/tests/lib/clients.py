"""S3 and STS clients, the mc wrapper, and raw signed requests."""
import json
import subprocess
import uuid

import boto3
import requests
from botocore.auth import S3SigV4Auth, SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.config import Config
from botocore.credentials import Credentials

from . import env



def _trust_test_ca():
    """Let mc verify the TLS server: put the run's CA where mc looks for it."""
    import os
    import shutil
    if os.path.exists(env.CA_FILE):
        target = os.path.join(os.environ.get("MC_CONFIG_DIR", os.path.expanduser("~/.mc")), "certs", "CAs")
        os.makedirs(target, exist_ok=True)
        shutil.copy(env.CA_FILE, os.path.join(target, "regression-ca.crt"))


_trust_test_ca()

# Names of every API operation the suite called, for the coverage report.
API_OPERATIONS = set()


def _record(model, **_):
    API_OPERATIONS.add("%s:%s" % (model.service_model.service_name, model.name))


def s3_client(endpoint=env.CLUSTER, access_key=env.ROOT_USER, secret_key=env.ROOT_PASSWORD,
              token=None, anonymous=False, **config):
    """A boto3 S3 client using path-style addressing."""
    cfg = dict(s3={"addressing_style": "path"}, retries={"max_attempts": 1},
               connect_timeout=10, read_timeout=120)
    cfg.update(config)
    if anonymous:
        from botocore import UNSIGNED
        cfg["signature_version"] = UNSIGNED
        client = boto3.client("s3", endpoint_url=endpoint, region_name=env.REGION, config=Config(**cfg))
    else:
        cfg.setdefault("signature_version", "s3v4")
        client = boto3.client("s3", endpoint_url=endpoint, region_name=env.REGION,
                              aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                              aws_session_token=token, config=Config(**cfg))
    client.meta.events.register("before-call.s3", _record)
    return client


def sts_client(endpoint=env.CLUSTER, access_key=env.ROOT_USER, secret_key=env.ROOT_PASSWORD):
    client = boto3.client("sts", endpoint_url=endpoint, region_name=env.REGION,
                          aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                          config=Config(retries={"max_attempts": 1}))
    client.meta.events.register("before-call.sts", _record)
    return client


def unique(prefix="rt"):
    return "%s-%s" % (prefix, uuid.uuid4().hex[:12])


class McError(Exception):
    def __init__(self, args, code, out, err):
        super().__init__("mc %s failed (%d): %s %s" % (" ".join(args), code, out[-600:], err[-600:]))
        self.code, self.out, self.err = code, out, err


def mc(*args, check=True, input=None, timeout=180):
    """Run mc with JSON output and return the decoded JSON documents."""
    cmd = ["mc", "--json", "--no-color"] + [str(a) for a in args]
    proc = subprocess.run(cmd, capture_output=True, text=True, input=input, timeout=timeout)
    docs = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            docs.append(json.loads(line))
        except ValueError:
            docs.append({"raw": line})
    failed = proc.returncode != 0 or any(d.get("status") == "error" for d in docs if isinstance(d, dict))
    if check and failed:
        raise McError([str(a) for a in args], proc.returncode, proc.stdout, proc.stderr)
    return docs


def mc_fails(*args, **kw):
    """Run mc expecting failure; return the combined output."""
    cmd = ["mc", "--json", "--no-color"] + [str(a) for a in args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=kw.get("timeout", 180))
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0 or '"status":"error"' in out.replace(" ", ""), \
        "expected mc %s to fail, output: %s" % (" ".join(map(str, args)), out[-400:])
    return out


def signed_request(method, url, access_key=env.ROOT_USER, secret_key=env.ROOT_PASSWORD, token=None,
                   data=None, headers=None, params=None, service="s3", timeout=120, verify=None):
    """Send one SigV4-signed HTTP request and return the requests.Response."""
    req = AWSRequest(method=method, url=url, data=data, headers=headers or {}, params=params)
    creds = Credentials(access_key, secret_key, token)
    auth = S3SigV4Auth(creds, service, env.REGION) if service == "s3" else SigV4Auth(creds, service, env.REGION)
    auth.add_auth(req)
    prepared = req.prepare()
    return requests.request(method, prepared.url, data=prepared.body, headers=dict(prepared.headers),
                            timeout=timeout, allow_redirects=False, verify=verify)


def empty_bucket(client, bucket):
    """Delete every object, version and delete marker, bypassing governance retention."""
    try:
        paginator = client.get_paginator("list_object_versions")
        for page in paginator.paginate(Bucket=bucket):
            items = [{"Key": v["Key"], "VersionId": v["VersionId"]}
                     for v in page.get("Versions", []) + page.get("DeleteMarkers", [])]
            for i in range(0, len(items), 1000):
                try:
                    client.delete_objects(Bucket=bucket, Delete={"Objects": items[i:i + 1000], "Quiet": True},
                                          BypassGovernanceRetention=True)
                except Exception:
                    client.delete_objects(Bucket=bucket, Delete={"Objects": items[i:i + 1000], "Quiet": True})
        for up in client.list_multipart_uploads(Bucket=bucket).get("Uploads", []):
            client.abort_multipart_upload(Bucket=bucket, Key=up["Key"], UploadId=up["UploadId"])
    except Exception:
        pass


def remove_bucket(client, bucket):
    empty_bucket(client, bucket)
    try:
        client.delete_bucket(Bucket=bucket)
    except Exception:
        pass
