#!/usr/bin/env bash
# One name for the hospital system, inside the building and from anywhere.
#   sudo bash install_remote_access.sh            set up
#   sudo bash install_remote_access.sh --local-dns   also run the name server on this machine
#   sudo bash install_remote_access.sh --off      close outside access (inside keeps working)
# Before running, read README.md in this folder: you need a domain on Cloudflare and two tokens.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STD="$HERE/../../bahmni-standard"
BASE=/opt/shone-bahmni
SECRETS=$BASE/secrets
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
cd "$STD"
setenv() { if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi; }
getenv() { grep "^$1=" .env | tail -1 | cut -d= -f2-; }

addprofile() { P=$(getenv COMPOSE_PROFILES); case ",$P," in *,$1,*) ;; *) setenv COMPOSE_PROFILES "${P:+$P,}$1";; esac; }

if [ "${1:-}" = "--off" ]; then
  docker compose rm -sf tunnel
  setenv COMPOSE_PROFILES "$(getenv COMPOSE_PROFILES | tr ',' '\n' | grep -vx remote-access | paste -sd, -)"
  echo "Outside access is closed. Also delete the public hostname in the Cloudflare dashboard."
  exit 0
fi

echo "== 1. Default passwords"
PORT=$(getenv PROXY_HTTPS_PORT); PORT=${PORT:-443}
for pair in admin:Admin123 superman:Admin123; do
  R=$(curl -ks --max-time 20 -u "$pair" "https://localhost:$PORT/openmrs/ws/rest/v1/session" || true)
  case "$R" in
    *'"authenticated":true'*) echo "   The account '${pair%%:*}' still has the factory password. Change it, then run this again."; exit 1;;
    *'"authenticated":false'*) ;;
    *) echo "   Bahmni did not answer on port $PORT. Start it first."; exit 1;;
  esac
done
echo "   changed"

echo "== 2. Your details"
read -rp "   Domain (for example shonehospital.com): " DOMAIN
read -rp "   This server's address on the hospital network [192.168.1.5]: " IP; IP=${IP:-192.168.1.5}
read -rp "   E-mail for certificate notices: " EMAIL
read -rsp "   Cloudflare API token (DNS edit for this domain; not shown): " API; echo
read -rsp "   Cloudflare tunnel token (not shown): " TUN; echo
[ -n "$DOMAIN" ] && [ -n "$API" ] && [ -n "$TUN" ] || { echo "Domain and both tokens are needed."; exit 1; }

umask 077
mkdir -p "$SECRETS" "$BASE/tls" "$BASE/letsencrypt"
echo "dns_cloudflare_api_token = $API" > "$SECRETS/cloudflare.ini"
echo "TUNNEL_TOKEN=$TUN" > "$SECRETS/tunnel.env"
printf 'DOMAIN=%s\nSERVER_IP=%s\n' "$DOMAIN" "$IP" > "$SECRETS/local-dns.env"
echo "$DOMAIN" > "$BASE/domain"

echo "== 3. Certificate (takes a minute or two)"
docker run --rm -v "$BASE/letsencrypt:/etc/letsencrypt" -v "$SECRETS/cloudflare.ini:/cloudflare.ini:ro" \
  certbot/dns-cloudflare certonly --non-interactive --agree-tos -m "$EMAIL" \
  --dns-cloudflare --dns-cloudflare-credentials /cloudflare.ini --dns-cloudflare-propagation-seconds 60 \
  --cert-name hospital -d "$DOMAIN"
bash "$HERE/renew_certificate.sh" --copy-only

echo "== 4. Start"
setenv COMPOSE_FILE "docker-compose.yml:../shone/remote-access/docker-compose.remote-access.yml"
addprofile remote-access
if [ "${1:-}" = "--local-dns" ]; then
  addprofile local-dns
  docker compose up -d --build local-dns
fi
docker compose up -d --force-recreate proxy tunnel

echo "== 5. Renew the certificate by itself"
echo "17 2 * * 1 root /usr/bin/env bash $(readlink -f "$HERE")/renew_certificate.sh >> $BASE/certificate.log 2>&1" > /etc/cron.d/shone-certificate
chmod 644 /etc/cron.d/shone-certificate

SUFFIX=""; [ "$PORT" = 443 ] || SUFFIX=":$PORT"
echo
echo "Done."
echo "  Inside the hospital: https://$DOMAIN$SUFFIX/bahmni/home   (after the name points to $IP, see README.md)"
echo "  From outside:        https://$DOMAIN/bahmni/home          (after the Cloudflare steps in README.md)"
