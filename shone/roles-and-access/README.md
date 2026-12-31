# Roles, departments and staff — Shone General Hospital

Everything here is applied by `setup_access.py`, which runs inside the shone-portal container.

| File | What it is |
|---|---|
| `roles.json` | The 28 Shone roles. Each is built only from Bahmni's own roles and privileges, with what the role does (English and Amharic). The help panel and training hub read the same file. |
| `departments.csv` | The 34 departments from the network survey (sections A–D), their Amharic names, and the roles that work in each. They become Bahmni login locations. |
| `staff_assignments.csv` | One line per staff member: username, roles (separate several with `;`), departments (leave empty to use the departments of their roles), phone, national ID, and name/sex to create a new account. |

## How it works
* A user sees only the home tiles their roles allow (Bahmni filters tiles by privilege).
* The department list at sign-in shows only the user's departments (Bahmni's "Login Locations").
* A user can hold several roles: they get everything those roles allow.
* If an admin gives someone a Shone role in the normal OpenMRS user screen and sets no departments,
  the portal fills in the departments for that role within 10 minutes. People who already have
  departments are never changed.

## Commands (on the server)
```bash
cd /opt/shone-bahmni/bahmni-docker/bahmni-standard
docker compose run --rm --user root shone-portal python /setup/setup_access.py setup            # roles, departments, fields
docker compose run --rm --user root shone-portal python /setup/setup_access.py staff            # preview
docker compose run --rm --user root shone-portal python /setup/setup_access.py staff --apply    # make the changes
```
`--strict` also removes non-Shone roles from the listed users (keeps Provider and System Developer).
Logs, a rollback CSV of everyone's old roles, and temporary passwords for new accounts go to `logs/`
(the password file is readable only by root — hand passwords out and delete it).

## Limits to know
* Lab results are entered in OpenELIS, which has its own user accounts. Give lab staff an OpenELIS account with the same username so reports can match them.
* Store keeper, cashier and HR have little to do in the EMR profile: stock, billing and accounts are in Odoo (see the portal README).
