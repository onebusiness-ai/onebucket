"""Record what was tested: versions, topology and host. Writes reports/raw/env.json."""
import datetime
import json
import os

from . import env
from .clients import mc


def server(alias, endpoint, user, password):
    mc("alias", "set", alias, endpoint, user, password)
    info = mc("admin", "info", alias)[0]["info"]
    servers = info.get("servers", [])
    first = servers[0] if servers else {}
    return {
        "endpoint": endpoint,
        "version": first.get("version", "?"),
        "commit": first.get("commitID", "?"),
        "nodes": len(servers),
        "drives": sum(len(s.get("drives", [])) for s in servers),
        "backend": info.get("backend", {}).get("backendType", "?"),
        "parity": info.get("backend", {}).get("standardSCParity"),
        "go": first.get("goVersion") or first.get("go_version") or "",
    }


def main():
    doc = {
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "image": os.environ.get("ONEBUCKET_IMAGE", ""),
        "git_commit": os.environ.get("REGRESSION_GIT_COMMIT", ""),
        "git_branch": os.environ.get("REGRESSION_GIT_BRANCH", ""),
        "host": os.environ.get("REGRESSION_HOST", ""),
        "semver": os.environ.get("REGRESSION_SEMVER", ""),
        "servers": {
            "cluster": server("cluster", env.CLUSTER, env.ROOT_USER, env.ROOT_PASSWORD),
            "site2": server("site2", env.SITE2, env.SITE2_USER, env.SITE2_PASSWORD),
            "ldap": server("ldap", env.LDAP_SERVER, env.ROOT_USER, env.ROOT_PASSWORD),
            "oidc": server("oidc", env.OIDC_SERVER, env.ROOT_USER, env.ROOT_PASSWORD),
            "tls": server("tls", env.TLS_SERVER, env.ROOT_USER, env.ROOT_PASSWORD),
        },
    }
    if os.path.exists(env.UPGRADE_MANIFEST):
        doc["servers"]["upgrade"] = server("upgraded", env.UPGRADED, env.LEGACY_USER, env.LEGACY_PASSWORD)
        with open(env.UPGRADE_MANIFEST) as f:
            doc["upstream_version"] = json.load(f).get("upstream_version", "")
    os.makedirs(env.REPORTS, exist_ok=True)
    with open(os.path.join(env.REPORTS, "env.json"), "w") as f:
        json.dump(doc, f, indent=1)
    print("recorded:", doc["servers"]["cluster"]["version"], doc["servers"]["cluster"]["commit"])


if __name__ == "__main__":
    main()
