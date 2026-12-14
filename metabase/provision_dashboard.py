#!/usr/bin/env python3
"""
Build the "Hospitality Intelligence – 2025" dashboard in Metabase from code.

The dashboard (five tabs, ~40 cards and one Period filter) is defined in
dashboard_spec.py. This script talks to the Metabase REST API and:

  1. logs in,
  2. finds the Postgres connection to the `hospitality` database
     (or registers it if it does not exist yet),
  3. waits for Metabase to sync the `hospitality` schema,
  4. creates or reuses the "Hospitality Intelligence" collection,
  5. creates the dashboard, or rebuilds it in place on later runs so its
     URL stays the same; cards from the previous run are archived.

Only the Python standard library is used.

Usage:
    export MB_EMAIL=you@example.com MB_PASSWORD=...
    python3 metabase/provision_dashboard.py            # build / rebuild
    python3 metabase/provision_dashboard.py --verify   # build, then run every card
    python3 metabase/provision_dashboard.py --public   # also create a public read-only link

On a brand-new Metabase (no admin yet) the script first creates the admin
account from MB_EMAIL / MB_PASSWORD, so no clicking through setup is needed.

Environment variables (defaults in brackets):
    MB_URL            Metabase base URL                 [http://localhost:3000]
    MB_EMAIL          Metabase login email              (required)
    MB_PASSWORD       Metabase login password           (required)
    MB_PUBLIC_URL     Public base URL for the shared link   [MB_URL]
    MB_DATABASE_NAME  Name of the existing Metabase database connection to use.
                      When unset, the first Postgres connection whose dbname
                      matches POSTGRES_DB is used.
    POSTGRES_HOST     Host Metabase uses to reach Postgres  [db]
    POSTGRES_PORT     [5432]
    POSTGRES_DB       [hospitality]
    POSTGRES_USER     [hospitality]
    POSTGRES_PASSWORD [hospitality_dev_password]
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dashboard_spec import (  # noqa: E402
    COLLECTION_NAME,
    DASHBOARD_DESCRIPTION,
    DASHBOARD_NAME,
    DEFAULT_PERIOD,
    TABS,
)

PERIOD_PARAM_ID = "period"


# ----------------------------------------------------------------------
# HTTP helpers
# ----------------------------------------------------------------------
class Metabase:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.session = None

    def request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}/api{path}", data=data, method=method
        )
        req.add_header("Content-Type", "application/json")
        if self.session:
            req.add_header("X-Metabase-Session", self.session)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")[:800]
            sys.exit(f"Metabase API error {err.code} on {method} {path}:\n{detail}")
        except urllib.error.URLError as err:
            sys.exit(f"Cannot reach Metabase at {self.base_url}: {err.reason}")
        return json.loads(raw) if raw else None

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body=None):
        return self.request("POST", path, body or {})

    def put(self, path, body):
        return self.request("PUT", path, body)

    def login(self, email, password):
        self.session = self.post(
            "/session", {"username": email, "password": password}
        )["id"]

    def setup_admin_if_new(self, email, password):
        """On a brand-new Metabase, create the admin account with these credentials."""
        props = self.get("/session/properties")
        if props.get("has-user-setup"):
            return False
        self.post(
            "/setup",
            {
                "token": props["setup-token"],
                "user": {
                    "email": email,
                    "password": password,
                    "first_name": "Admin",
                    "last_name": "Hospitality",
                    "site_name": "Hospitality Intelligence",
                },
                "prefs": {"site_name": "Hospitality Intelligence", "allow_tracking": False},
            },
        )
        print(f"Created the Metabase admin account {email}.")
        return True

    def wait_until_healthy(self, timeout_s=300):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.base_url}/api/health", timeout=5) as r:
                    if b"ok" in r.read():
                        return
            except (urllib.error.URLError, OSError):
                pass
            print("  waiting for Metabase to start…")
            time.sleep(5)
        sys.exit(f"Metabase at {self.base_url} did not become healthy.")


def env(name, default=None):
    value = os.environ.get(name, default)
    if value is None:
        sys.exit(f"Missing required environment variable {name}")
    return value


# ----------------------------------------------------------------------
# Database discovery
# ----------------------------------------------------------------------
def find_or_create_database(mb):
    dbname = env("POSTGRES_DB", "hospitality")
    wanted_name = os.environ.get("MB_DATABASE_NAME")
    databases = mb.get("/database")
    databases = databases.get("data", databases) if isinstance(databases, dict) else databases

    for db in databases:
        if wanted_name:
            if db["name"] == wanted_name:
                return db["id"]
        elif db.get("engine") == "postgres" and (db.get("details") or {}).get("dbname") == dbname:
            return db["id"]

    if wanted_name:
        sys.exit(f"No Metabase database connection named {wanted_name!r}")

    print(f"Registering Postgres database '{dbname}' in Metabase…")
    created = mb.post(
        "/database",
        {
            "engine": "postgres",
            "name": "Hospitality Intelligence",
            "details": {
                "host": env("POSTGRES_HOST", "db"),
                "port": int(env("POSTGRES_PORT", "5432")),
                "dbname": dbname,
                "user": env("POSTGRES_USER", "hospitality"),
                "password": env("POSTGRES_PASSWORD", "hospitality_dev_password"),
                "schema-filters-type": "inclusion",
                "schema-filters-patterns": "hospitality",
                "ssl": False,
            },
        },
    )
    return created["id"]


def wait_for_date_field(mb, database_id, timeout_s=180):
    """Return the Metabase field id of hospitality.dim_date.date_key."""
    mb.post(f"/database/{database_id}/sync_schema")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        meta = mb.get(f"/database/{database_id}/metadata?include_hidden=true")
        for table in meta.get("tables", []):
            if table.get("schema") == "hospitality" and table.get("name") == "dim_date":
                for field in table.get("fields", []):
                    if field.get("name") == "date_key":
                        return field["id"]
        print("  waiting for Metabase to sync the hospitality schema…")
        time.sleep(5)
    sys.exit("Timed out waiting for hospitality.dim_date to appear in Metabase.")


# ----------------------------------------------------------------------
# Collection / dashboard
# ----------------------------------------------------------------------
def find_or_create_collection(mb):
    for coll in mb.get("/collection"):
        if coll.get("name") == COLLECTION_NAME and not coll.get("archived"):
            return coll["id"]
    return mb.post(
        "/collection",
        {
            "name": COLLECTION_NAME,
            "description": "Generated by metabase/provision_dashboard.py",
        },
    )["id"]


def collection_items(mb, collection_id, model):
    items = mb.get(f"/collection/{collection_id}/items?models={model}")
    return items.get("data", items) if isinstance(items, dict) else items


def find_or_create_dashboard(mb, collection_id):
    for item in collection_items(mb, collection_id, "dashboard"):
        if item["name"] == DASHBOARD_NAME:
            return item["id"], True
    dash = mb.post(
        "/dashboard",
        {
            "name": DASHBOARD_NAME,
            "description": DASHBOARD_DESCRIPTION,
            "collection_id": collection_id,
        },
    )
    return dash["id"], False


# ----------------------------------------------------------------------
# Cards
# ----------------------------------------------------------------------
def create_card(mb, spec, database_id, date_field_id, collection_id):
    template_tags = {}
    if "{{period}}" in spec["sql"]:
        template_tags["period"] = {
            "id": str(uuid.uuid4()),
            "name": "period",
            "display-name": "Period",
            "type": "dimension",
            "dimension": ["field", date_field_id, None],
            "widget-type": "date/all-options",
        }
    card = mb.post(
        "/card",
        {
            "name": spec["title"],
            "description": spec.get("description"),
            "display": spec["display"],
            "collection_id": collection_id,
            "visualization_settings": spec.get("viz", {}),
            "dataset_query": {
                "type": "native",
                "database": database_id,
                "native": {
                    "query": spec["sql"].strip(),
                    "template-tags": template_tags,
                },
            },
        },
    )
    return card["id"], bool(template_tags)


def text_dashcard(dashcard_id, tab_id, item):
    display = "heading" if item["type"] == "heading" else "text"
    return {
        "id": dashcard_id,
        "card_id": None,
        "dashboard_tab_id": tab_id,
        "row": item["row"],
        "col": item["col"],
        "size_x": item["w"],
        "size_y": item["h"],
        "parameter_mappings": [],
        "visualization_settings": {
            "virtual_card": {
                "name": None,
                "display": display,
                "visualization_settings": {},
                "dataset_query": {},
                "archived": False,
            },
            "text": item["text"],
            "dashcard.background": display != "heading",
        },
    }


def publish(mb, dashboard_id, url_file=None):
    """Enable public sharing and return the dashboard's public (read-only) URL."""
    mb.put("/setting/enable-public-sharing", {"value": True})
    uuid_ = mb.post(f"/dashboard/{dashboard_id}/public_link")["uuid"]
    site = os.environ.get("MB_PUBLIC_URL", mb.base_url).rstrip("/")
    url = f"{site}/public/dashboard/{uuid_}"
    print(f"Public read-only link: {url}")
    if url_file:
        with open(url_file, "w") as f:
            f.write(url + "\n")
    return url


