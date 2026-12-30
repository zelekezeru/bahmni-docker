#!/usr/bin/env python3
"""Set up this installation for one hospital or clinic.

    sudo python3 shone/product/setup_facility.py                 # asks the questions
    sudo python3 shone/product/setup_facility.py --file my.json  # or reads a filled-in facility file

It writes, in the Bahmni configuration folder:
  openmrs/apps/facility/facility.json    name (English and Amharic), address, phone, plan...
  openmrs/apps/facility/departments.csv  the facility's departments (from a template you can edit)
and then: puts the name on Bahmni's login and home pages, rebuilds the help guide's department
list, and sets which Bahmni parts run for the chosen plan. Run it again any time; the logo and the
name can also be changed later in the EMR Portal (Settings).
Works with Python 3.6+ and only the standard library.
"""
import argparse
import csv
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CONFIG = os.environ.get("CONFIG_DIR", "/opt/shone-bahmni/bahmni_config")
ENV = os.path.join(ROOT, "bahmni-standard", ".env")
TYPES = {"clinic": "Clinic", "primary-hospital": "Primary hospital", "general-hospital": "General hospital"}


def ask(question, default=""):
    answer = input("{}{}: ".format(question, " [{}]".format(default) if default else "")).strip()
    return answer or default


def choose(question, options, default):
    keys = list(options)
    for i, k in enumerate(keys, 1):
        print("  {}. {} — {}".format(i, k, options[k]))
    while True:
        a = ask(question, default)
        if a in options:
            return a
        if a.isdigit() and 1 <= int(a) <= len(keys):
            return keys[int(a) - 1]
        print("  Choose one of the numbers or names above.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="a filled-in facility.json (see facility.example.json)")
    ap.add_argument("--departments", help="your own departments CSV (columns: location_name, amharic_name, section, roles_working_here)")
    ap.add_argument("--keep-profiles", action="store_true", help="do not change which Bahmni parts run")
    args = ap.parse_args()
    if not os.path.isdir(os.path.join(CONFIG, "openmrs")):
        sys.exit("No Bahmni configuration at {}. Restore or install Bahmni first (or set CONFIG_DIR).".format(CONFIG))
    plans = json.load(open(os.path.join(HERE, "plans.json"), encoding="utf-8"))["plans"]
    fdir = os.path.join(CONFIG, "openmrs", "apps", "facility")
    fpath = os.path.join(fdir, "facility.json")
    current = json.load(open(fpath, encoding="utf-8")) if os.path.exists(fpath) else {}

    if args.file:
        data = json.load(open(args.file, encoding="utf-8"))
    else:
        print("\nAbout the hospital or clinic (press Enter to keep what is in brackets)")
        data = dict(current)
        data["name"] = ask("Name in English", current.get("name", ""))
        data["name_am"] = ask("Name in Amharic", current.get("name_am", ""))
        data["short_name"] = ask("Short name", current.get("short_name", data["name"]))
        data["system_name"] = ask("System name shown on every screen", current.get("system_name", data["name"]))
        print("Type of facility:")
        data["type"] = choose("Type", TYPES, current.get("type", "general-hospital"))
        print("Subscription plan:")
        data["plan"] = choose("Plan", {k: "{} — {}".format(v["label"], v["for"]) for k, v in plans.items()},
                              current.get("plan", "hospital" if "hospital" in data["type"] else "clinic-basic"))
        for key, label in (("address", "Address"), ("city", "Town or city"), ("region", "Region"),
                           ("phone", "Phone"), ("email", "Email")):
            data[key] = ask(label, current.get(key, ""))
    if not data.get("name"):
        sys.exit("A name is needed.")
    if data.get("plan") not in plans:
        sys.exit("Unknown plan '{}'. Choose one of: {}".format(data.get("plan"), ", ".join(plans)))
    data.setdefault("country", "ET")
    data.setdefault("currency", "ETB")
    data.setdefault("timezone", "Africa/Addis_Ababa")
    data.setdefault("fiscal_year_end", "07-07")
    data.setdefault("default_language", "am")
    data.setdefault("calendar", "et")  # et = show Ethiopian dates beside Gregorian ones; gc = Gregorian only
    data["departments_file"] = "departments.csv"
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M")

    os.makedirs(fdir, exist_ok=True)
    if os.path.exists(fpath):
        shutil.copy2(fpath, fpath + ".before-" + time.strftime("%Y%m%d-%H%M%S"))
    with open(fpath, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    print("Saved {}".format(fpath))

    dpath = os.path.join(fdir, "departments.csv")
    src = args.departments or os.path.join(HERE, "departments", "{}.csv".format(data.get("type", "general-hospital")))
    if args.departments or not os.path.exists(dpath):
        shutil.copy2(src, dpath)
        print("Departments from {} -> {} (edit this file to match the facility, then run this again)".format(src, dpath))
    else:
        print("Keeping the existing departments in {}".format(dpath))
    with open(dpath, encoding="utf-8-sig") as fh:
        count = sum(1 for _ in csv.DictReader(fh))

    # Name and logo on Bahmni's login and home pages
    wl = os.path.join(CONFIG, "openmrs", "apps", "home", "whiteLabel.json")
    if os.path.exists(wl):
        w = json.load(open(wl, encoding="utf-8"))
        if not os.path.exists(wl + ".before-facility"):
            shutil.copy2(wl, wl + ".before-facility")
        w.setdefault("homePage", {})["header_text"] = "<b>{}</b>{}".format(data.get("system_name") or data["name"], "<br />" + data["name_am"] if data.get("name_am") else "")
        if data.get("logo"):
            w["homePage"]["logo"] = data["logo"]
            w.setdefault("loginPage", {})["logo"] = data["logo"]
        json.dump(w, open(wl, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("Name shown on Bahmni's login and home pages")

    # Help guide and training hub: this facility's departments
    sys.path.insert(0, os.path.join(ROOT, "shone", "ui-and-language"))
    try:
        import guide_source
        out = os.path.join(CONFIG, "openmrs", "apps", "shone-guide")
        if os.path.isdir(out):
            guide_source.build_content_only(dpath, out)
            print("Help guide now lists the {} departments".format(count))
    except Exception as exc:  # the guide may not be installed yet
        print("Help guide not updated yet ({}). Run apply_ui_and_language.sh, then this again.".format(exc))

    # Which Bahmni parts run for this plan
    profiles = ",".join(plans[data["plan"]]["profiles"])
    if not args.keep_profiles and os.path.exists(ENV):
        lines = open(ENV, encoding="utf-8").read().splitlines()
        lines = ["COMPOSE_PROFILES=" + profiles if l.startswith("COMPOSE_PROFILES=") else l for l in lines]
        open(ENV, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("Bahmni parts for the {} plan: {} (start them with: docker compose up -d)".format(plans[data["plan"]]["label"], profiles))
    print("\nDone: {} · {} · {} departments".format(data["name"], plans[data["plan"]]["label"], count))
    print("Next: roles and departments in OpenMRS -> setup_access.py setup; billing (if in the plan) -> install_finance.sh")


if __name__ == "__main__":
    main()
