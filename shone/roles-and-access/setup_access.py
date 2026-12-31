#!/usr/bin/env python3
"""Set up Shone roles, departments, staff/patient fields and staff accounts in OpenMRS.

Run it inside the shone-portal container (it has Python and requests):

    cd /opt/shone-bahmni/bahmni-docker/bahmni-standard
    docker compose run --rm shone-portal python /setup/setup_access.py setup
    docker compose run --rm shone-portal python /setup/setup_access.py staff            # preview
    docker compose run --rm shone-portal python /setup/setup_access.py staff --apply    # make the changes

'setup' is safe to run again: it only adds what is missing and updates the Shone roles.
'staff' never removes a role that is not a Shone role, except when --strict is given.
Every change is written to /setup/logs/access_<time>.log, and old roles to a rollback CSV.
"""
import argparse
import csv
import getpass
import json
import os
import secrets
import string
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OPENMRS = os.environ.get("OPENMRS_URL", "http://openmrs:8080/openmrs") + "/ws/rest/v1"
SECRETS_FILE = os.environ.get("PORTAL_ENV_FILE", "/secrets/shone-portal.env")
STAMP = time.strftime("%Y%m%d-%H%M%S")
os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
LOG = open(os.path.join(HERE, "logs", f"access_{STAMP}.log"), "w", encoding="utf-8")

SERVICE_USERNAME = "shone-portal-service"
SERVICE_ROLE = "Shone Portal Service"
SERVICE_PRIVILEGES = ["Get People", "Edit People", "Get Patients", "Get Providers", "Manage Providers",
                      "Get Users", "Get Person Attribute Types", "Get Provider Attribute Types",
                      "Get Locations", "Get Roles", "Get Concepts"]
PERSON_ATTRS = [("phoneNumber", "Phone number"), ("alternatePhoneNumber", "Second phone number"),
                ("nationalId", "National ID (Fayda)"), ("cbhiNumber", "CBHI membership number")]
PROVIDER_ATTRS = [("Phone Number", "org.openmrs.customdatatype.datatype.FreeTextDatatype", 1),
                  ("National ID", "org.openmrs.customdatatype.datatype.FreeTextDatatype", 1),
                  ("Login Locations", "org.openmrs.customdatatype.datatype.LocationDatatype", None)]


def say(msg):
    print(msg)
    LOG.write(time.strftime("%H:%M:%S ") + msg + "\n")
    LOG.flush()


