#!/usr/bin/env bash
# Shone General Hospital EMR: one command to install or update.
#
#   ./deploy.sh local                          test copy on this Mac or laptop (empty test data)
#   sudo ./deploy.sh server                    on the hospital server
#   sudo ./deploy.sh server /data/backup-dir   server, restoring a backup you already made
#
#   ./deploy.sh local status | logs | stop     look at or stop the test copy
#
# Safe to run again. It never deletes data, and it never switches staff over to the
# new system: that stays a separate step (shone/04_switch_over.sh).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
STD="$HERE/bahmni-standard"
MODE=${1:-}
say(){ printf '\n==> %s\n' "$*"; }
die(){ printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

case "$MODE" in local|server) ;; *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 1;; esac

command -v docker >/dev/null || die "Docker is not installed. Mac: install Docker Desktop. Server: see shone/README.md step 2."
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing (the 'docker compose' command)."
docker info >/dev/null 2>&1 || die "Docker is not running. Mac: open Docker Desktop and wait for it. Server: systemctl start docker (and run with sudo)."
command -v python3 >/dev/null || die "python3 is needed."
command -v curl >/dev/null || die "curl is needed."

if [ "$MODE" = local ]; then
  BASE=${SHONE_HOME:-$HOME/shone-bahmni}
  export SHONE_CONFIG="$BASE/config" SHONE_SECRETS_DIR="$BASE/secrets" SHONE_OVERRIDES="$BASE/local.env"
  mkdir -p "$SHONE_CONFIG" "$SHONE_SECRETS_DIR" "$BASE/devices"
  if [ ! -f "$SHONE_OVERRIDES" ]; then
    cat > "$SHONE_OVERRIDES" <<ENV
# Settings for the test copy on this computer only. They replace the server values in .env.
CONFIG_VOLUME="$SHONE_CONFIG"
SHONE_SECRETS_DIR="$SHONE_SECRETS_DIR"
SHONE_PORTAL_ENV_FILE="$SHONE_SECRETS_DIR/shone-portal.env"
SHONE_DEVICE_DIR="$BASE/devices"
COMPOSE_PROFILES=emr
OPENMRS_DB_IMAGE_NAME=bahmni/openmrs-db:1.0.0-standard
OMRS_JAVA_MEMORY_OPTS="-Xms512m -Xmx2g"
PROXY_HTTP_PORT=8081
PROXY_HTTPS_PORT=8443
ENV
  fi
  set -a; . "$STD/.env"; . "$SHONE_OVERRIDES"; set +a
else
  [ "$(id -u)" = 0 ] || die "Run with sudo on the server."
  [ "$(uname -s)" = Linux ] || die "'server' is for the Linux server. On a Mac use: ./deploy.sh local"
  export SHONE_CONFIG=/opt/shone-bahmni/bahmni_config SHONE_SECRETS_DIR=/opt/shone-bahmni/secrets
  unset SHONE_OVERRIDES
  set -a; . "$STD/.env"; set +a
  mkdir -p /opt/shone-bahmni/devices
fi
mkdir -p "$SHONE_SECRETS_DIR"; chmod 700 "$SHONE_SECRETS_DIR"; touch "$SHONE_SECRETS_DIR/shone-portal.env"
cd "$STD"

case "${2:-}" in
  status) exec docker compose ps ;;
  logs)   exec docker compose logs -f --tail=100 openmrs shone-portal proxy ;;
  stop)   exec docker compose stop ;;
esac

URL="https://localhost:${PROXY_HTTPS_PORT}"
wait_for_emr(){
  say "Waiting for the EMR to start (the first time can take 20 to 40 minutes)"
  local i
  for i in $(seq 1 240); do
    curl -kfs -o /dev/null "$URL/openmrs/ws/rest/v1/session" && { echo "EMR is up."; return 0; }
    [ $((i % 6)) = 0 ] && echo "  still starting... $((i / 6)) min"
    sleep 10
  done
  die "The EMR did not start in 40 minutes. See why with: docker compose logs openmrs   (in bahmni-standard). Then run this again."
}

