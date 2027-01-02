#!/usr/bin/env python3
"""One-time setup of Grafana through its HTTP API. Safe to run again at any time.

    python3 observability/grafana/setup.py                # reads .env in the current directory
    python3 observability/grafana/setup.py --env-file /root/taip/.env

Run it on the server, in the folder that holds docker-compose.vps.yml, after the
monitoring stack has started. It needs only Python 3 and does three things:

1. Creates the "Public" organization, the only one visitors without a login can
   see, and puts the Overview dashboard and the metrics source in it. Logs stay
   in the main organization.
2. Switches on the public link of the Overview dashboard and prints it.
3. Creates the shared read-only team login, or resets its password.

Settings it reads (from the environment, or from the .env file for the ones
that are missing there):

    GRAFANA_ADMIN_PASSWORD   password of the admin login (required)
    GRAFANA_TEAM_PASSWORD    password of the shared team login (required)
    GRAFANA_TEAM_LOGIN       name of the shared login (default: team)
    GRAFANA_URL              where Grafana listens (default: http://127.0.0.1:3000)
    GRAFANA_PUBLIC_URL       Grafana as seen from outside, to print the link
                             (default: https://5.222.120.233/grafana)
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

OVERVIEW_UID = "taip-overview"
PUBLIC_ORG = "Public"
FOLDER = "TAIP"
SHARE_SETTINGS = {"isEnabled": True, "timeSelectionEnabled": True, "annotationsEnabled": False}
OVERVIEW_FILE = Path(__file__).resolve().parent / "dashboards" / "overview.json"


def read_env_file(path: Path) -> None:
    """Make KEY=VALUE lines of a .env file available as environment variables.

    Variables that are already set in the environment keep their value."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


class Grafana:
    def __init__(self, url: str, user: str, password: str) -> None:
        self.url = url.rstrip("/")
        self.headers = {
            "Authorization": basic_auth(user, password),
            "Content-Type": "application/json",
            # Grafana hides the public link's token from scripts that do not
            # send this header.
            "X-Requested-With": "XMLHttpRequest",
        }

    def call(self, method: str, path: str, body=None, org: int | None = None, auth=None):
        """Return (HTTP status, decoded JSON body).

        ``auth`` is a (login, password) pair to use instead of the admin login;
        an empty pair sends no login at all."""
        headers = {} if auth == () else dict(self.headers)
        if auth:
            headers["Authorization"] = basic_auth(*auth)
        if org is not None:
            headers["X-Grafana-Org-Id"] = str(org)
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"null")


def basic_auth(user: str, password: str) -> str:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return f"Basic {token}"


def check(status: int, what: str) -> None:
    """Stop with a clear message when a request did not succeed."""
    if status != 200:
        sys.exit(f"FAILED (HTTP {status}): {what}")


def settings() -> dict:
    values = {
        "admin_password": os.environ.get("GRAFANA_ADMIN_PASSWORD"),
        "team_password": os.environ.get("GRAFANA_TEAM_PASSWORD"),
        "team_login": os.environ.get("GRAFANA_TEAM_LOGIN", "team"),
        "url": os.environ.get("GRAFANA_URL", "http://127.0.0.1:3000"),
        "public_url": os.environ.get("GRAFANA_PUBLIC_URL", "https://5.222.120.233/grafana"),
    }
    missing = [k for k in ("admin_password", "team_password") if not values[k]]
    if missing:
        sys.exit(f"Missing in the environment or .env: {', '.join(k.upper() for k in missing)}")
    return values


def public_organization(g: Grafana) -> int:
    """Create (if needed) the organization for visitors without a login."""
    status, orgs = g.call("GET", "/api/orgs")
    check(status, "listing organizations")
    for org in orgs:
        if org["name"] == PUBLIC_ORG:
            return org["id"]
    status, org = g.call("POST", "/api/orgs", {"name": PUBLIC_ORG})
    check(status, f"creating the {PUBLIC_ORG} organization")
    print(f"Created organization {PUBLIC_ORG}.")
    return org["orgId"]


