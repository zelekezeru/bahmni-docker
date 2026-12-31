#!/bin/bash
# Reads concepts_for_amharic.csv after the 'amharic' column is filled in, and adds each Amharic
# name to OpenMRS through its REST API (so search and history are kept correct).
# Every change is recorded by OpenMRS with the user who ran it. Empty rows are skipped.
# Usage:  sudo bash shone/ui-and-language/import_concept_translations.sh <openmrs-username>
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
USER_NAME=${1:?Give an OpenMRS admin username}
read -r -s -p "Password for $USER_NAME: " PW; echo
cd "$HERE/../../bahmni-standard"; source .env
URL="https://localhost:${PROXY_HTTPS_PORT:-443}/openmrs/ws/rest/v1"
LOG="$HERE/concept-import-$(date +%Y%m%d-%H%M).log"
python3 - "$HERE/concepts_for_amharic.csv" "$URL" "$USER_NAME" "$PW" "$LOG" <<'PY'
import csv, json, ssl, sys, urllib.request, base64
src, url, user, pw, log = sys.argv[1:6]
ctx = ssl._create_unverified_context()
auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()
ok = fail = 0
with open(log, "a", encoding="utf-8") as L:
    for r in csv.DictReader(open(src, encoding="utf-8")):
        am = (r.get("amharic") or "").strip()
        if not am: continue
        body = json.dumps({"name": am, "locale": "am", "localePreferred": True, "conceptNameType": "FULLY_SPECIFIED"}).encode()
        req = urllib.request.Request(f"{url}/concept/{r['uuid']}/name", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": auth})
        try:
            urllib.request.urlopen(req, context=ctx); ok += 1; L.write(f"OK   {r['uuid']} {r['english']} -> {am}\n")
        except Exception as e:
            fail += 1; L.write(f"FAIL {r['uuid']} {r['english']}: {e}\n")
print(f"{ok} Amharic names added, {fail} failed. Details in {log}")
PY
