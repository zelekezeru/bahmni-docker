# Shone General Hospital — Bahmni Standard 1.0.1 deployment

This repository moves Shone General Hospital from **Bahmni 0.93 on CentOS 7**
to **Bahmni Standard 1.0.1 on Docker**, on the **same server** (Dell R730, 192.168.1.5),
**without losing any data**.

It is based on the official upstream tag `1.0.1-standard`, so every version is pinned and stable.

## Quick install (one command)

```bash
git clone https://github.com/zelekezeru/bahmni-docker && cd bahmni-docker
./deploy.sh local          # test copy on a Mac or laptop (needs Docker Desktop, empty test data)
sudo ./deploy.sh server    # hospital server
```
To update later: `git pull`, then the same command. `deploy.sh` never deletes data and never
switches staff over; go-live is still step 5. The step-by-step below is what it does.
Billing (step 3d), radiology and remote access are still set up separately.

## What you get

| Part | Old (0.93) | New (Standard 1.0.1) |
|---|---|---|
| EMR (OpenMRS) | 2.1.1, Java 8, ~900 MB memory | image `bahmni/openmrs:1.1.2`, 4 GB memory |
| Clinical screens (orders, registration, consultation) | bahmni-web 0.93 | `bahmni/bahmni-web:1.1.0` |
| Laboratory (OpenELIS) | installed but not running | `bahmni/openelis:1.0.0` (optional profile) |
| Radiology (PACS / DCM4CHEE) | installed, showing errors | `pacs` profile (optional) |
| Billing and stock (Odoo) | not installed | Odoo 16 (optional, starts empty) |
| Database | MySQL 5.6 | MySQL 8.0 |
| Time zone | set by hand | `Africa/Addis_Ababa` in `.env` |

Every user action is recorded by OpenMRS with the user and time (`creator`, `date_created`,
`changed_by`, `voided_by`), so records stay traceable after the move.

## How it stays safe

1. The old 0.93 keeps running for staff during the whole test period.
2. The new version runs beside it on ports **8081 / 8443**, using a **copy** of the data.
3. Only at go-live is a **fresh** backup restored, so nothing entered during testing is lost.
4. The old system is disabled, **not deleted**, and `04_switch_over.sh --rollback` brings it back.

## Before you start

- Fix the server hardware warning, the UPS batteries and the disk issue first.
- Free disk space: at least **50 GB** plus 3× the size of the backup.
- The server needs internet once, to download the Docker images (several GB). If it has none,
  run `docker compose pull` on a laptop with internet, then `docker save` / `docker load` the images.
- **Change the default passwords** in `bahmni-standard/.env` on the server (lines ending in
  `PASSWORD`). Do not commit the real passwords to GitHub.

## Step by step

### 1. Back up the old server

```bash
sudo bash shone/01_backup_old_server.sh /data/bahmni-backup-test
```
Copy the `.tar.gz` it makes to the external backup disk. It also saves `record_counts.txt`
(patients, visits, encounters, observations, orders, users) and checksums for every file.

### 2. Install Docker on the server

CentOS 7 is end-of-life, so its package mirrors may need to point to `vault.centos.org` first.
```bash
sudo yum install -y yum-utils git
sudo yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
sudo yum install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable --now docker
git clone https://github.com/zelekezeru/bahmni-docker /opt/shone-bahmni/bahmni-docker
```
Alternative (cleaner): create an Ubuntu 22.04 virtual machine on the R730 and run steps 2–4 there.

### 3. Restore into the new version and check it

```bash
cd /opt/shone-bahmni/bahmni-docker
sudo bash shone/02_restore_on_new_bahmni.sh /data/bahmni-backup-test
cd bahmni-standard && docker compose logs -f openmrs   # wait for the database upgrade to finish
sudo bash ../shone/03_verify.sh /data/bahmni-backup-test
```
Open `https://192.168.1.5:8443/` and test with real staff: registration, consultation, orders,
lab, radiology, and every department in the progress report.

Add more parts one at a time when the EMR works:
```bash
docker compose --profile reports up -d
docker compose --profile openelis up -d
# radiology (X-ray): use shone/radiology/install_radiology.sh, see shone/radiology/README.md
```

### 3a. Who this installation is for (any hospital or clinic)

```bash
sudo python3 shone/product/setup_facility.py
```
Name (English and Amharic), type, subscription plan, address and departments. See `shone/product/README.md`.

### 3b. Languages, modern look and the ? help guide

```bash
sudo bash shone/ui-and-language/apply_ui_and_language.sh
```
Amharic, Afaan Oromo, Tigrinya, Somali, Afar, Sidaamu Afoo, English and the other Bahmni languages;
the theme; the **?** help button, first-login tour and training hub on every screen.
See `shone/ui-and-language/README.md`.

### 3c. Shone General Hospital EMR Portal, roles and departments

```bash
sudo bash shone/portal/install_portal.sh        # asks for the OpenMRS admin password once
```
This builds the portal and sets up, in OpenMRS: 28 Shone roles (with their Bahmni privileges), the 34
departments from the network survey as login locations, phone and national ID fields for patients and staff,
and a service account for the portal. Then give staff their roles:

```bash
cd /opt/shone-bahmni/bahmni-docker/bahmni-standard
# fill ../shone/roles-and-access/staff_assignments.csv, then preview and apply
docker compose run --rm --user root shone-portal python /setup/setup_access.py staff
docker compose run --rm --user root shone-portal python /setup/setup_access.py staff --apply
```
See `shone/roles-and-access/README.md` and `shone/portal/README.md`.

### 3d. Billing, pharmacy and stock (Odoo)

```bash
sudo bash shone/finance/install_finance.sh
```
Then fill `shone/finance/prices.csv` and `stock_levels.csv` and load them. See `shone/finance/README.md`.

### 3e. Nightly backup

```bash
sudo bash shone/backup/install_backup.sh /mnt/backupdisk   # the path of a second disk, if there is one
sudo /usr/local/sbin/shone-nightly-backup && cat /opt/shone-bahmni/backups/LAST_STATUS
```

### 4. Customise

Screens, forms and reports live in `/opt/shone-bahmni/bahmni_config` (restored from the old server).
Put that folder in its own git repository so every change is recorded. Data is never stored there.

### 5. Go live

1. Pick a quiet time; staff use paper for about two hours.
2. Repeat **step 1** (fresh backup) and **step 3** (restore and verify) with that backup.
   For a re-restore, first remove the test data: `docker compose --profile bahmni-standard down -v`
   (test machine/period only — never after go-live).
3. Run `sudo bash shone/04_switch_over.sh`.
4. Keep the old system on disk for at least a month.

Rollback (`--rollback`) restores the old system, but anything entered in the new version after
go-live stays only in the new version.

## Never run after go-live

```
docker compose down -v
docker volume rm ...
docker system prune --volumes
```
These delete patient data.

## Reference

- Bahmni: Upgrading Bahmni on CentOS to Bahmni Standard (or Lite) on Docker
- Bahmni Standard 1.0.1 patch release notes

## Phones and a web address (after go-live)
See `remote-access/README.md`: one domain for the hospital Wi-Fi and for outside, with `remote-access/install_remote_access.sh`.

## Recycle bin
After the portal: `sudo bash recycle/install_recycle_bin.sh` (see `recycle/README.md`).
