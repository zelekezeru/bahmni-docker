# One name for the hospital system: inside and outside

The same address, for example `https://shonehospital.com/bahmni/home`, works both ways:

| Where the phone is | How it reaches the server | Needs internet |
|---|---|---|
| Hospital Wi-Fi | The hospital's name server answers with the server's own address | No |
| Anywhere else | Through a Cloudflare Tunnel, after an e-mail code sign-in | Yes |

No router ports are opened. **Get the hospital management's written approval first:** outside access sends
patient information over a foreign service, and health data is protected by law.

## Before you start
1. Change every factory password (`admin`, `superman`). The script refuses to continue otherwise.
2. Buy a domain and add it to a free Cloudflare account (change the domain's name servers to Cloudflare's).
3. Cloudflare > My Profile > API Tokens: create a token with **Edit zone DNS** for this domain only.
4. Cloudflare > Zero Trust > Networks > Tunnels: create a tunnel, copy its token.

## Cloudflare settings (do these BEFORE running the script)
1. **Access > Applications > Add > Self-hosted**, domain = your domain. Policy: *Allow*, only the listed
   staff e-mail addresses; login method: one-time PIN. The free plan covers up to 50 users.
2. In the tunnel, add a **Public hostname** = your domain, service `https://proxy:443`, and under
   TLS settings set **Origin Server Name** to your domain.

Create the Access application first, so the system is never public without it.

## Install
    sudo bash install_remote_access.sh --local-dns

## Make the name work inside the hospital
Either set the router's DHCP "DNS server" to the hospital server (with `--local-dns`), or, if the router can
hold DNS entries itself, add *your domain → server address* there and run without `--local-dns`.
Reconnect the phones to the Wi-Fi afterwards. Phones with "Private DNS" set to a fixed provider must set it to automatic.

## Check
* Phone on hospital Wi-Fi, mobile data off: the sign-in page opens with a padlock, no e-mail code.
* Unplug the router's internet: it still opens.
* Phone on mobile data: Cloudflare asks for an e-mail code, then Bahmni asks for the user name and password.

## Notes
* The billing screen (Odoo) opens only inside the hospital.
* Close outside access at any time: `sudo bash install_remote_access.sh --off`
* When a staff member leaves, remove them from the Access list and disable their Bahmni account.
* Tokens stay in `/opt/shone-bahmni/secrets/` on the server. Never put them in GitHub or a chat.
