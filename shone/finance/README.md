# Billing, pharmacy and stock — Shone General Hospital

Bahmni Standard already includes **Odoo 16** for billing, pharmacy dispensing, stock and accounts.
This folder turns it on and sets it up for Shone, so nothing is configured by hand.

## How money flows
1. A doctor orders a test, an X-ray or a medicine in Bahmni.
2. The sync (odoo-connect) sends the patient, the drugs/tests and the order to Odoo by itself.
3. Each kind of order lands in its department ("shop"): Pharmacy, Laboratory, Radiology; card, consultation, bed-days and procedures go under Services.
4. The cashier finds the patient in Odoo, adds the card or consultation if needed, confirms, and the invoice is made automatically.
5. Payment is recorded on the right journal: **Cash**, **CBHI claims** or **Credit**.
6. The pharmacy confirms delivery; stock goes down by itself. Items below their minimum show in the ? panel for pharmacy and store staff, and in the portal.

## Payment schemes (price lists)
| Scheme | Meaning |
|---|---|
| Cash | Default for every new patient |
| CBHI | Set automatically when the patient has a **CBHI membership number** in Bahmni registration; the hospital claims from the scheme |
| Credit | Insurance company, employer or other agreement; billed later |
| Free | Fee waiver or exempted patient: price 0 |
| Staff | Hospital staff (add a discount in Odoo if the hospital has one) |

No sales tax is added by default (health services are VAT-exempt in Ethiopia); add a tax to an item in Odoo if one applies.

## Install (on the server, after the portal)
```bash
sudo bash shone/finance/install_finance.sh
```
It adds the `odoo` profile, asks for the Bahmni account the sync reads with (kept only in the server's
`.env`), starts Odoo, sets it up and starts the sync. The Odoo admin password is changed to a strong one and
kept in `/opt/shone-bahmni/secrets/shone-portal.env` (root only). Odoo opens at `http://<server>:8069/web`.

## Fees, stock levels and staff accounts
Fill the two CSV files with the hospital's approved figures (the templates have no prices on purpose), then:
```bash
cd /opt/shone-bahmni/bahmni-docker/bahmni-standard
docker compose run --rm --user root shone-portal python /finance/setup_odoo.py prices            # preview
docker compose run --rm --user root shone-portal python /finance/setup_odoo.py prices --apply
docker compose run --rm --user root shone-portal python /finance/setup_odoo.py stock --apply
docker compose run --rm --user root shone-portal python /finance/setup_odoo.py users --apply     # from staff_assignments.csv
```
* `prices.csv`: card, consultation, bed-day and procedure rows are created as services; lab tests, imaging and drugs must use the exact name that came from Bahmni. `exempted=yes` sets the price to 0.
* `stock_levels.csv`: minimum and maximum per item. Below the minimum = low-stock alert; "suggested order" fills up to the maximum.
* `users`: Cashier, Pharmacist, Store Keeper, Auditor, Management and Super Admin get an Odoo login with the right Odoo groups (same username as Bahmni). Temporary passwords go to a root-only file in `logs/`.

## Prices on the portal, with approval (Shone General Hospital EMR Portal → Prices)
* Every billable item with its current price, searchable by name or group; export as CSV or a price-list PDF.
* A **price editor** types a new price and a reason, or uploads a price CSV (same columns as `prices.csv`). Nothing changes yet.
* A **price approver** — always a different person — approves or rejects. Only then is the price written to Odoo, and read back to confirm. If someone changed the price in Odoo in the meantime, the approval is stopped and must be proposed again.
* Every proposal, approval and rejection is kept with who and when.
* Who: Super Admin can propose and approve (but never approve their own proposal); Management can approve. Give "Shone Price Editor" / "Shone Price Approver" to others in OpenMRS if needed.
* `setup_odoo.py prices` stays for the first load of the hospital's tariff on the server; after go-live, use the portal.

## Accounts (IFRS presentation)
* Revenue by service line: consultation and card, laboratory, imaging, pharmacy, inpatient and bed, procedures/surgery/delivery, other services; government subsidy and grants as other income.
* CBHI and insurance receivables kept apart; medicines inventory and cost of medicines dispensed; operating expenses by nature (staff, supplies, utilities, maintenance, depreciation, other).
* Each item group books to its revenue line automatically (Bahmni's Drug, Test, Panel, Radiology and Others groups included).
* Fiscal year ends 7 July (Ethiopian fiscal year).
* The accounting kit adds profit and loss, balance sheet, cash flow, trial balance, general ledger, aged receivables and budgets inside Odoo → Accounting. The Super Admin manages the chart of accounts there.
* Have the hospital's accountant confirm the account names against their reporting requirements before the first year-end.

## Sales performance (Shone General Hospital EMR Portal → Finance and stock)
Billed, collected, number of bills, patients billed and average per patient, each compared with the previous
period of the same length; trend over time; by department, service line, outpatient/inpatient, ordering doctor,
payment scheme; top items. Downloadable as PDF.

## Reports (Shone General Hospital EMR Portal → Finance and stock)
Collected and billed per period; by payment scheme, by cashier and by department; top items; unpaid
balances; a **CBHI claim** for any period (PDF with signature lines, and CSV) listing each member's CBHI number,
services and amounts; items below minimum stock with a suggested order. The staff report also shows each
cashier's payments and amount collected. Who can see them: Super Admin, Management and Auditor.

## The old server
Shone did not use billing in the old Bahmni, so Odoo starts from scratch: no migration is needed.

## If another hospital's old server used Odoo 10
Bahmni's advice is to move only master data (products, prices, suppliers, customers) and start transactions
fresh in Odoo 16: restore the old Odoo 10 dump into the `odoo-10` profile, then in Odoo 16 activate
"Odoo 10 Data Import" (Apps) and run its jobs in order (UoM categories, UoM, product categories, products,
suppliers, customers). See https://bahmni.atlassian.net/wiki/x/PIAA2g

## Tested
The setup, accounts, prices (including two-person approval), stock levels, staff accounts, CBHI pricing, sales
performance and every finance report were run against
Odoo 16 with Bahmni's own Odoo modules (from bahmni-odoo-modules) on test data. Not yet run on the hospital server.