def build(mb, verify=False):
    database_id = find_or_create_database(mb)
    print(f"Using Metabase database id {database_id}")
    date_field_id = wait_for_date_field(mb, database_id)
    collection_id = find_or_create_collection(mb)
    dashboard_id, existed = find_or_create_dashboard(mb, collection_id)

    old_card_ids = [c["id"] for c in collection_items(mb, collection_id, "card")]

    tabs, dashcards, new_card_ids = [], [], []
    next_id = -1
    for tab_index, tab in enumerate(TABS):
        tab_id = -(tab_index + 1)
        tabs.append({"id": tab_id, "name": tab["name"]})
        for item in tab["items"]:
            if item["type"] in ("heading", "text"):
                dashcards.append(text_dashcard(next_id, tab_id, item))
            else:
                card_id, filtered = create_card(
                    mb, item, database_id, date_field_id, collection_id
                )
                new_card_ids.append((card_id, item["title"]))
                mappings = []
                if filtered:
                    mappings.append(
                        {
                            "parameter_id": PERIOD_PARAM_ID,
                            "card_id": card_id,
                            "target": ["dimension", ["template-tag", "period"]],
                        }
                    )
                dashcards.append(
                    {
                        "id": next_id,
                        "card_id": card_id,
                        "dashboard_tab_id": tab_id,
                        "row": item["row"],
                        "col": item["col"],
                        "size_x": item["w"],
                        "size_y": item["h"],
                        "parameter_mappings": mappings,
                        "visualization_settings": {},
                    }
                )
            next_id -= 1

    # Keep existing tab ids on rebuild so Metabase updates rather than recreates.
    if existed:
        current = mb.get(f"/dashboard/{dashboard_id}")
        existing_tabs = current.get("tabs") or []
        for i, tab in enumerate(tabs):
            if i < len(existing_tabs):
                old_id = existing_tabs[i]["id"]
                for dc in dashcards:
                    if dc["dashboard_tab_id"] == tab["id"]:
                        dc["dashboard_tab_id"] = old_id
                tab["id"] = old_id

    mb.put(
        f"/dashboard/{dashboard_id}",
        {
            "description": DASHBOARD_DESCRIPTION,
            "width": "full",
            "parameters": [
                {
                    "id": PERIOD_PARAM_ID,
                    "name": "Period",
                    "slug": "period",
                    "type": "date/all-options",
                    "sectionId": "date",
                    "default": DEFAULT_PERIOD,
                }
            ],
            "tabs": tabs,
            "dashcards": dashcards,
        },
    )

    for card_id in old_card_ids:
        mb.put(f"/card/{card_id}", {"archived": True})

    action = "Rebuilt" if existed else "Created"
    print(
        f"{action} dashboard '{DASHBOARD_NAME}' with {len(tabs)} tabs and "
        f"{len(new_card_ids)} cards ({len(old_card_ids)} old cards archived)."
    )
    print(f"Open it at {mb.base_url}/dashboard/{dashboard_id}")

    if verify:
        failures = 0
        for card_id, title in new_card_ids:
            result = mb.post(f"/card/{card_id}/query")
            error = result.get("error")
            rows = len((result.get("data") or {}).get("rows") or [])
            status = f"ERROR: {error}" if error else f"{rows} rows"
            failures += bool(error) or rows == 0
            print(f"  [{'FAIL' if error or rows == 0 else ' ok '}] {title}: {status}")
        if failures:
            sys.exit(f"{failures} card(s) failed verification.")
        print("All cards returned data.")
    return dashboard_id


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--verify", action="store_true", help="run every card after building"
    )
    parser.add_argument(
        "--public", action="store_true",
        help="enable public sharing and print the read-only public link",
    )
    parser.add_argument(
        "--public-url-file", help="also write the public link to this file"
    )
    args = parser.parse_args()

    mb = Metabase(env("MB_URL", "http://localhost:3000"))
    mb.wait_until_healthy()
    email, password = env("MB_EMAIL"), env("MB_PASSWORD")
    mb.setup_admin_if_new(email, password)
    mb.login(email, password)
    dashboard_id = build(mb, verify=args.verify)
    if args.public:
        publish(mb, dashboard_id, args.public_url_file)


if __name__ == "__main__":
    main()
