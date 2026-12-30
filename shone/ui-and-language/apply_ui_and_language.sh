#!/bin/bash
# Shone General Hospital - Amharic language and modern theme
# Run on the server AFTER 02_restore_on_new_bahmni.sh (needs the new Bahmni running).
#  - copies the Amharic screen translations, language list and theme into the hospital's bahmni_config
#  - turns on Amharic, English and the other Bahmni languages on the login page
#  - restarts the web screens and the proxy
# Usage:  sudo bash shone/ui-and-language/apply_ui_and_language.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../../bahmni-standard"
CONFIG=/opt/shone-bahmni/bahmni_config
LOG="$HERE/apply-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
[ -d "$CONFIG/openmrs" ] || { echo "No bahmni_config at $CONFIG. Run 02_restore_on_new_bahmni.sh first."; exit 1; }

STAMP=$(date +%Y%m%d-%H%M)
log "Saving a copy of the current configuration: $CONFIG.before-language-$STAMP"
cp -a "$CONFIG" "$CONFIG.before-language-$STAMP"

log "Copying Amharic translations, language list and theme"
cp -a "$HERE/bahmni_config_overlay/openmrs/." "$CONFIG/openmrs/"

# Shone's own screens (dashboards, forms, custom buttons) may have their own English labels.
# List any of those that still have no Amharic text, so they can be translated too.
python3 - "$CONFIG" "$HERE/untranslated_shone_labels.csv" <<'PY' | tee -a "$LOG"
import json, os, sys, glob, csv
cfg, out = sys.argv[1], sys.argv[2]
rows = []
for en in glob.glob(os.path.join(cfg, "openmrs/i18n/*/locale_en.json")):
    am = en.replace("locale_en.json", "locale_am.json")
    try:
        e = json.load(open(en, encoding="utf-8"))
        a = json.load(open(am, encoding="utf-8")) if os.path.exists(am) else {}
    except Exception as ex:
        print("WARN could not read", en, ex); continue
    for k, v in e.items():
        if isinstance(v, str) and k not in a:
            rows.append([os.path.basename(os.path.dirname(en)), k, v, ""])
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["module", "key", "english", "amharic"]); w.writerows(rows)
print(f"{len(rows)} hospital-specific labels need Amharic text: see {out}")
PY

log "Turning on the languages on the login page"
cd "$STD"; source .env
LOCALES=$(cat "$HERE/allowed_locales.txt")
docker compose exec -T openmrsdb mysql -u root --password="$MYSQL_ROOT_PASSWORD" "$OPENMRS_DB_NAME" -e "
 INSERT INTO global_property (property, property_value, uuid) VALUES ('locale.allowed.list', '${LOCALES}', UUID())
   ON DUPLICATE KEY UPDATE property_value = VALUES(property_value);
 SELECT property, property_value FROM global_property WHERE property IN ('locale.allowed.list','default_locale');" 2>&1 | tee -a "$LOG"

log "Restarting the web screens and the proxy"
docker compose restart bahmni-web proxy 2>&1 | tee -a "$LOG"
log "Done. On the login page choose 'አማርኛ'. To undo: restore $CONFIG.before-language-$STAMP"