def publish_overview(g: Grafana, org: int) -> str:
    """Put the metrics source and the Overview dashboard in the public organization,
    switch on its public link and return the link's token."""
    status, _ = g.call("GET", "/api/datasources/uid/prometheus", org=org)
    if status == 404:
        status, _ = g.call(
            "POST", "/api/datasources",
            {"name": "Prometheus", "uid": "prometheus", "type": "prometheus",
             "access": "proxy", "url": "http://prometheus:9090", "isDefault": True},
            org=org,
        )
        check(status, "adding the metrics source to the public organization")
        print("Added the metrics source to the public organization.")

    status, folders = g.call("GET", "/api/folders", org=org)
    check(status, "listing folders")
    folder = next((f for f in folders if f["title"] == FOLDER), None)
    if folder is None:
        status, folder = g.call("POST", "/api/folders", {"title": FOLDER}, org=org)
        check(status, f"creating the {FOLDER} folder")
        print(f"Created folder {FOLDER} in the public organization.")

    dashboard = json.loads(OVERVIEW_FILE.read_text())
    dashboard["id"] = None
    status, _ = g.call(
        "POST", "/api/dashboards/db",
        {"dashboard": dashboard, "folderUid": folder["uid"], "overwrite": True},
        org=org,
    )
    check(status, "saving the Overview dashboard in the public organization")
    print("Saved the Overview dashboard in the public organization.")

    path = f"/api/dashboards/uid/{OVERVIEW_UID}/public-dashboards"
    status, share = g.call("GET", path, org=org)
    if status == 404:
        share = None  # the dashboard exists, but no public link yet
    else:
        check(status, "reading the public link settings")
    if not isinstance(share, dict) or "accessToken" not in share:
        status, share = g.call("POST", path, SHARE_SETTINGS, org=org)
        check(status, "switching on the public link")
        print("Switched on the public link of the Overview dashboard.")
    elif any(share.get(key) != value for key, value in SHARE_SETTINGS.items()):
        status, updated = g.call("PATCH", f"{path}/{share['uid']}", SHARE_SETTINGS, org=org)
        check(status, "updating the public link settings")
        share = updated if isinstance(updated, dict) and "accessToken" in updated else share
        print("Updated the public link settings.")
    token = share["accessToken"]

    status, _ = g.call("GET", f"/api/public/dashboards/{token}", auth=())
    check(status, "opening the public dashboard without a login "
                  "(is anonymous access enabled in grafana.ini?)")
    return token


def team_login(g: Grafana, login: str, password: str) -> None:
    """Create the shared read-only login, or reset its password when needed."""
    status, user = g.call("GET", f"/api/users/lookup?loginOrEmail={login}")
    if status == 404:
        status, user = g.call(
            "POST", "/api/admin/users",
            {"name": "Team", "login": login, "password": password, "OrgId": 1},
        )
        check(status, f"creating the {login} login")
        print(f"Created the team login {login!r} (read-only).")
    else:
        check(status, f"looking up the {login} login")
        status, _ = g.call("GET", "/api/user", auth=(login, password))
        if status != 200:
            # Grafana refuses to set a password that is already in use, so the
            # password is only set when the current one does not work.
            status, _ = g.call("PUT", f"/api/admin/users/{user['id']}/password", {"password": password})
            check(status, f"setting the password of {login}")
            print(f"Reset the password of the team login {login!r}.")

    status, members = g.call("GET", "/api/org/users")
    check(status, "listing the members of the main organization")
    member = next((m for m in members if m["userId"] == user["id"]), None)
    if member is None:
        status, _ = g.call("POST", "/api/org/users", {"loginOrEmail": login, "role": "Viewer"})
        check(status, f"adding {login} to the main organization")
    elif member["role"] != "Viewer":
        status, _ = g.call("PATCH", f"/api/org/users/{user['id']}", {"role": "Viewer"})
        check(status, f"making {login} read-only")
        print(f"Made the team login {login!r} read-only again.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up Grafana: public link and team login.")
    parser.add_argument("--env-file", default=".env", help="file with GRAFANA_* variables (default: .env)")
    args = parser.parse_args()
    read_env_file(Path(args.env_file))
    config = settings()
    g = Grafana(config["url"], "admin", config["admin_password"])

    status, _ = g.call("GET", "/api/health")
    check(status, f"reaching Grafana at {config['url']}")
    status, _ = g.call("GET", "/api/user")
    check(status, "logging in as admin; is GRAFANA_ADMIN_PASSWORD correct?")
    org = public_organization(g)
    token = publish_overview(g, org)
    team_login(g, config["team_login"], config["team_password"])

    base = config["public_url"].rstrip("/")
    print()
    print("Public link of the Overview dashboard (no login needed):")
    print(f"  {base}/public-dashboards/{token}")
    print("Grafana login page, for the team (read-only) and for you (admin):")
    print(f"  {base}/login")


if __name__ == "__main__":
    main()
