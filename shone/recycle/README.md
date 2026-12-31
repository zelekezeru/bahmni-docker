# Recycle bin

`sudo bash install_recycle_bin.sh` after the portal is installed.

* A delete never erases. Bahmni marks the record with the user, time and reason; it shows in
  **EMR Portal > Recycle bin**, where an administrator (user management, or the privilege
  "Shone Recycle Bin") can restore it. Deleted staff accounts are there too.
* Bahmni screens ask for a reason before a delete.
* **Delete for good** is for the super admin only, only from the bin, with a reason. It is written to the change
  history. Bahmni refuses it when other records depend on the item. Keeping medical records may be a legal duty.
* Browser requests to erase (`purge`) are refused by the proxy.

## What "device" means
Network address and browser are recorded for every change. A **MAC address** is visible to the server only for
devices on its own network segment (not through a router, a VPN or from outside), and many phones use a
random one for each Wi-Fi network. From outside, the staff member's sign-in e-mail is recorded instead.

## Not covered
* Billing (Odoo) and lab (OpenELIS) deletions.
* Allergies, conditions and appointments are listed but cannot be restored from the portal.
* Someone with direct access to the server or database can still remove data: limit who has it, and keep backups.
