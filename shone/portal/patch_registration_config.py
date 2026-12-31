#!/usr/bin/env python3
"""Add phone, second phone and national ID to the registration screen, allow
search by them, and let names be typed in Amharic (Ethiopic) letters.
Keeps a dated copy of app.json first. Safe to run again."""
import json, os, shutil, sys, time
cfg = sys.argv[1] if len(sys.argv) > 1 else "/opt/shone-bahmni/bahmni_config"
path = os.path.join(cfg, "openmrs", "apps", "registration", "app.json")
if not os.path.exists(path):
    sys.exit(f"Not found: {path}")
shutil.copy2(path, f"{path}.before-shone-{time.strftime('%Y%m%d-%H%M%S')}")
data = json.load(open(path, encoding="utf-8"))
c = data.setdefault("config", {})
info = c.setdefault("patientInformation", {})
info["contactAndId"] = {"title": "Contact and ID", "translationKey": "Contact and ID", "order": 1,
                        "attributes": ["phoneNumber", "alternatePhoneNumber", "nationalId", "cbhiNumber"]}
# do not show the same field twice in another section
for name, sec in info.items():
    if name != "contactAndId" and isinstance(sec, dict) and isinstance(sec.get("attributes"), list):
        sec["attributes"] = [a for a in sec["attributes"] if a not in ("phoneNumber", "alternatePhoneNumber", "nationalId", "cbhiNumber")]
hidden = info.get("hidden", {}).get("attributes", [])
info.setdefault("hidden", {})["attributes"] = [a for a in hidden if a not in ("phoneNumber", "alternatePhoneNumber", "nationalId")]
c["disablePhotoCapture"] = False  # photo from the webcam or from a file, on the new and edit forms
search = c.setdefault("patientSearch", {})
search["customAttributes"] = {"label": "Phone or national ID", "placeholder": "Phone or national ID",
                              "fields": ["phoneNumber", "alternatePhoneNumber", "nationalId", "cbhiNumber"]}
val = c.setdefault("fieldValidation", {})
ETH = "\\u1200-\\u139F\\u2D80-\\u2DDF\\uAB00-\\uAB2F"
for f, msg in (("givenName", "first name"), ("middleName", "father's name"), ("familyName", "grandfather's name")):
    val[f] = {"pattern": f"[a-zA-Z{ETH}'\\- ]{{0,}}", "errorMessage": f"The {msg} can use English or Amharic letters, space, ' and -."}
val["phoneNumber"] = {"pattern": "\\+?[0-9 ]{9,15}", "errorMessage": "Phone: 9 to 15 digits, for example 0911234567 or +251911234567."}
val["alternatePhoneNumber"] = val["phoneNumber"]
val["cbhiNumber"] = {"pattern": "[0-9A-Za-z/ \\-]{3,30}", "errorMessage": "CBHI number: 3 to 30 letters, digits, / or -."}
val["nationalId"] = {"pattern": "[0-9A-Za-z \\-]{6,20}", "errorMessage": "National ID: 6 to 20 letters or digits."}
json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"Updated {path} (copy kept next to it)")
