# X-ray (VXvue) and Bahmni

What it does, once set up:

1. The doctor orders an X-ray in Bahmni (patient > Consultation > Orders > Radiology).
2. The order appears on the X-ray computer's worklist. The radiographer picks it, so the
   name and card number are not typed again.
3. After the picture is taken, VXvue sends it to the server.
4. The doctor opens the patient in Bahmni and clicks the radiology order to see it.

Bahmni uses its own image server (DCM4CHEE) for this. VXvue talks to it with DICOM, the
standard language of X-ray machines.

**Tested so far:** the scripts were tried against stand-in servers only. They have not been
run with the real image server or the real VXvue. Do the check in step 4 before relying on it.

## 1. On the server

Run after the switch-over (the old server's image service uses the same port). The server
needs internet the first time, to download the parts, and about 2 GB of free memory.

```bash
sudo bash shone/radiology/install_radiology.sh              # the tests you already have
sudo bash shone/radiology/install_radiology.sh --add-basic  # also add 21 common X-ray tests
```

To bring the old X-ray pictures over (from the folder `01_backup_old_server.sh` made), do it
before taking new pictures:

```bash
sudo bash shone/radiology/restore_old_images.sh /path/to/backup-folder
```

Then change the image console password: on a hospital computer open
`https://<server>/dcm4chee-web3`, sign in (factory: admin / admin) and change it. Do the same
for the picture viewer `/oviyam2` if it accepts the factory password.

## 2. On the X-ray computer (VXvue)

Give the X-ray computer a fixed IP address on the same network as the server. In VXvue's
settings (service/administrator password may be needed; the supplier has it), find the
DICOM section and enter:

| Setting | Worklist server | Storage server |
|---|---|---|
| Server address | the Bahmni server's IP (e.g. 192.168.1.5) | same |
| Port | 11112 | 11112 |
| Server AE title | DCM4CHEE | DCM4CHEE |
| This computer's AE title | VXVUE | VXVUE |

- On the worklist screen, **clear the Modality and Station AE Title filters**. Bahmni's orders
  may not carry them, and a filter would hide every order.
- Leave **"Allow long accession number" off**.
- Turn on automatic sending to the storage server, so a finished study goes by itself.
- Press VXvue's connection test (echo) for both servers.

Menu names differ between VXvue versions. If a field is not there, send a photo of the DICOM
settings screen.

If VXvue connects but is refused, add it in the image console (AE Management > new AE):
title `VXVUE`, the X-ray computer's IP, port 104.

## 3. Always pick from the worklist

A patient typed by hand on the X-ray computer has no order number, so the picture will not
link to the order in Bahmni. In an emergency, register and order in Bahmni first where possible.

## 4. Check it works, with a test patient

1. Register a patient with TEST in the name and order a chest X-ray.
2. On the server: `sudo bash shone/radiology/check.sh worklist`. The order should be listed.
3. Refresh the worklist in VXvue. The same order should be there.
4. Send a picture from VXvue (a phantom or an empty exposure, as the radiographer decides;
   never expose a person for a test). Or, without the X-ray machine:
   `sudo bash shone/radiology/check.sh send-test --order ORD-12` (use the order number shown).
5. Open the test patient in Bahmni and click the order. The picture should open.

## If something is wrong

| What you see | Look at |
|---|---|
| Order not on the worklist | The test has no "PACS Procedure Code" (run the install again), or `docker compose logs pacs-integration` |
| Listed by `check.sh` but not in VXvue | VXvue's filters (Modality, station, date), server address and port |
| VXvue cannot send | `docker compose logs dcm4chee`; the AE title step above |
| Picture stored but not opening from the order | The order was not picked from the worklist, or the order number differs |
| No image section on the patient page | Reload the page; `dashboard.json` needs a section of type `pacsOrders` |

On the first day, old radiology orders may also appear on the worklist.

## Who can see the pictures

Pictures and the image console work only inside the hospital network. Requests from outside
(through the Cloudflare tunnel) are refused. Pictures take disk space; the nightly backup
includes them, so check the backup disk is large enough.

A deleted order is cancelled on the worklist. The recycle bin does not cover pictures: whoever
has the image console password can delete them, so keep it with the administrator only.
