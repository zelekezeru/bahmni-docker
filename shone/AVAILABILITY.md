# Medicines and tests that are not available

**Who does what**

| Person | Can |
|---|---|
| Pharmacist, store keeper | mark medicines not available, and available again |
| Lab head, lab technician, radiology technician | mark tests not available, and available again |
| Administrator | both, and manage the list of reasons |
| Cashier | see what was already ordered and has since run out |

Open the portal from the ? button in Bahmni: **Medicine and test availability**.

Pick the items, choose a reason (or "Other" and write it; it joins the drop-down for next time),
add the expected date if known, and press **Mark not available**. Press **Available again** when
it is back. It does not come back by itself on the expected date.

**What the doctor sees:** the item is crossed out, and saving an order for it is refused with the
reason. Nothing from that save is stored, so nothing reaches the bill. Removing the item and
saving again works. A panel is refused if any test inside it is marked.

**Cashier:** before taking payment, check "Already ordered" for items that ran out after the order.

**Zero stock (optional):** "Also block a medicine when its stock count is zero" uses the billing
system's stock. The medicine name must be the same in Bahmni and in billing. Turn it on only when
stock counts are kept up to date.

**Install / update** (on the server): rebuild the portal and restart the proxy.

```bash
cd bahmni-standard && docker compose up -d --build shone-portal && docker compose restart proxy
```

Staff need the Shone role above (Users page). Consultation saves pass through the portal: if the
portal is stopped, saves fail until it is started. To switch the check off, delete the
`bahmniencounter` block in `ui-and-language/proxy/shone-theme.conf` and restart the proxy.

**Tested** against stand-in servers, not yet on the hospital's Bahmni. Try it there with one
medicine and one test before relying on it.
