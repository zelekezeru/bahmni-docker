#!/usr/bin/env bash
# Run every minute by cron on the server: notes which hardware (MAC) address holds which network address.
# Only devices on the same network segment as the server have one that the server can see.
DIR=${SHONE_DEVICE_DIR:-/opt/shone-bahmni/devices}
mkdir -p "$DIR"; touch "$DIR/neighbours.log" "$DIR/.current"
ip neigh show | awk '/lladdr/ {for (i = 1; i <= NF; i++) if ($i == "lladdr") print $1, $(i+1)}' | sort > "$DIR/.now"
NOW=$(date +%s)
comm -13 "$DIR/.current" "$DIR/.now" | sed "s/^/$NOW /" >> "$DIR/neighbours.log"
mv "$DIR/.now" "$DIR/.current"
chmod 644 "$DIR/neighbours.log"
