#!/bin/bash
# Adds the Amharic text you typed into untranslated_shone_labels.csv (column 'amharic')
# to the hospital's own locale_am.json files. Rows left empty are skipped.
# Usage:  sudo bash shone/ui-and-language/apply_hospital_label_translations.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
python3 - /opt/shone-bahmni/bahmni_config "$HERE/untranslated_shone_labels.csv" <<'PY'
import csv, json, os, sys
cfg, src = sys.argv[1], sys.argv[2]
done = 0
for r in csv.DictReader(open(src, encoding="utf-8")):
    if not r["amharic"].strip(): continue
    p = os.path.join(cfg, "openmrs/i18n", r["module"], "locale_am.json")
    d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    d[r["key"]] = r["amharic"].strip()
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2); done += 1
print(done, "labels added")
PY
cd "$HERE/../../bahmni-standard" && docker compose restart bahmni-web
