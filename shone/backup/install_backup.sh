#!/bin/bash
# Turn on the nightly backup (01:30). Optional: a second disk path for an extra copy.
#   sudo bash shone/backup/install_backup.sh [/mnt/backupdisk]
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
install -m 750 "$HERE/nightly_backup.sh" /usr/local/sbin/shone-nightly-backup
COPY=${1:-}
echo "30 1 * * * root BACKUP_COPY_TO=$COPY /usr/local/sbin/shone-nightly-backup >> /var/log/shone-backup.log 2>&1" > /etc/cron.d/shone-backup
chmod 644 /etc/cron.d/shone-backup
echo "Nightly backup on (01:30). Run one now to test:  sudo /usr/local/sbin/shone-nightly-backup && cat /opt/shone-bahmni/backups/LAST_STATUS"
