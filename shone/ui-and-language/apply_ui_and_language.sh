#!/bin/bash
# Shone General Hospital - Amharic language and modern theme
# Run on the server AFTER 02_restore_on_new_bahmni.sh (needs the new Bahmni running).
#  - copies the theme, help guide, training hub, translations and language list into the hospital's bahmni_config
#  - turns on Amharic, English and the other Bahmni languages on the login page
#  - restarts the web screens and the proxy
# Usage:  sudo bash shone/ui-and-language/apply_ui_and_language.sh [--force-translations]
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../../bahmni-standard"
CONFIG=${SHONE_CONFIG:-/opt/shone-bahmni/bahmni_config}
LOG="$HERE/apply-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
[ -d "$CONFIG/openmrs" ] || { echo "No bahmni_config at $CONFIG. Run 02_restore_on_new_bahmni.sh first."; exit 1; }

STAMP=$(date +%Y%m%d-%H%M)
log "Saving a copy of the current configuration: $CONFIG.before-language-$STAMP"
cp -a "$CONFIG" "$CONFIG.before-language-$STAMP"

log "Copying the theme, help guide and training hub (always the newest)"
mkdir -p "$CONFIG/openmrs/apps"
cp -a "$HERE/bahmni_config_overlay/openmrs/apps/shone-theme" "$HERE/bahmni_config_overlay/openmrs/apps/shone-guide" "$CONFIG/openmrs/apps/"
cp -a "$HERE/bahmni_config_overlay/openmrs/i18n/shone-guide/locale_en.json" "$CONFIG/openmrs/i18n/shone-guide/" 2>/dev/null || \
  { mkdir -p "$CONFIG/openmrs/i18n/shone-guide"; cp -a "$HERE/bahmni_config_overlay/openmrs/i18n/shone-guide/locale_en.json" "$CONFIG/openmrs/i18n/shone-guide/"; }
# The help guide lists this facility's own departments (set by shone/product/setup_facility.py)
if [ -f "$CONFIG/openmrs/apps/facility/departments.csv" ]; then
  python3 "$HERE/guide_source.py" "$CONFIG/openmrs/apps/facility/departments.csv" "$CONFIG/openmrs/apps/shone-guide" | tee -a "$LOG"
fi
# Translations: once the Shone portal is in use, words edited there must not be overwritten.
# So translation files are copied only where none exist yet, unless --force-translations is given.
if [ "${1:-}" = "--force-translations" ]; then CPFLAG="-a"; log "Replacing all translation files (--force-translations)"; else CPFLAG="-an"; fi
log "Copying translations (Amharic, Afaan Oromo, Tigrinya, Somali, Afar, Sidaamu Afoo) and the language list"
cp $CPFLAG "$HERE/bahmni_config_overlay/openmrs/i18n/." "$CONFIG/openmrs/i18n/"
mkdir -p "$CONFIG/openmrs/apps/home"
# Bahmni ships its own language list (no Amharic), so add ours to it instead of skipping an existing file.
python3 - "$HERE/bahmni_config_overlay/openmrs/apps/home/locale_languages.json" "$CONFIG/openmrs/apps/home/locale_languages.json" <<'PY' | tee -a "$LOG"
import io, json, os, sys
def load(p):
    with io.open(p, encoding="utf-8-sig") as f:
        return json.load(f)["locales"]
ours = load(sys.argv[1])
have = load(sys.argv[2]) if os.path.exists(sys.argv[2]) else []
names = {x["code"]: x for x in ours}
names.update({x["code"]: x for x in have if x["code"] not in names})
order = [x["code"] for x in ours] + [x["code"] for x in have if x["code"] not in {o["code"] for o in ours}]
with io.open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(json.dumps({"locales": [names[c] for c in order]}, ensure_ascii=False, indent=2) + u"\n")
print("Language list: " + ", ".join(order))
PY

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
cd "$STD"; set -a; source .env; [ -n "${SHONE_OVERRIDES:-}" ] && source "$SHONE_OVERRIDES"; set +a
LOCALES=$(cat "$HERE/allowed_locales.txt")
docker compose exec -T openmrsdb mysql -u root --password="$MYSQL_ROOT_PASSWORD" "$OPENMRS_DB_NAME" -e "
 INSERT INTO global_property (property, property_value, uuid) VALUES ('locale.allowed.list', '${LOCALES}', UUID())
   ON DUPLICATE KEY UPDATE property_value = VALUES(property_value);
 SELECT property, property_value FROM global_property WHERE property IN ('locale.allowed.list','default_locale');" 2>&1 | tee -a "$LOG"

log "Restarting the web screens and the proxy"
docker compose restart bahmni-web proxy 2>&1 | tee -a "$LOG"
log "Done. On the login page choose 'አማርኛ'. To undo: restore $CONFIG.before-language-$STAMP"