say "OpenMRS administrator account (to set up roles, departments and patient fields)"
if [ -z "${OPENMRS_ADMIN_PASSWORD:-}" ]; then
  if [ "$MODE" = local ]; then
    read -r -p "Username [superman]: " U; read -r -s -p "Password [Enter for the Bahmni default]: " P; echo
    U=${U:-superman}; P=${P:-Admin123}
  else
    read -r -p "Username: " U; read -r -s -p "Password (not shown): " P; echo
    [ -n "$U" ] && [ -n "$P" ] || die "Username and password are needed."
  fi
  export OPENMRS_ADMIN_USER="$U" OPENMRS_ADMIN_PASSWORD="$P"
fi

# Server, first time only: bring the hospital's data across. Never restore over data that exists.
if [ "$MODE" = server ] && [ ! -f /opt/shone-bahmni/.data-restored ]; then
  if docker volume ls -q | grep -q 'openmrsdbdata$'; then
    [ ! -f /opt/shone-bahmni/.restore-started ] || die "An earlier restore did not finish. Check the restore-*.log in shone/ before going on."
    echo "A database is already here, so nothing is restored."
  else
    BACKUP=${2:-}
    if [ -z "$BACKUP" ]; then
      [ -d /opt/bahmni-web/etc/bahmni_config ] || [ -d /var/www/bahmni_config ] \
        || die "No data found. Give the backup folder:  sudo ./deploy.sh server /path/to/backup-folder"
      BACKUP=/data/bahmni-backup-$(date +%Y%m%d-%H%M)
      say "Backing up the old Bahmni to $BACKUP (read only; the old system keeps running)"
      bash "$HERE/shone/01_backup_old_server.sh" "$BACKUP"
      grep -q ' ERROR ' "$BACKUP/backup.log" && die "The backup reported errors. See $BACKUP/backup.log"
    fi
    say "Restoring the hospital's data into the new version"
    touch /opt/shone-bahmni/.restore-started
    bash "$HERE/shone/02_restore_on_new_bahmni.sh" "$BACKUP"
    wait_for_emr
    bash "$HERE/shone/03_verify.sh" "$BACKUP" || echo "WARNING: record counts differ. Do NOT switch staff over until this is explained."
  fi
  touch /opt/shone-bahmni/.data-restored
  rm -f /opt/shone-bahmni/.restore-started
  cd "$STD"
fi

say "Downloading and starting Bahmni (the first time needs internet and several GB)"
[ -n "${SHONE_OFFLINE:-}" ] || docker compose pull --ignore-buildable || echo "Could not download everything; using the images already here."
docker compose up -d bahmni-config
for i in $(seq 1 60); do [ -f "$SHONE_CONFIG/.seeded" ] && break; sleep 2; done
[ -d "$SHONE_CONFIG/openmrs" ] || die "The configuration folder $SHONE_CONFIG is still empty. See: docker compose logs bahmni-config"
docker compose up -d
wait_for_emr

say "Shone look, languages and help"
bash "$HERE/shone/ui-and-language/apply_ui_and_language.sh"
if [ ! -f "$SHONE_CONFIG/openmrs/apps/facility/facility.json" ]; then
  say "Hospital name and departments"
  CONFIG_DIR="$SHONE_CONFIG" python3 "$HERE/shone/product/setup_facility.py" --file "$HERE/shone/product/facility.example.json" --keep-profiles \
    --departments "$HERE/shone/product/departments/shone-hospital.csv"
fi
wait_for_emr

say "Shone portal, roles and departments"
bash "$HERE/shone/portal/install_portal.sh"

if [ "$MODE" = server ]; then
  say "Recycle bin and nightly backup"
  bash "$HERE/shone/recycle/install_recycle_bin.sh"
  bash "$HERE/shone/backup/install_backup.sh"
fi
wait_for_emr

IP=localhost
[ "$MODE" = server ] && IP=$(hostname -I | awk '{print $1}')
say "Done"
echo "Bahmni:  https://$IP:${PROXY_HTTPS_PORT}/"
echo "Portal:  https://$IP:${PROXY_HTTPS_PORT}/openmrs/shone-portal/"
echo "The browser warns about the certificate: choose Advanced, then continue."
[ "$MODE" = server ] && [ "$PROXY_HTTPS_PORT" != 443 ] && echo "This is the test address. When staff have checked it, go live with: sudo bash shone/04_switch_over.sh"
exit 0
