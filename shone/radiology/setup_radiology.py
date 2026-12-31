#!/usr/bin/env python3
"""Give every radiology test the code Bahmni needs to send it to the X-ray computer.

Without a "PACS Procedure Code" on the test, an order never reaches the worklist.
Also adds the image section to the patient dashboard if it is missing.
Safe to run again: it only adds what is missing.

    python setup_radiology.py --config /config              # code the tests you already have
    python setup_radiology.py --config /config --add-basic  # also add common X-ray tests
"""
import argparse
import csv
import getpass
import json
import os
import re
import shutil
import sys

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OPENMRS = os.environ.get("OPENMRS_URL", "http://openmrs:8080/openmrs") + "/ws/rest/v1"
SOURCE = "PACS Procedure Code"
CLASSES = {"radiology", "radiology/imaging procedure"}
ORDER_SET = "Radiology Orders"
FULL = "custom:(uuid,display,set,retired,conceptClass:(uuid,name),setMembers:(uuid),mappings:(uuid,display,conceptReferenceTerm:(uuid,code,conceptSource:(uuid,name))))"
PACS_PANEL = {
    "translationKey": "DASHBOARD_TITLE_PACS_KEY", "type": "pacsOrders", "orderType": "Radiology Order",
    "displayOrder": 11,
    "dashboardConfig": {"pacsImageUrl": "/oviyam2/oviyam?patientID={{patientID}}&accessionNumber={{orderNumber}}",
                        "numberOfVisits": 4},
}


class Api:
    def __init__(self, user, password):
        self.s = requests.Session()
        self.s.auth = (user, password)
        r = self.s.get(f"{OPENMRS}/session", timeout=30)
        if not r.ok or not r.json().get("authenticated"):
            sys.exit("Sign-in failed. Check the admin username and password.")

    def get(self, path, **params):
        r = self.s.get(f"{OPENMRS}/{path}", params=params, timeout=60)
        r.raise_for_status()
        return r.json()

    def post(self, path, body):
        r = self.s.post(f"{OPENMRS}/{path}", json=body, timeout=60)
        if not r.ok:
            raise RuntimeError(f"{path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}

    def named(self, path, name, **params):
        """First result whose name is exactly this one (any letter case)."""
        for item in self.get(path, q=name, **params).get("results", []):
            if (item.get("name") or item.get("display") or "").strip().lower() == name.lower():
                return item
        return None


def concept(api, uuid):
    return api.get(f"concept/{uuid}", v=FULL)


def walk(api, root_uuid, seen=None):
    """Every radiology concept under the order set, sets and tests."""
    seen = set() if seen is None else seen
    for member in concept(api, root_uuid).get("setMembers", []):
        if member["uuid"] in seen:
            continue
        seen.add(member["uuid"])
        c = concept(api, member["uuid"])
        if c.get("retired"):
            continue
        yield c
        if c.get("set"):
            yield from walk(api, c["uuid"], seen)


def is_test(c):
    return (c.get("conceptClass") or {}).get("name", "").lower() in CLASSES


def has_code(c):
    for m in c.get("mappings", []):
        term = m.get("conceptReferenceTerm") or {}
        if (term.get("conceptSource") or {}).get("name") == SOURCE:
            return True
    return False


def make_code(name):
    return "XR-" + re.sub(r"[^A-Z0-9]+", "-", name.upper().replace("X-RAY", "")).strip("-")[:40]


def basic_tests():
    with open(os.path.join(HERE, "xray_tests.csv"), encoding="utf-8") as f:
        return [(row["name"], row["code"]) for row in csv.DictReader(f)]


def add_basic(api, root, present):
    cls = api.named("conceptclass", "Radiology/Imaging Procedure") or api.named("conceptclass", "Radiology")
    na = api.named("conceptdatatype", "N/A")
    if not cls or not na:
        sys.exit("This server has no radiology concept class. Add the tests in OpenMRS first.")
    new = []
    for title, _ in basic_tests():
        if title.lower() in present:
            continue
        found = api.named("concept", title, v="custom:(uuid,display)")
        if not found:
            found = api.post("concept", {"names": [{"name": title, "locale": "en",
                                                    "conceptNameType": "FULLY_SPECIFIED"}],
                                         "datatype": na["uuid"], "conceptClass": cls["uuid"]})
            print(f"  + test {title}")
        new.append(found["uuid"])
    if new:
        current = [m["uuid"] for m in concept(api, root).get("setMembers", [])]
        api.post(f"concept/{root}", {"setMembers": current + [u for u in new if u not in current]})


def order_set(api):
    root = api.named("concept", ORDER_SET, v="custom:(uuid,display)")
    if not root:
        sys.exit(f"No '{ORDER_SET}' list found. Is this the hospital's restored database?")
    return root["uuid"]


def code_tests(api, root):
    source = api.named("conceptsource", SOURCE)
    if not source:
        source = api.post("conceptsource", {"name": SOURCE, "description": "Codes sent to the X-ray computer"})
    same_as = api.named("conceptmaptype", "SAME-AS")
    codes = {n.lower(): c for n, c in basic_tests()}
    done, kept, failed = 0, 0, []
    for c in walk(api, root):
        if not is_test(c):
            continue
        if has_code(c):
            kept += 1
            continue
        name = c["display"]
        code = codes.get(name.lower()) or make_code(name)
        try:
            terms = api.get("conceptreferenceterm", codeOrName=code, source=source["uuid"],
                            v="custom:(uuid,code)").get("results", [])
            term = next((t for t in terms if t.get("code") == code), None)
            if not term:
                term = api.post("conceptreferenceterm",
                                {"code": code, "name": name[:250], "conceptSource": source["uuid"]})
            api.post(f"concept/{c['uuid']}/mapping",
                     {"conceptReferenceTerm": term["uuid"], "conceptMapType": same_as["uuid"]})
            done += 1
            print(f"  + {name}  ->  {code}")
        except (RuntimeError, requests.RequestException) as e:
            failed.append(f"{name}: {e}")
    print(f"Test codes: {done} added, {kept} already there, {len(failed)} failed.")
    for line in failed:
        print("  ! " + line)
    if not done and not kept:
        print("No radiology tests found. Run again with --add-basic to add the common X-ray tests.")
    return not failed


def dashboard(config_dir):
    path = os.path.join(config_dir, "openmrs", "apps", "clinical", "dashboard.json")
    if not os.path.exists(path):
        print(f"Dashboard: {path} not found, not changed.")
        return
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        sections = data["general"]["sections"]
    except (ValueError, KeyError):
        print("Dashboard: the file could not be read safely, not changed.")
        return
    items = sections.values() if isinstance(sections, dict) else sections
    if any(s.get("type") == "pacsOrders" for s in items):
        print("Dashboard: image section already there.")
        return
    shutil.copy2(path, path + ".before-radiology")
    if isinstance(sections, dict):
        sections["pacs"] = PACS_PANEL
    else:
        sections.append(PACS_PANEL)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print("Dashboard: image section added.")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--add-basic", action="store_true", help="add common X-ray tests from xray_tests.csv")
    p.add_argument("--config", help="bahmni_config folder")
    p.add_argument("--user", default=os.environ.get("ADMIN_USER"))
    args = p.parse_args()
    user = args.user or input("Bahmni admin username: ")
    api = Api(user, os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: "))
    root = order_set(api)
    if args.add_basic:
        add_basic(api, root, {c["display"].lower() for c in walk(api, root)})
    ok = code_tests(api, root)
    if args.config:
        dashboard(args.config)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
