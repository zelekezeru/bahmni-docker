#!/bin/bash
# Set up the 34 departments of the Shone site plan as login locations, with the roles that work in each.
# Safe to run again. Nothing is deleted.   sudo bash shone/product/apply_departments.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
CONFIG=${SHONE_CONFIG:-/opt/shone-bahmni/bahmni_config}
FACILITY="$CONFIG/openmrs/apps/facility/facility.json"
[ -f "$FACILITY" ] || FACILITY="$HERE/facility.example.json"   # keep the name and settings already chosen
CONFIG_DIR="$CONFIG" python3 "$HERE/setup_facility.py" --file "$FACILITY" --departments "$HERE/departments/shone-hospital.csv" --keep-profiles
cd "$HERE/../../bahmni-standard"
echo "Enter the OpenMRS admin account when asked."
docker compose run --rm --user root -e PORTAL_ENV_FILE=/secrets/shone-portal.env shone-portal python /setup/setup_access.py setup
docker compose restart shone-portal
echo "Done. Sign out and in again to see the departments."
