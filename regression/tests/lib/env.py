"""Addresses and throwaway credentials of the regression environment.

They match docker-compose.yml. Override with environment variables to point
the suite at another deployment.
"""
import os


def _e(name, default):
    return os.environ.get(name, default)


REGION = "us-east-1"

# Main target: the 4-node cluster behind the load balancer.
CLUSTER = _e("RT_CLUSTER_ENDPOINT", "http://lb:9000")
CLUSTER_NODES = ["http://node%d:9000" % i for i in range(1, 5)]
CLUSTER_CONSOLE = _e("RT_CLUSTER_CONSOLE", "http://node1:9001")
ROOT_USER = _e("RT_ROOT_USER", "rootuser")
ROOT_PASSWORD = _e("RT_ROOT_PASSWORD", "regression-root-secret")

# Second site, configured with the legacy MINIO_* names.
SITE2 = _e("RT_SITE2_ENDPOINT", "http://site2:9000")
SITE2_HOST = "site2"
SITE2_USER = "site2admin"
SITE2_PASSWORD = "regression-site2-secret"
SITE2_FTP_PORT = 8021
SITE2_SFTP_PORT = 8022

# Server with LDAP identity management.
LDAP_SERVER = _e("RT_LDAP_ENDPOINT", "http://ob-ldap:9000")
LDAP_BASE = "dc=example,dc=org"

# Server with OpenID Connect identity management.
OIDC_SERVER = _e("RT_OIDC_ENDPOINT", "http://ob-oidc:9000")
DEX = "http://dex:5556/dex"
OIDC_CLIENT_ID = "onebucket-regression"
OIDC_CLIENT_SECRET = "regression-oidc-client-secret"

# Server with TLS; the CA and a client certificate are written by lib.keygen.
TLS_SERVER = _e("RT_TLS_ENDPOINT", "https://ob-tls:9000")
TLS_CONSOLE = "https://ob-tls:9001"
CA_FILE = "/keys/ca.crt"
CLIENT_CERT = ("/keys/client.crt", "/keys/client.key")
ROGUE_CERT = ("/keys/rogue.crt", "/keys/rogue.key")

# Upgrade: "legacy" is upstream MinIO; "ob-upgrade" is OneBucket on its data.
LEGACY = "http://legacy:9000"
UPGRADED = _e("RT_UPGRADED_ENDPOINT", "http://ob-upgrade:9000")
LEGACY_USER = "legacyadmin"
LEGACY_PASSWORD = "regression-legacy-secret"

WEBHOOK = "http://webhook:8080"
WEBHOOK_ARN = "arn:minio:sqs::REGRESSION:webhook"

REPORTS = _e("RT_REPORTS", "/suite/reports/raw")
UPGRADE_MANIFEST = os.path.join(REPORTS, "upgrade-manifest.json")
PHASE = _e("REGRESSION_PHASE", "functional")
