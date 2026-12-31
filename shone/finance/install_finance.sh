#!/bin/bash
# Turn on billing, pharmacy and stock (Odoo 16, part of Bahmni Standard) for Shone General Hospital.
# Run on the server as root after install_portal.sh:
#   sudo bash shone/finance/install_finance.sh
# What it does (and logs next to this script):
#   1. adds the "odoo" profile so Odoo, its database and the Bahmni->Odoo sync start with Bahmni
#   2. asks for the Bahmni account the sync reads patients and orders with (kept only in the server .env)
#   3. starts Odoo and waits until it has installed the Bahmni modules (first start can take 10-20 minutes)
#   4. sets up Odoo for Shone (company, ETB, shops, payment schemes, CBHI, sync user, report account)
#   5. starts the sync, so new patients, drugs, tests and orders flow into Odoo
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../../bahmni-standard"
LOG="$HERE/install-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
cd "$STD"
setenv(){ grep -q "^$1=" .env && sed -i "s|^$1=.*|$1=$2|" .env || echo "$1=$2" >> .env; }

log "1/5 Add the odoo profile"
CUR=$(grep '^COMPOSE_PROFILES=' .env | cut -d= -f2)
case ",$CUR," in *,odoo,*|*,bahmni-standard,*) log "   already on: $CUR";; *) setenv COMPOSE_PROFILES "$CUR,odoo"; log "   now: $CUR,odoo";; esac

log "2/5 Bahmni account for the sync (reads new patients, drugs, tests and orders)"
log "   Use an OpenMRS account with admin rights. The password stays in this server's .env only — never commit it."
read -r -p "   OpenMRS username for the sync [admin]: " SU; SU=${SU:-admin}
read -r -s -p "   Password (not shown): " SP; echo
setenv OPENMRS_ATOMFEED_USER "$SU"; setenv OPENMRS_ATOMFEED_PASSWORD "$SP"

log "3/5 Start Odoo and wait for it (first start installs the Bahmni modules)"
docker compose up -d odoodb odoo 2>&1 | tee -a "$LOG"
for i in $(seq 1 120); do
  if docker compose exec -T odoo curl -fs -o /dev/null http://localhost:8069/web/login 2>/dev/null; then log "   Odoo is up"; break; fi
  [ "$i" = 120 ] && { log "   Odoo did not answer after 20 minutes. Check: docker compose logs odoo"; exit 1; }
  sleep 10
done
docker compose exec -T --user root odoo chown -R odoo:odoo /var/lib/odoo/filestore 2>/dev/null || true

log "4/5 Set up Odoo for Shone (a fresh Odoo signs in as admin / admin; the script then changes that password)"
docker compose run --rm --user root -e PORTAL_ENV_FILE=/secrets/shone-portal.env shone-portal \
  python /finance/setup_odoo.py setup --change-admin-password
PW=$(grep '^ODOO_ATOMFEED_PASSWORD=' /opt/shone-bahmni/secrets/shone-portal.env | cut -d= -f2-)
[ -n "$PW" ] && setenv ODOO_ATOMFEED_PASSWORD "$PW"

log "5/5 Start the Bahmni->Odoo sync and reload the portal"
docker compose up -d odoo-connect 2>&1 | tee -a "$LOG"
docker compose up -d --force-recreate shone-portal 2>&1 | tee -a "$LOG"
log "Done. Odoo: http://<server>:8069/web  (admin password: /opt/shone-bahmni/secrets/shone-portal.env, root only)"
log "Next: fill shone/finance/prices.csv and stock_levels.csv, then (preview, then --apply):"
log "  docker compose run --rm --user root shone-portal python /finance/setup_odoo.py prices"
log "  docker compose run --rm --user root shone-portal python /finance/setup_odoo.py stock"
log "  docker compose run --rm --user root shone-portal python /finance/setup_odoo.py users"