class Api:
    def __init__(self, user, password):
        self.s = requests.Session()
        self.s.auth = (user, password)
        r = self.s.get(f"{OPENMRS}/session")
        if not r.ok or not r.json().get("authenticated"):
            sys.exit("Sign-in failed. Check the admin username and password.")

    def get(self, path, **params):
        r = self.s.get(f"{OPENMRS}/{path}", params=params, timeout=30)
        r.raise_for_status()
        return r.json()

    def all(self, path, **params):
        out, start = [], 0
        while True:
            page = self.get(path, startIndex=start, limit=100, **params)
            out += page.get("results", [])
            if not any(l.get("rel") == "next" for l in page.get("links", [])):
                return out
            start += 100

    def post(self, path, body):
        r = self.s.post(f"{OPENMRS}/{path}", json=body, timeout=30)
        if not r.ok:
            raise RuntimeError(f"{path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}

    def delete(self, path):
        self.s.delete(f"{OPENMRS}/{path}", timeout=30)


def by_name(items, key="display"):
    return {i.get("name") or i.get(key): i for i in items}


def ensure_privilege(api, privs, name, description):
    if name not in privs:
        privs[name] = api.post("privilege", {"name": name, "description": description})
        say(f"  + privilege {name}")


def setup(api, args):
    roles_cfg = json.load(open(os.path.join(HERE, "roles.json"), encoding="utf-8"))["roles"]
    privs = by_name(api.all("privilege", v="default"))
    roles = by_name(api.all("role", v="default"))
    ensure_privilege(api, privs, "Shone Dictionary Admin", "Manage languages and translations in the Shone General Hospital EMR Portal")
    ensure_privilege(api, privs, "Shone Staff Reports", "See staff activity reports in the Shone General Hospital EMR Portal")
    ensure_privilege(api, privs, "Shone Finance Reports", "See revenue, CBHI claims and stock reports in the Shone General Hospital EMR Portal")
    ensure_privilege(api, privs, "Shone Price Editor", "Propose price changes in the Shone General Hospital EMR Portal")
    ensure_privilege(api, privs, "Shone Price Approver", "Approve price changes proposed by someone else")

    say("Roles:")
    for rc in roles_cfg:
        inherited, privileges = [], []
        for name in rc["inherits"]:
            if name in roles:
                inherited.append(roles[name]["uuid"])
            else:
                say(f"  ! {rc['name']}: Bahmni role '{name}' not found on this server, skipped")
        for name in rc["privileges"]:
            if name in privs:
                privileges.append(privs[name]["uuid"])
            else:
                say(f"  ! {rc['name']}: privilege '{name}' not found, skipped")
        body = {"description": f"{rc['does']['en']} | {rc['am']}", "inheritedRoles": inherited,
                "privileges": privileges}
        if rc["name"] in roles:
            api.post(f"role/{roles[rc['name']]['uuid']}", body)
            say(f"  = {rc['name']} updated")
        else:
            roles[rc["name"]] = api.post("role", {"name": rc["name"], **body})
            say(f"  + {rc['name']} created")

    say("Patient fields:")
    pats = by_name(api.all("personattributetype", v="default"))
    for name, desc in PERSON_ATTRS:
        if name in pats:
            say(f"  = {name} already exists")
        else:
            api.post("personattributetype", {"name": name, "description": desc, "format": "java.lang.String",
                                             "searchable": True})
            say(f"  + {name}")

    say("Staff fields:")
    prats = by_name(api.all("providerattributetype", v="default"))
    for name, datatype, max_occurs in PROVIDER_ATTRS:
        if name in prats:
            say(f"  = {name} already exists")
        else:
            body = {"name": name, "description": name, "datatypeClassname": datatype, "minOccurs": 0}
            if max_occurs:
                body["maxOccurs"] = max_occurs
            api.post("providerattributetype", body)
            say(f"  + {name}")

    say("Departments (login locations):")
    tags = by_name(api.all("locationtag", v="default"))
    for t in ("Login Location", "Visit Location"):
        if t not in tags:
            tags[t] = api.post("locationtag", {"name": t})
            say(f"  + tag {t}")
    locations = api.all("location", v="full")
    by_loc = {l["name"]: l for l in locations}
    parent = by_loc.get(args.hospital) or next(
        (l for l in locations if any(t["display"] == "Visit Location" for t in l.get("tags") or [])), None)
    if not parent:
        parent = api.post("location", {"name": args.hospital, "tags": [tags["Visit Location"]["uuid"]]})
        say(f"  + hospital location {args.hospital}")
    say(f"  departments go under: {parent['display'] if 'display' in parent else parent['name']}")
    for row in csv.DictReader(open(facility_file("departments.csv"), encoding="utf-8")):
        name = row["location_name"]
        if name in by_loc:
            loc = by_loc[name]
            tag_names = {t["display"] for t in loc.get("tags") or []}
            if "Login Location" not in tag_names:
                api.post(f"location/{loc['uuid']}",
                         {"tags": [t["uuid"] for t in loc.get("tags") or []] + [tags["Login Location"]["uuid"]]})
                say(f"  ~ {name}: tagged as login location")
            else:
                say(f"  = {name}")
        else:
            api.post("location", {"name": name, "description": row["amharic_name"],
                                  "parentLocation": parent["uuid"], "tags": [tags["Login Location"]["uuid"]]})
            say(f"  + {name}")

    say("Portal service account:")
    privs = by_name(api.all("privilege", v="default"))
    svc_privs = [privs[p]["uuid"] for p in SERVICE_PRIVILEGES if p in privs]
    missing = [p for p in SERVICE_PRIVILEGES if p not in privs]
    if missing:
        say(f"  ! privileges not found (skipped): {', '.join(missing)}")
    if SERVICE_ROLE in roles:
        api.post(f"role/{roles[SERVICE_ROLE]['uuid']}", {"privileges": svc_privs})
    else:
        roles[SERVICE_ROLE] = api.post("role", {"name": SERVICE_ROLE, "description": "Used only by the Shone General Hospital EMR Portal",
                                                "privileges": svc_privs})
    users = api.get("user", q=SERVICE_USERNAME, v="default").get("results", [])
    if users and os.path.exists(SECRETS_FILE) and not args.reset_service_password:
        say(f"  = {SERVICE_USERNAME} exists, password kept in {SECRETS_FILE}")
    else:
        password = strong_password()
        if users:
            api.post(f"password/{users[0]['uuid']}", {"newPassword": password})
            say(f"  ~ {SERVICE_USERNAME} password reset")
        else:
            person = api.post("person", {"names": [{"givenName": "Shone", "familyName": "Portal"}], "gender": "O"})
            api.post("user", {"username": SERVICE_USERNAME, "password": password, "person": person["uuid"],
                              "roles": [roles[SERVICE_ROLE]["uuid"]]})
            say(f"  + {SERVICE_USERNAME} created")
        os.makedirs(os.path.dirname(SECRETS_FILE), exist_ok=True)
        with open(SECRETS_FILE, "w") as fh:
            fh.write(f"PORTAL_SERVICE_USER={SERVICE_USERNAME}\nPORTAL_SERVICE_PASSWORD={password}\n")
        os.chmod(SECRETS_FILE, 0o600)
        say(f"  password written to {SECRETS_FILE} (only root can read it)")
    say("Setup finished. Now restart the portal: docker compose up -d shone-portal")


def strong_password():
    chars = string.ascii_letters + string.digits
    return "Sh1!" + "".join(secrets.choice(chars) for _ in range(24))


def department_roles():
    out = {}
    for row in csv.DictReader(open(facility_file("departments.csv"), encoding="utf-8")):
        for role in filter(None, row["roles_working_here"].split(";")):
            out.setdefault(role.strip(), []).append(row["location_name"])
    return out


def staff(api, args):
    shone_roles = {r["name"] for r in json.load(open(os.path.join(HERE, "roles.json"), encoding="utf-8"))["roles"]}
    roles = by_name(api.all("role", v="default"))
    locations = {l["name"]: l for l in api.all("location", v="default")}
    prats = by_name(api.all("providerattributetype", v="default"))
    dept_roles = department_roles()
    rollback = open(os.path.join(HERE, "logs", f"rollback_roles_{STAMP}.csv"), "w", newline="", encoding="utf-8")
    rb = csv.writer(rollback)
    rb.writerow(["username", "roles_before"])
    new_passwords = []
    mode = "APPLY" if args.apply else "PREVIEW (nothing is changed; add --apply)"
    say(f"Staff assignments — {mode}")
    for row in csv.DictReader(open(args.file, encoding="utf-8")):
        username = row["username"].strip()
        if not username or username.startswith("example."):
            continue
        wanted = [r.strip() for r in row.get("shone_roles", "").split(";") if r.strip()]
        bad = [r for r in wanted if r not in shone_roles or r not in roles]
        if bad:
            say(f"  ! {username}: unknown role(s) {bad} — row skipped. Run 'setup' first or fix the name.")
            continue
        locs = [l.strip() for l in row.get("login_locations", "").split(";") if l.strip()]
        if not locs:  # nothing listed: use the departments where these roles work
            locs = sorted({l for r in wanted for l in dept_roles.get(r, [])})
        unknown = [l for l in locs if l not in locations]
        if unknown:
            say(f"  ! {username}: department(s) not found {unknown} — row skipped")
            continue
        found = api.get("user", q=username, v="full").get("results", [])
        user = next((u for u in found if u.get("username") == username), None)
        if not user:
            if not (row.get("given_name") and row.get("family_name")):
                say(f"  ! {username}: no such user; add given_name and family_name to create one")
                continue
            say(f"  + {username}: will be created with {wanted} in {locs}")
            if not args.apply:
                continue
            person = api.post("person", {"names": [{"givenName": row["given_name"], "familyName": row["family_name"]}],
                                         "gender": (row.get("gender") or "U")[:1].upper()})
            password = strong_password()
            user = api.post("user", {"username": username, "password": password, "person": person["uuid"],
                                     "roles": [roles[r]["uuid"] for r in wanted],
                                     "userProperties": {"forcePassword": "true"}})
            user = api.get(f"user/{user['uuid']}", v="full")
            new_passwords.append((username, password))
        before = [r["display"] for r in user.get("roles") or []]
        keep = [r for r in before if r not in shone_roles and not args.strict] + \
               [r for r in before if r in ("Provider", "System Developer") and args.strict]
        final = sorted(set(keep + wanted))
        rb.writerow([username, ";".join(before)])
        say(f"  {username}: roles {before} -> {final}; departments {locs}")
        if not args.apply:
            continue
        api.post(f"user/{user['uuid']}", {"roles": [roles[r]["uuid"] for r in final if r in roles]})
        provider = ensure_provider(api, user)
        set_provider_attrs(api, provider, prats, locations, locs, row)
    rollback.close()
    if new_passwords:
        path = os.path.join(HERE, "logs", f"new_staff_passwords_{STAMP}.csv")
        with open(path, "w", newline="") as fh:
            csv.writer(fh).writerows([("username", "temporary_password")] + new_passwords)
        os.chmod(path, 0o600)
        say(f"Temporary passwords for new staff: {path} (they must change it at first sign-in). Delete after handing out.")
    say("Done.")


def ensure_provider(api, user):
    person_uuid = user["person"]["uuid"]
    for p in api.get("provider", q=user["username"], v="full").get("results", []):
        if (p.get("person") or {}).get("uuid") == person_uuid:
            return p
    for p in api.get("provider", q=user["person"].get("display", ""), v="full").get("results", []):
        if (p.get("person") or {}).get("uuid") == person_uuid:
            return p
    p = api.post("provider", {"person": person_uuid, "identifier": user["username"]})
    say(f"    + staff (provider) record made for {user['username']}")
    return api.get(f"provider/{p['uuid']}", v="full")


def set_provider_attrs(api, provider, prats, locations, locs, row):
    current = [a for a in provider.get("attributes") or [] if not a.get("voided")]
    login_type = prats["Login Locations"]["uuid"]
    have = {(a.get("value") or {}).get("uuid") if isinstance(a.get("value"), dict) else a.get("value")
            for a in current if a["attributeType"]["uuid"] == login_type}
    want = {locations[l]["uuid"] for l in locs}
    for a in current:
        if a["attributeType"]["uuid"] == login_type:
            v = a.get("value")
            v = v.get("uuid") if isinstance(v, dict) else v
            if v not in want:
                api.delete(f"provider/{provider['uuid']}/attribute/{a['uuid']}")
    for uuid in want - have:
        api.post(f"provider/{provider['uuid']}/attribute", {"attributeType": login_type, "value": uuid})
    for col, type_name in (("phone_number", "Phone Number"), ("national_id", "National ID")):
        value = (row.get(col) or "").strip()
        if value:
            for a in current:
                if a["attributeType"]["uuid"] == prats[type_name]["uuid"]:
                    api.delete(f"provider/{provider['uuid']}/attribute/{a['uuid']}")
            api.post(f"provider/{provider['uuid']}/attribute",
                     {"attributeType": prats[type_name]["uuid"], "value": value})


def facility_file(name):
    for d in ("/config/openmrs/apps/facility", HERE):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return os.path.join(HERE, name)


def facility_name():
    p = facility_file("facility.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8")).get("name") or "Hospital"
    return "Shone General Hospital"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--hospital", default=facility_name())
    s.add_argument("--reset-service-password", action="store_true")
    t = sub.add_parser("staff")
    t.add_argument("--file", default=os.path.join(HERE, "staff_assignments.csv"))
    t.add_argument("--apply", action="store_true")
    t.add_argument("--strict", action="store_true",
                   help="also remove non-Shone roles (keeps Provider and System Developer)")
    args = ap.parse_args()
    user = os.environ.get("OPENMRS_ADMIN_USER") or input("OpenMRS admin username: ")
    password = os.environ.get("OPENMRS_ADMIN_PASSWORD") or getpass.getpass("Password (not shown): ")
    api = Api(user, password)
    say(f"Signed in as {user}. Log: {LOG.name}")
    setup(api, args) if args.cmd == "setup" else staff(api, args)


if __name__ == "__main__":
    main()
