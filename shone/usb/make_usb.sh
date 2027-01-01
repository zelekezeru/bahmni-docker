#!/usr/bin/env bash
# Run on a Mac or laptop that has internet and Docker Desktop. It puts everything the
# Shone server needs on a USB drive, so the server needs no internet or network cable.
#   bash shone/usb/make_usb.sh /Volumes/SHONE
# Format the drive as "MS-DOS (FAT)" first: the server cannot read Mac or exFAT drives.
set -euo pipefail
USB=${1:?Give the USB drive, for example /Volumes/SHONE}
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
die(){ echo "STOPPED: $*" >&2; exit 1; }
[ -d "$USB" ] || die "$USB is not there. Check the drive's name in Finder."
docker info >/dev/null 2>&1 || die "Open Docker Desktop and wait until it says it is running."
FREE=$(df -k "$USB" | awk 'NR==2{print int($4/1048576)}')
[ "$FREE" -ge 15 ] || die "The drive needs at least 15 GB free (it has ${FREE} GB)."
OUT="$USB/shone-install"; mkdir -p "$OUT"

echo "==> 1/4 Docker for the server"
curl -fL -o "$OUT/docker.tgz" https://download.docker.com/linux/static/stable/x86_64/docker-26.1.4.tgz
curl -fL -o "$OUT/docker-compose" https://github.com/docker/compose/releases/download/v2.27.1/docker-compose-linux-x86_64

echo "==> 2/4 The system itself"
git -C "$ROOT" archive --format=tar.gz -o "$OUT/repo.tar.gz" HEAD

echo "==> 3/4 Downloading the program images (several GB; this takes a while)"
export DOCKER_DEFAULT_PLATFORM=linux/amd64
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT; touch "$TMP/env"
cd "$ROOT/bahmni-standard"
compose(){ SHONE_PORTAL_ENV_FILE="$TMP/env" docker compose --profile emr --profile restore --profile openelis --profile reports --profile pacs "$@"; }
IMAGES="$(compose config --images | grep -v '^shone/' | sort -u) alpine:latest"
for i in $IMAGES; do echo "--- $i"; docker pull --platform linux/amd64 "$i"; done
compose build shone-portal

echo "==> 4/4 Writing the images to the drive"
rm -f "$OUT"/images.tar.gz.part-*
# in pieces, because a FAT drive cannot hold a file over 4 GB
docker save $IMAGES shone/portal:1.0 | gzip -1 | split -b 2000m - "$OUT/images.tar.gz.part-"
cp "$HERE/install_from_usb.sh" "$USB/install.sh"
( cd "$OUT" && shasum -a 256 docker.tgz docker-compose repo.tar.gz images.tar.gz.part-* > checksums.sha256 )
sync
echo "Done. Eject the drive in Finder, then plug it into the server."
