# One system for any hospital or clinic

Everything in this repository is written once and set up per facility. A new site only fills in
**who it is** (name, logo, address), **which plan** it subscribes to, and **its departments**.
Nothing about Shone is hard-coded any more: every page, PDF and setup script reads the facility file.

## Where the facility lives
On the server, in the Bahmni configuration folder (so every page can fetch it):

| File | What |
|---|---|
| `openmrs/apps/facility/facility.json` | name in English and Amharic, short name, type, plan, address, town, region, phone, email, logo, currency, time zone, fiscal year end |
| `openmrs/apps/facility/departments.csv` | the facility's departments, their Amharic names and the roles that work there |
| `openmrs/apps/facility/logo.png` | the logo (uploaded in the EMR Portal → Settings) |

Read by: Bahmni's login and home pages (name and logo), the help guide and training hub, the EMR Portal
title, every PDF (staff, finance, sales, CBHI claim, price list, medical record), the Odoo company
(name, address, logo, fiscal year) and the roles setup (hospital location and departments).

## Set up a new facility
```bash
sudo python3 shone/product/setup_facility.py          # asks: name, Amharic name, type, plan, address...
# or: sudo python3 shone/product/setup_facility.py --file my-facility.json --departments my-departments.csv
```
Then the normal steps: `apply_ui_and_language.sh`, `install_portal.sh`, and `install_finance.sh` if the plan has billing.
The name, Amharic name, contact details and logo can be changed any time by a Super Admin in the
**EMR Portal → Settings**; every change is kept in the change history.

## Plans (`plans.json`)
| Plan | For | Runs | Portal features |
|---|---|---|---|
| Clinic Basic | small clinic | EMR | help guide, languages, patient details, record PDF, staff profile, backups |
| Clinic Plus | clinic with billing | EMR + Odoo | + billing, prices with approval, finance, sales, stock, staff reports |
| Hospital | primary/general hospital | EMR + lab (OpenELIS) + Odoo + reports | + CBHI claims, language dictionary |
| Hospital Complete | everything | all of Bahmni Standard | + imaging archive (PACS) |

`setup_facility.py` sets which Bahmni parts run for the plan; the portal turns its features on or off by
plan (a feature outside the plan answers "not in your plan"). The monthly price per plan is left empty in
`plans.json` for you to set; plan changes are a one-line edit and a rerun.

## Department templates (`departments/`)
`clinic.csv` (6), `primary-hospital.csv` (19), `general-hospital.csv` (34, from the Shone survey). Copy one,
edit it to match the facility, and pass it with `--departments`.

## Photos
* **Patients:** Bahmni's registration form has a photo box on the new and edit patient forms — take it with the
  camera, or upload a picture. The setup makes sure it is switched on.
* **Staff (doctors, nurses, everyone):** in the ? panel → "My photo, phone and national ID"; also asked at
  first sign-in. Photos are kept by the portal (resized, 400 px) and shown in the help panel.
