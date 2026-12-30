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
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/i18n/*/locale_am.json | Amharic for all 791 Bahmni web 1.1.0 screen texts (11 modules) | Staff can use Bahmni in Amharic |
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/apps/home/locale_languages.json and allowed_locales.txt | Amharic, English and the 17 other Bahmni languages on the login page | Language choice |
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/apps/shone-theme/ | Modern theme (CSS) with Inter and Noto Sans Ethiopic fonts (SIL Open Font License) | Easier, modern screens; correct Amharic letters offline |
| 2026-12-30 | bahmni-standard/docker-compose.yml, shone/ui-and-language/proxy/shone-theme.conf | Proxy adds the theme link to every Bahmni page | Theme on all screens without rebuilding Bahmni |
| 2026-12-30 | shone/ui-and-language/*.sh | Apply script; hospital-label and medical-term translation tools (logged, via the OpenMRS API) | Complete, traceable translation of the hospital's own content |
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/i18n/*/locale_{om,ti,so,aa,sid}.json | Afaan Oromo, Tigrinya, Somali: 541 of the 550 short screen words (buttons, labels, menus) drafted; longer messages in English. Afar and Sidaamu Afoo: language added, words in English until translated in the portal | Languages asked for; every file is complete so no screen shows a raw key |
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/apps/home/locale_languages.json, allowed_locales.txt | Login list: am, om, ti, so, aa, sid, en, then the 17 Bahmni languages | Language choice |
| 2026-12-30 | shone/ui-and-language/guide_source.py and bahmni_config_overlay/openmrs/apps/shone-guide/ | ? help panel on every screen (what to do here, next step by role, ask box), first-login tour by role, training hub, Ethiopian date, patient missing-details button, record download | Staff learn Bahmni inside Bahmni |
| 2026-12-30 | shone/ui-and-language/proxy/shone-theme.conf | Adds guide.js to Bahmni, Appointments and OpenELIS pages; sends /openmrs/shone-portal/ to the portal | Guide everywhere; portal gets the OpenMRS sign-in |
| 2026-12-30 | shone/ui-and-language/apply_ui_and_language.sh | Translations copied only where none exist (unless --force-translations) | Words edited in the portal are never overwritten |
| 2026-12-30 | shone/roles-and-access/roles.json, departments.csv | 28 roles built from Bahmni roles and privileges; 34 departments from the survey, each with the roles that work there | Each user sees only their tiles and their departments |
| 2026-12-30 | shone/roles-and-access/setup_access.py | Creates roles, privileges, departments (login locations), phone/national ID fields, portal service account; assigns staff from CSV (preview first, rollback CSV, log) | No manual configuration; several roles per user |
| 2026-12-30 | shone/portal/ | Portal: language dictionary (add language, CSV/PDF import, live edit, publish, history), staff activity reports with role medians and charts (PDF), patient record PDF, staff profile and patient contact details; automatic departments for users given a Shone role | Requests on 30 Dec 2026 |
| 2026-12-30 | shone/portal/patch_registration_config.py | Registration: Contact and ID section (phone, second phone, national ID), search by them, names in Amharic letters allowed | Patient phone and national ID |
| 2026-12-30 | bahmni-standard/docker-compose.yml | New service shone-portal (profile emr) and volume shone-portal-data | Portal runs with Bahmni |
| 2026-12-30 | shone/backup/ | Nightly backup at 01:30 of all databases, patient files, configuration and portal data; keeps 14; optional second disk; LAST_STATUS file | Server had disk trouble |
| 2026-12-30 | shone/finance/setup_odoo.py, install_finance.sh | Odoo 16 on (profile odoo): Shone company in ETB, sync user, shops per department with order routing, Cash/CBHI/Credit/Free/Staff price lists and journals, automatic invoices, no default VAT, CBHI price list set from the patient's CBHI number, read-only report account; fee, stock-level and staff-account loaders (preview first, logged) | Billing and stock built into the system |
| 2026-12-30 | shone/finance/prices.csv, stock_levels.csv | Templates with no prices: the hospital fills its approved fees and minimum stock | Fees are the hospital's decision |
| 2026-12-30 | shone/portal/finance.py, app.py, static/admin.html | Finance and stock tab: revenue by scheme, cashier, department; top items; unpaid; CBHI claim PDF/CSV; low stock; cashier totals in staff report | Finance reports for management |
| 2026-12-30 | shone/roles-and-access/*, portal/patch_registration_config.py | CBHI membership number on registration; privilege Shone Finance Reports; Odoo roles described | CBHI billing |
| 2026-12-30 | shone/ui-and-language/guide_source.py, shone-guide/guide.js | Lessons for cashier, pharmacy dispensing and stock; Odoo link and low-stock list in the ? panel | Staff guidance for billing |
| 2026-12-30 | bahmni-standard/docker-compose.yml | shone-portal mounts ../shone/finance | Run the Odoo setup from the portal container |
| 2026-12-30 | shone/finance/setup_odoo.py | IFRS-style accounts (revenue per service line, CBHI/insurance receivables, inventory, cost of medicines, expenses by nature); item groups mapped to revenue lines; fiscal year ends 7 July; accounting kit (P&L, balance sheet, cash flow, trial balance, ledger, aged receivables, budgets); price-writer account | Accounting to IFRS presentation, Ethiopian fiscal year |
| 2026-12-30 | shone/portal/prices.py, app.py, static/admin.html | Prices tab: view, search, export CSV/PDF; propose one or many (CSV); second person approves or rejects; approved prices written to Odoo and read back; full trail | Prices managed on the portal with approval |
| 2026-12-30 | shone/portal/finance.py, app.py, static/admin.html | Sales performance: billed, collected, bills, patients, average per patient vs previous period; trend; by department, service line, OPD/IPD, ordering doctor, scheme; top items; PDF | Sales performance report |
| 2026-12-30 | shone/roles-and-access/roles.json, setup_access.py | Privileges Shone Price Editor (Super Admin) and Shone Price Approver (Super Admin, Management) | Who may change prices |
| 2026-12-30 | shone/product/ | Facility file (name, Amharic name, plan, contacts, logo), four subscription plans, department templates (clinic, primary hospital, general hospital), setup_facility.py wizard | Replicable to any hospital or clinic |
| 2026-12-30 | shone/portal/facility.py, app.py, static/admin.html | Settings tab: edit name and contacts, upload logo (to Bahmni login/home, portal, PDFs); plan shown; portal features switched by plan; staff photos | Dynamic name and logo; subscription plans; photos |
| 2026-12-30 | shone/portal/reports.py, history.py, finance.py, prices.py | Every PDF shows the facility's logo and name | Same |
| 2026-12-30 | shone/finance/setup_odoo.py, roles-and-access/setup_access.py | Odoo company and roles setup read the facility file (name, address, logo, fiscal year, departments) | Same |
| 2026-12-30 | shone/ui-and-language/guide_source.py, shone-guide/* | Guide, tour, hub and portal link use the facility name; departments from the facility's file; photo step in registration lessons; staff photo in the ? panel | Same |
| 2026-12-30 | shone/portal/patch_registration_config.py | Patient photo box on (camera or upload) | Patient photos |
| 2026-12-30 | shone/ui-and-language/bahmni_config_overlay/openmrs/apps/shone-guide/guide.js, guide.css, guide_source.py | Ethiopian/Gregorian calendar switch: Ethiopian date beside every date on screen, Ethiopian→Gregorian converter, per-user choice, facility default | Staff think in Ethiopian dates; stored data stays Gregorian |
| 2026-12-30 | shone/portal/static/admin.html, shone-guide/guide.css, guide.js, hub.html, shone-theme/theme.css | New look: ink-on-paper palette with one warm accent (Meskel daisy), Atkinson Hyperlegible + Noto Sans Ethiopic; portal side rail that becomes a top tab bar on phones; figures in one ledger strip; help panel as a right drawer or a bottom sheet on phones; ? button can be dragged and stays where it was left; training hub journey as one numbered line | First design rejected as cliché; asked for modern, light, mobile, elegant |
