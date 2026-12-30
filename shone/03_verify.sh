#!/bin/bash
# Shone General Hospital - Step 3
# Compares record counts in the new Bahmni with the counts saved from the old server.
# Usage:  sudo bash 03_verify.sh /path/to/bahmni-backup-folder
set -u
BACKUP=${1:?Give the path of the backup folder}
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/../bahmni-standard"
source .env
NEW=$(docker compose exec -T openmrsdb mysql -N -u root --password="$MYSQL_ROOT_PASSWORD" "$OPENMRS_DB_NAME" -e "
 SELECT 'patients', COUNT(*) FROM patient WHERE voided=0
 UNION ALL SELECT 'visits', COUNT(*) FROM visit WHERE voided=0
 UNION ALL SELECT 'encounters', COUNT(*) FROM encounter WHERE voided=0
 UNION ALL SELECT 'observations', COUNT(*) FROM obs WHERE voided=0
 UNION ALL SELECT 'orders', COUNT(*) FROM orders WHERE voided=0
 UNION ALL SELECT 'users', COUNT(*) FROM users WHERE retired=0;" 2>/dev/null)
echo "Item           Old server   New version   Result"
FAIL=0
while read -r item old; do
  new=$(echo "$NEW" | awk -v i="$item" '$1==i{print $2}')
  if [ "$old" = "$new" ]; then r="MATCH"; else r="DIFFERENT"; FAIL=1; fi
  printf "%-14s %-12s %-13s %s\n" "$item" "$old" "${new:-?}" "$r"
done < "$BACKUP/record_counts.txt"
[ $FAIL -eq 0 ] && echo "All record counts match." || echo "Some counts differ: do not switch over yet."
exit $FAIL
