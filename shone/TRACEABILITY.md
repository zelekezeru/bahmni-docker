# Change record — Shone deployment branch

Base: upstream `Bahmni/bahmni-docker` tag `1.0.1-standard` (commit 25408c9).
Every Shone change is listed here and in the git history of this branch.

| Date | File | Change | Reason |
|---|---|---|---|
| 2026-12-30 | bahmni-standard/.env | `TZ=Africa/Addis_Ababa` | Correct clinic times |
| 2026-12-30 | bahmni-standard/.env | `COMPOSE_PROFILES=emr` | Start with the EMR, add lab/PACS/reports one by one |
| 2026-12-30 | bahmni-standard/.env | `CONFIG_VOLUME=/opt/shone-bahmni/bahmni_config` | Use the hospital's own configuration |
| 2026-12-30 | bahmni-standard/.env | OpenMRS DB `mysql:8.0`; OpenELIS and Odoo 10 DB `postgres:9.6`; Odoo DB `postgres:16.1` | Empty databases, so the hospital's data is restored instead of demo data (per Bahmni migration guide) |
| 2026-12-30 | bahmni-standard/.env | `OMRS_JAVA_MEMORY_OPTS='-Xms2g -Xmx4g'` | Old server had only ~900 MB, too slow for the hospital |
| 2026-12-30 | bahmni-standard/.env | `PROXY_HTTP_PORT=8081`, `PROXY_HTTPS_PORT=8443` | Test beside the live 0.93 on the same server |
| 2026-12-30 | bahmni-standard/docker-compose.yml | proxy ports read from `PROXY_HTTP_PORT` / `PROXY_HTTPS_PORT` (default 80/443) | Same as above |
| 2026-12-30 | shone/*.sh | backup, restore, verify and switch-over scripts | Repeatable, logged migration with record-count checks |
