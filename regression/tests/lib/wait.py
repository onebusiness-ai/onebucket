"""Wait until the services of the regression environment answer.

usage: python -m lib.wait deps|servers|node4|legacy|upgrade
"""
import socket
import sys
import time

import requests

from . import env


def http_ok(url):
    try:
        return requests.get(url, timeout=3, verify=env.CA_FILE).status_code == 200
    except requests.RequestException:
        return False


def tcp_ok(host, port):
    try:
        socket.create_connection((host, port), timeout=3).close()
        return True
    except OSError:
        return False


CHECKS = {
    "deps": {
        "dex": lambda: http_ok(env.DEX + "/.well-known/openid-configuration"),
        "openldap": lambda: tcp_ok("openldap", 389),
        "webhook": lambda: http_ok(env.WEBHOOK + "/events"),
    },
    "servers": {
        "cluster (write quorum)": lambda: http_ok(env.CLUSTER + "/minio/health/cluster"),
        "node1": lambda: http_ok(env.CLUSTER_NODES[0] + "/minio/health/live"),
        "node2": lambda: http_ok(env.CLUSTER_NODES[1] + "/minio/health/live"),
        "node3": lambda: http_ok(env.CLUSTER_NODES[2] + "/minio/health/live"),
        "node4": lambda: http_ok(env.CLUSTER_NODES[3] + "/minio/health/live"),
        "site2": lambda: http_ok(env.SITE2 + "/minio/health/cluster"),
        "ob-ldap": lambda: http_ok(env.LDAP_SERVER + "/minio/health/cluster"),
        "ob-oidc": lambda: http_ok(env.OIDC_SERVER + "/minio/health/cluster"),
        "ob-tls": lambda: http_ok(env.TLS_SERVER + "/minio/health/cluster"),
    },
    "legacy": {"legacy (upstream MinIO)": lambda: http_ok(env.LEGACY + "/minio/health/cluster")},
    "upgrade": {"ob-upgrade": lambda: http_ok(env.UPGRADED + "/minio/health/cluster")},
    "node4": {
        "node4": lambda: http_ok(env.CLUSTER_NODES[3] + "/minio/health/live"),
        "cluster (write quorum)": lambda: http_ok(env.CLUSTER + "/minio/health/cluster"),
    },
}


def main(group, timeout=180):
    pending = dict(CHECKS[group])
    deadline = time.time() + timeout
    while pending and time.time() < deadline:
        for name in list(pending):
            if pending[name]():
                print("ready:", name, flush=True)
                del pending[name]
        if pending:
            time.sleep(2)
    if pending:
        print("NOT READY after %ds: %s" % (timeout, ", ".join(pending)), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "servers")
