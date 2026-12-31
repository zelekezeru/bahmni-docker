#!/bin/bash
# Test the image server. Run on the Bahmni server:
#   sudo bash shone/radiology/check.sh echo
#   sudo bash shone/radiology/check.sh worklist
#   sudo bash shone/radiology/check.sh send-test --order ORD-12
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
docker image inspect shone/radiology-check:1.0 >/dev/null 2>&1 || docker build -q -t shone/radiology-check:1.0 "$HERE" >/dev/null
exec docker run --rm --network host shone/radiology-check:1.0 "$@"
