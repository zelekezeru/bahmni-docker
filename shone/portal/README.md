# Shone General Hospital EMR Portal

A small service next to Bahmni, at `https://<server>/openmrs/shone-portal/`. Sign in to Bahmni first;
the portal checks your Bahmni session on every request. Every change and every download is kept in
the portal's history with who and when.

| Part | Who | What |
|---|---|---|
| Language dictionary | Super Admin, Dictionary Admin | All Bahmni screen words and the help-guide words, per language. Add a language (code + name), type translations live, import a CSV or PDF (preview first), export CSV, publish to Bahmni. Words not translated yet show in English. Placeholders like `{{name}}` are checked. |
| Staff reports | Super Admin (privilege "Shone Staff Reports") | Per person and date range: days on Bahmni, patients registered, visits, patients seen, records, observations, lab/imaging/drug orders, lab results (from OpenELIS), admissions, discharges, surgeries (main surgeon and team), appointments, sign-ins, logged actions. Each role compared with its median. Charts. PDF for all staff and for one person, with their activity log. |
| Finance and stock | Super Admin, Management, Auditor (privilege "Shone Finance Reports"); low stock also Pharmacist and Store Keeper | Collected and billed, by scheme, cashier and department; top items; unpaid; CBHI claim PDF/CSV; items below minimum. |
| Patient record PDF | Clinical, registration and ward roles | From the ? panel on any patient screen: demographics, contact, diagnoses, medicines, orders, every visit and record. Marked confidential; each download logged. |
| Patient contact details | Registration roles, OPD and Emergency doctors | The ? panel shows when a patient has no phone or national ID, with a button to add them. |
| Staff profile | Everyone | At sign-in, staff without a phone number or national ID are asked to add them. |

Install: `sudo bash shone/portal/install_portal.sh` (see the main README, step 3c).

Secrets live only on the server in `/opt/shone-bahmni/secrets/shone-portal.env` (service account, read-only
database accounts). They are never in git.

## Notes
* "Sign-ins" and "Logged actions" need Bahmni's audit log switched on (it is on in Bahmni Standard; check Admin → Audit log shows entries).
* Lab results per technician read OpenELIS's `result` table. If the count shows "not available", set `OPENELIS_RESULTS_SQL` in the secrets file.
* Counts are a starting point for a conversation, not a score: case mix, shifts and leave matter.
* Finance, billing, pharmacy stock and low-stock alerts run in Odoo 16 (see `shone/finance/README.md`); the portal's "Finance and stock" tab reads them with a read-only Odoo account.

## Users (EMR Portal > Users)
System administrators (System Developer, Shone Super Admin, or anyone with "Edit Users") can list, search,
add, edit, change roles and departments, reset passwords, suspend, reactivate and delete staff accounts.
Every change is made with the administrator's own Bahmni session and written to the change history.

* **Suspend** replaces the password with one nobody knows and removes the roles (they are remembered).
  **Reactivate** restores the roles and gives a new temporary password. Someone already signed in may
  keep their open session until it ends.
* **Delete** moves the account to the Recycle bin (it cannot sign in). The super admin can erase it there,
  but only if it has not recorded anything. See `../recycle/README.md`.
* Accounts Bahmni needs (admin, superman, reporting, the portal's own...) are shown but cannot be changed.
  Set `PROTECTED_USERS` to change the list.
* Billing (Odoo) and lab (OpenELIS) sign-ins are separate and are not changed from this page.

