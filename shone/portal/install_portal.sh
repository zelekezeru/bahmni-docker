#!/bin/bash
# Shone portal: install and connect it to Bahmni. Run on the server as root,
# after the restore (02) and after apply_ui_and_language.sh.
#   sudo bash shone/portal/install_portal.sh
# Safe to run again. Writes a log next to this script.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../../bahmni-standard"
CONFIG=${SHONE_CONFIG:-/opt/shone-bahmni/bahmni_config}
SECRETS=${SHONE_SECRETS_DIR:-/opt/shone-bahmni/secrets}
ENVF="$SECRETS/shone-portal.env"
LOG="$HERE/install-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
rand(){ LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 28; }
cd "$STD"; set -a; source .env; [ -n "${SHONE_OVERRIDES:-}" ] && source "$SHONE_OVERRIDES"; set +a

mkdir -p "$SECRETS"; chmod 700 "$SECRETS"; touch "$ENVF"; chmod 600 "$ENVF"
setkey(){ local rest; rest=$(grep -v "^$1=" "$ENVF" || true); { [ -z "$rest" ] || printf '%s\n' "$rest"; echo "$1=$2"; } > "$ENVF"; }

log "1/6 Read-only database account for staff reports and medical record PDFs"
if ! grep -q '^REPORTS_DB_PASSWORD=' "$ENVF"; then
  P=$(rand)
  docker compose exec -T openmrsdb mysql -u root --password="$MYSQL_ROOT_PASSWORD" -e "
    CREATE USER IF NOT EXISTS 'shone_reports'@'%' IDENTIFIED BY '$P';
    ALTER USER 'shone_reports'@'%' IDENTIFIED BY '$P';
    GRANT SELECT ON \`$OPENMRS_DB_NAME\`.* TO 'shone_reports'@'%'; FLUSH PRIVILEGES;" 2>&1 | grep -v Warning | tee -a "$LOG" || true
  setkey REPORTS_DB_USER shone_reports; setkey REPORTS_DB_PASSWORD "$P"
fi
if ! grep -q '^OPENELIS_DB_PASSWORD=' "$ENVF"; then
  P=$(rand)
  if docker compose exec -T openelisdb psql -U "$OPENELIS_DB_USER" -d "$OPENELIS_DB_NAME" -c "
      DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='shone_reports') THEN CREATE ROLE shone_reports LOGIN; END IF; END \$\$;
      ALTER ROLE shone_reports PASSWORD '$P';
      GRANT USAGE ON SCHEMA clinlims TO shone_reports; GRANT SELECT ON ALL TABLES IN SCHEMA clinlims TO shone_reports;" >>"$LOG" 2>&1; then
    setkey OPENELIS_DB_USER shone_reports; setkey OPENELIS_DB_PASSWORD "$P"
  else
    log "   OpenELIS not reachable now: lab results per technician will show as 'not available'. Run this script again later."
  fi
fi

log "2/6 Let the portal write translations, the language list and the facility settings (name, logo)"
mkdir -p "$CONFIG/openmrs/i18n" "$CONFIG/openmrs/apps/home" "$CONFIG/openmrs/apps/facility"
if [ "$(id -u)" = 0 ]; then
  chgrp -R 1500 "$CONFIG/openmrs/i18n" "$CONFIG/openmrs/apps/home" "$CONFIG/openmrs/apps/facility"
  chmod -R g+rwX "$CONFIG/openmrs/i18n" "$CONFIG/openmrs/apps/home" "$CONFIG/openmrs/apps/facility"
else
  chmod -R a+rwX "$CONFIG/openmrs/i18n" "$CONFIG/openmrs/apps/home" "$CONFIG/openmrs/apps/facility"   # test copy on a laptop
fi
[ -f "$CONFIG/openmrs/apps/facility/facility.json" ] || log "   No facility set up yet: run  sudo python3 shone/product/setup_facility.py  (name, plan, departments)"

log "3/6 Build and start the portal (needs internet once, for Python packages)"
[ -n "${SHONE_OFFLINE:-}" ] || docker compose build shone-portal 2>&1 | tail -5 | tee -a "$LOG"
docker compose up -d shone-portal proxy 2>&1 | tee -a "$LOG"

log "4/6 Roles, departments, staff and patient fields (you will be asked for the OpenMRS admin password)"
docker compose run --rm --user root -e PORTAL_ENV_FILE=/secrets/shone-portal.env -e OPENMRS_ADMIN_USER -e OPENMRS_ADMIN_PASSWORD shone-portal python /setup/setup_access.py setup

log "5/6 Registration screen: phone, second phone and national ID; search by phone or ID; Amharic names allowed"
python3 "$HERE/patch_registration_config.py" "$CONFIG" 2>&1 | tee -a "$LOG"

log "6/6 Restart so everything is picked up"
docker compose up -d --force-recreate shone-portal 2>&1 | tee -a "$LOG"
docker compose restart bahmni-web proxy 2>&1 | tee -a "$LOG"
log "Done. Portal: https://<server>/openmrs/shone-portal/  (sign in to Bahmni first as a super admin)"
log "Next: fill shone/roles-and-access/staff_assignments.csv and run (preview, then --apply):"
log "  docker compose run --rm --user root shone-portal python /setup/setup_access.py staff"
