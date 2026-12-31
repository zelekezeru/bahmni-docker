#!/bin/bash
# Connect the X-ray computer (VXvue) to Bahmni through Bahmni's own image server.
# Run on the server as root, after the switch-over (the old server's image
# service uses the same port).
#   sudo bash shone/radiology/install_radiology.sh              # use the tests you have
#   sudo bash shone/radiology/install_radiology.sh --add-basic  # also add common X-ray tests
# Safe to run again.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/../../bahmni-standard"
CONFIG=/opt/shone-bahmni/bahmni_config
LOG="$HERE/install-$(date +%Y%m%d-%H%M).log"
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
die(){ log "STOPPED: $*"; exit 1; }
[ "$(id -u)" = 0 ] || die "run with sudo"
cd "$STD"; set -a; source .env; set +a

log "1/7 Checking the server"
MEM=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
[ "$MEM" -ge 2000 ] || log "WARNING: only ${MEM} MB of memory free; the image server needs about 2000 MB"
log "Free disk: $(df -h --output=avail /var/lib | tail -1 | tr -d ' ') (each X-ray picture takes about 10-30 MB)"
if ss -ltnH 'sport = :11112' 2>/dev/null | grep -q . && ! docker compose ps --status running --services 2>/dev/null | grep -qx dcm4chee; then
  die "port 11112 is already in use, probably by the old image service. Run this after 04_switch_over.sh."
fi

log "2/7 Turning on the image server"
CUR=$(grep '^COMPOSE_PROFILES=' .env | cut -d= -f2-)
case ",$CUR," in
  *,pacs,*|*,bahmni-standard,*) ;;
  *) sed -i "s/^COMPOSE_PROFILES=.*/COMPOSE_PROFILES=${CUR:+$CUR,}pacs/" .env; export COMPOSE_PROFILES="${CUR:+$CUR,}pacs" ;;
esac
docker compose up -d 2>&1 | tee -a "$LOG"

pq(){ docker compose exec -T pacsdb psql -v ON_ERROR_STOP=1 -U "$PACS_INTEGRATION_DB_USERNAME" -d "$PACS_INTEGRATION_DB_NAME" -tAc "$1"; }
log "3/7 Waiting for the order link to create its tables (first start takes a few minutes)"
for i in $(seq 1 90); do
  pq "select count(*) from order_type" >/dev/null 2>&1 && break
  [ "$i" = 90 ] && die "tables not ready. Look at: docker compose logs pacs-integration"
  sleep 10
done

log "4/7 Telling Bahmni where to send radiology orders"
pq "INSERT INTO modality (id,name,description,ip,port,timeout) VALUES (1,'DCM4CHEE','DCM4CHEE PACS','dcm4chee',2575,3000)
    ON CONFLICT (id) DO UPDATE SET ip='dcm4chee', port=2575" >/dev/null
pq "INSERT INTO order_type (id,name,modality_id) VALUES (1,'Radiology Order',1) ON CONFLICT (id) DO UPDATE SET modality_id=1" >/dev/null
docker compose exec -T openmrsdb mysql -u root --password="$MYSQL_ROOT_PASSWORD" "$OPENMRS_DB_NAME" -e \
  "UPDATE global_property SET property_value='DCM4CHEE@dcm4chee:11112' WHERE property='pacsquery.pacsConfig';" 2>&1 | grep -v Warning | tee -a "$LOG" || true

log "5/7 Test codes and dashboard (you will be asked for the Bahmni admin password)"
docker compose run --rm --user root -v "$HERE:/radiology" -v "$CONFIG:/config" shone-portal \
  python /radiology/setup_radiology.py --config /config "$@"

log "6/7 Restarting the image services"
docker compose restart pacs-integration dcm4chee proxy 2>&1 | tee -a "$LOG"

log "7/7 Checking that the image server answers"
for i in $(seq 1 30); do
  bash "$HERE/check.sh" echo >>"$LOG" 2>&1 && break
  [ "$i" = 30 ] && die "no answer on port 11112. Look at: docker compose logs dcm4chee"
  sleep 10
done
log "DONE. Server side is ready."
log "Now set up the X-ray computer and change the image console password: see shone/radiology/README.md"
