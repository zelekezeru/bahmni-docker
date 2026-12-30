#!/bin/bash
# Bring the old server's X-ray pictures into the new image server.
# Use the folder made by 01_backup_old_server.sh. Run after install_radiology.sh
# and before anyone takes new pictures.
#   sudo bash shone/radiology/restore_old_images.sh /path/to/backup-folder
set -eu
B=${1:?give the backup folder}
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/../../bahmni-standard"; set -a; source .env; set +a
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
[ -f "$B/dcm4cheedb_backup.sql" ] && [ -d "$B/dcm4chee_archive" ] || { echo "No image backup in $B"; exit 1; }
su_pg(){ docker compose exec -T pacsdb psql -U postgres "$@"; }

N=$(su_pg -d "$DCM4CHEE_DB_NAME" -tAc "select count(*) from study" 2>/dev/null || echo 0)
[ "$N" = 0 ] || { echo "The new image server already holds $N studies. Nothing changed."; exit 1; }

docker compose stop dcm4chee
su_pg -c "DROP DATABASE $DCM4CHEE_DB_NAME" -c "CREATE DATABASE $DCM4CHEE_DB_NAME OWNER $DCM4CHEE_DB_USERNAME"
# loaded as the image server's own database user, so it owns the tables
docker compose exec -T pacsdb psql -q -U "$DCM4CHEE_DB_USERNAME" -d "$DCM4CHEE_DB_NAME" < "$B/dcm4cheedb_backup.sql" > "$HERE/restore-images.log" 2>&1
su_pg -d "$DCM4CHEE_DB_NAME" -c "UPDATE filesystem SET dirpath='archive' WHERE dirpath LIKE '/%'"
VOL=$(docker volume ls -q | grep -E 'dcm4chee-archive$' | head -1)
[ -n "$VOL" ] || { echo "Image storage not found"; exit 1; }
docker run --rm -v "$VOL":/a -v "$B/dcm4chee_archive":/s:ro alpine cp -a /s/. /a/
docker compose start dcm4chee
echo "Studies now listed: $(su_pg -d "$DCM4CHEE_DB_NAME" -tAc 'select count(*) from study')"
echo "Open three old X-rays in Bahmni to confirm the pictures show. Errors, if any: $HERE/restore-images.log"
