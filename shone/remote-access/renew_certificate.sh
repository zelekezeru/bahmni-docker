#!/usr/bin/env bash
# Run weekly by cron. Renews the certificate when it is close to expiry and reloads the web server.
set -euo pipefail
BASE=/opt/shone-bahmni
STD="$(cd "$(dirname "$0")/../../bahmni-standard" && pwd)"
if [ "${1:-}" != "--copy-only" ]; then
  docker run --rm -v "$BASE/letsencrypt:/etc/letsencrypt" -v "$BASE/secrets/cloudflare.ini:/cloudflare.ini:ro" \
    certbot/dns-cloudflare renew --quiet
fi
cp -L "$BASE/letsencrypt/live/hospital/fullchain.pem" "$BASE/tls/cert.pem"
cp -L "$BASE/letsencrypt/live/hospital/privkey.pem" "$BASE/tls/key.pem"
chmod 644 "$BASE/tls/cert.pem"; chmod 600 "$BASE/tls/key.pem"
if [ "${1:-}" != "--copy-only" ]; then
  cd "$STD" && docker compose exec -T proxy httpd -k graceful
fi
