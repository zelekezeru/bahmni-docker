#!/usr/bin/env python3
"""Set up Odoo 16 (Bahmni's billing, pharmacy and stock system) for the facility in facility.json.

Runs inside the shone-portal container, which can reach Odoo at http://odoo:8069.

    docker compose run --rm --user root shone-portal python /finance/setup_odoo.py setup
    docker compose run --rm --user root shone-portal python /finance/setup_odoo.py prices          # preview
    docker compose run --rm --user root shone-portal python /finance/setup_odoo.py prices --apply
    docker compose run --rm --user root shone-portal python /finance/setup_odoo.py stock --apply
    docker compose run --rm --user root shone-portal python /finance/setup_odoo.py users --apply

setup  : company (Shone General Hospital, Ethiopian Birr, Ethiopia, Addis Ababa time), the sync user
         Bahmni uses to send orders, shops per department, which order goes to which shop, payment
         schemes (Cash, CBHI, Credit, Free, Staff) as price lists and payment journals, CBHI members
         priced automatically, automatic invoices, a read-only account for the portal's finance reports.
prices : fees from prices.csv (consultation, card, bed-day, procedures, lab tests, imaging, drugs).
stock  : minimum and maximum stock per item from stock_levels.csv (low-stock alerts come from these).
users  : Odoo accounts for staff whose Shone role works in billing, pharmacy or stock (staff_assignments.csv).
Every run writes a log in /finance/logs/. Safe to run again: it only adds what is missing or changes what the CSV says.
"""
import argparse
import csv
import getpass
import os
import secrets
import string
import sys
import time
import xmlrpc.client

HERE = os.path.dirname(os.path.abspath(__file__))
ODOO = os.environ.get("ODOO_URL", "http://odoo:8069")
DB = os.environ.get("ODOO_DB_NAME", "odoo")
SECRETS_FILE = os.environ.get("PORTAL_ENV_FILE", "/secrets/shone-portal.env")
STAFF_CSV = os.environ.get("STAFF_CSV", "/setup/staff_assignments.csv")
STAMP = time.strftime("%Y%m%d-%H%M%S")
os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
LOG = open(os.path.join(HERE, "logs", f"odoo_{STAMP}.log"), "w", encoding="utf-8")

def facility():
    """The hospital or clinic this installation serves (filled in by setup_facility.py)."""
    import json
    for path in (os.environ.get("FACILITY_FILE", ""), "/config/openmrs/apps/facility/facility.json"):
        if path and os.path.exists(path):
            return json.load(open(path, encoding="utf-8"))
    return {"name": "Hospital"}


_F = facility()
HOSPITAL = {k: v for k, v in {"name": _F.get("name"), "city": _F.get("city"), "street": _F.get("address"),
                              "phone": _F.get("phone"), "email": _F.get("email")}.items() if v}
SCHEMES = [  # name, discount %, journal code, what it means
    ("Cash", 0, None, "Patient pays at the cashier"),
    ("CBHI", 0, "CBHI", "Community-Based Health Insurance member: the hospital claims from the CBHI scheme"),
    ("Credit", 0, "CRED", "Insurance company, employer or other agreement: billed later"),
    ("Free", 100, None, "Fee waiver / exempted patient: price 0"),
    ("Staff", 0, None, "Hospital staff (set a discount in Odoo if the hospital has one)"),
]
SHOPS = [("Pharmacy", "Drug Order"), ("Laboratory", "Lab Order"), ("Radiology", "Radiology Order"),
         ("Services", None)]
# Shone role -> Odoo groups (xml ids). Billing work is in Odoo, so these roles get an Odoo login.
ROLE_GROUPS = {
    "Shone Cashier": ["sales_team.group_sale_salesman", "account.group_account_invoice", "point_of_sale.group_pos_user"],
    "Shone Pharmacist": ["sales_team.group_sale_salesman", "stock.group_stock_user", "account.group_account_invoice"],
    "Shone Store Keeper": ["stock.group_stock_user", "purchase.group_purchase_user"],
    "Shone Auditor": ["account.group_account_readonly", "sales_team.group_sale_salesman_all_leads", "stock.group_stock_user"],
    "Shone Management": ["account.group_account_readonly", "sales_team.group_sale_salesman_all_leads"],
    "Shone Super Admin": ["base.group_system", "account.group_account_manager", "stock.group_stock_manager",
                          "sales_team.group_sale_manager", "purchase.group_purchase_manager"],
}
# IFRS-style accounts for a hospital (IAS 1 presentation: revenue by service line, cost of revenue,
# operating expenses by nature). Codes follow the generic chart Odoo installs.
ACCOUNTS = [  # code, name, Odoo type, reconcile
    ("410100", "Revenue - consultation and card fees", "income", False),
    ("410200", "Revenue - laboratory", "income", False),
    ("410300", "Revenue - imaging", "income", False),
    ("410400", "Revenue - pharmacy sales", "income", False),
    ("410500", "Revenue - inpatient and bed", "income", False),
    ("410600", "Revenue - procedures, surgery and delivery", "income", False),
    ("410900", "Revenue - other patient services", "income", False),
    ("420100", "Government subsidy and grants", "income_other", False),
    ("121500", "Receivable - CBHI scheme", "asset_receivable", True),
    ("121600", "Receivable - insurance and credit customers", "asset_receivable", True),
    ("110500", "Inventory - medicines and medical supplies", "asset_current", False),
    ("510100", "Cost of medicines and supplies dispensed", "expense_direct_cost", False),
    ("610100", "Salaries and staff benefits", "expense", False),
    ("610200", "Medical supplies used (non-billable)", "expense", False),
    ("610300", "Utilities (power, water, internet)", "expense", False),
    ("610400", "Repairs and maintenance", "expense", False),
    ("610500", "Depreciation of property and equipment", "expense_depreciation", False),
    ("610900", "Other operating expenses", "expense", False),
]
# Product category -> revenue account. Bahmni's sync creates Drug, Test, Panel, Radiology and Others.
CATEGORY_INCOME = [
    ("Consultation and card", "410100", ("card", "consultation")),
    ("Laboratory", "410200", ("lab", "test", "panel")),
    ("Imaging", "410300", ("imaging", "radiology")),
    ("Pharmacy", "410400", ("drug", "pharmacy")),
    ("Inpatient and bed", "410500", ("bed", "inpatient", "ward")),
    ("Procedures and surgery", "410600", ("procedure", "surgery", "delivery")),
    ("Other services", "410900", ("others", "service", "services")),
]


def category_for(text):
    t = (text or "").strip().lower()
    for name, code, words in CATEGORY_INCOME:
        if any(word.startswith(w) for w in words for word in t.replace("/", " ").split()):
            return name, code
    return "Other services", "410900"


AUTOMATION_CODE = '''
# Shone: a patient with a CBHI membership number is billed on the CBHI price list
pricelist = env["product.pricelist"].search([("name", "=", "CBHI")], limit=1)
for rec in records:
    if rec.name == "cbhiNumber" and rec.partner_id and pricelist:
        if (rec.value or "").strip():
            rec.partner_id.write({"property_product_pricelist": pricelist.id})
'''


def say(msg):
    print(msg)
    LOG.write(time.strftime("%H:%M:%S ") + msg + "\n")
    LOG.flush()


def strong_password():
    return "Sh1!" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))


def read_secrets():
    out = {}
    if os.path.exists(SECRETS_FILE):
        for line in open(SECRETS_FILE):
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k] = v
    return out


def write_secret(key, value):
    data = read_secrets()
    data[key] = value
    os.makedirs(os.path.dirname(SECRETS_FILE), exist_ok=True)
    with open(SECRETS_FILE, "w") as fh:
        for k, v in data.items():
            fh.write(f"{k}={v}\n")
    os.chmod(SECRETS_FILE, 0o600)


class Odoo:
    def __init__(self, login, password):
        common = xmlrpc.client.ServerProxy(f"{ODOO}/xmlrpc/2/common", allow_none=True)
        self.uid = common.authenticate(DB, login, password, {})
        if not self.uid:
            sys.exit("Odoo sign-in failed. Check the Odoo admin login and password.")
        self.pw = password
        self.m = xmlrpc.client.ServerProxy(f"{ODOO}/xmlrpc/2/object", allow_none=True)

    def call(self, model, method, *args, **kw):
        return self.m.execute_kw(DB, self.uid, self.pw, model, method, list(args), kw)

    def search(self, model, domain, **kw):
        return self.call(model, "search", domain, **kw)

    def read(self, model, domain, fields, **kw):
        return self.call(model, "search_read", domain, fields=fields, **kw)

    def one(self, model, domain):
        ids = self.search(model, domain, limit=1)
        return ids[0] if ids else None

    def ref(self, xmlid):
        module, name = xmlid.split(".")
        r = self.read("ir.model.data", [("module", "=", module), ("name", "=", name)], ["res_id"], limit=1)
        return r[0]["res_id"] if r else None

    def ensure(self, model, domain, values, update=False):
        rid = self.one(model, domain)
        if rid:
            if update:
                self.call(model, "write", [rid], values)
            return rid, False
        return self.call(model, "create", values), True


def setup(o, args):
    say("Company and currency:")
    etb = o.one("res.currency", [("name", "=", "ETB"), ("active", "in", [True, False])])
    o.call("res.currency", "write", [etb], {"active": True})
    eth = o.one("res.country", [("code", "=", "ET")])
    company = o.read("res.users", [("id", "=", o.uid)], ["company_id"])[0]["company_id"][0]
    values = {**HOSPITAL, "country_id": eth}
    try:
        o.call("res.company", "write", [company], {**values, "currency_id": etb})
        say(f"  = {HOSPITAL.get('name')}, Ethiopian Birr (ETB)")
    except xmlrpc.client.Fault as exc:
        o.call("res.company", "write", [company], values)
        say(f"  ! currency not changed (Odoo already has entries in another currency): {exc.faultString[:120]}")
    o.call("res.users", "write", [o.uid], {"tz": "Africa/Addis_Ababa"})
    # Health services are VAT-exempt in Ethiopia: no default sales tax on bills (add one per item in Odoo if needed).
    o.call("res.company", "write", [company], {"account_sale_tax_id": False})
    logo = "/config/openmrs/apps/facility/logo.png"
    if os.path.exists(logo):
        import base64
        o.call("res.company", "write", [company], {"logo": base64.b64encode(open(logo, "rb").read()).decode()})
    taxed = o.search("product.template", [("taxes_id", "!=", False)])
    for pid in taxed:  # Bahmni's product model accepts one item per write
        o.call("product.template", "write", [pid], {"taxes_id": [(5, 0, 0)]})
    say(f"  = no sales tax by default (removed from {len(taxed)} items)")

    say("Modules:")
    for name in ("base_automation",):
        mod = o.read("ir.module.module", [("name", "=", name)], ["state"])
        if mod and mod[0]["state"] != "installed":
            o.call("ir.module.module", "button_immediate_install", [mod[0]["id"]])
            say(f"  + {name} installed")

    say("Bahmni sync user (receives patients, drugs, tests and orders from Bahmni):")
    sync_login = os.environ.get("ODOO_ATOMFEED_USER", "emrsync")
    sync_pw = read_secrets().get("ODOO_ATOMFEED_PASSWORD") or strong_password()
    groups = [g for g in (o.ref("base.group_user"), o.ref("sales_team.group_sale_manager"),
                          o.ref("stock.group_stock_manager"), o.ref("account.group_account_invoice")) if g]
    uid, made = o.ensure("res.users", [("login", "=", sync_login)],
                         {"name": "Bahmni sync", "login": sync_login, "groups_id": [(6, 0, groups)]})
    o.call("res.users", "write", [uid], {"password": sync_pw})
    write_secret("ODOO_ATOMFEED_PASSWORD", sync_pw)
    say(f"  {'+' if made else '='} {sync_login} (password saved; install_finance.sh puts it in the server .env)")

    say("Price lists and payment schemes:")
    term = o.ref("account.account_payment_term_immediate")
    pricelists = {}
    for name, discount, journal_code, meaning in SCHEMES:
        pid, made = o.ensure("product.pricelist", [("name", "=", name)], {"name": name, "currency_id": etb})
        pricelists[name] = pid
        if discount and not o.one("product.pricelist.item", [("pricelist_id", "=", pid), ("applied_on", "=", "3_global")]):
            o.call("product.pricelist.item", "create", {"pricelist_id": pid, "applied_on": "3_global",
                                                         "compute_price": "percentage", "percent_price": discount})
        if journal_code:
            o.ensure("account.journal", [("code", "=", journal_code)],
                     {"name": f"{name} claims" if name == "CBHI" else f"{name} (billed later)", "type": "bank",
                      "code": journal_code})
        say(f"  {'+' if made else '='} {name}: {meaning}")
    # New patients get the Cash price list unless they are CBHI members or the cashier chooses another.
    field = o.one("ir.model.fields", [("model", "=", "res.partner"), ("name", "=", "property_product_pricelist")])
    if field:
        prop = o.one("ir.property", [("fields_id", "=", field), ("res_id", "=", False), ("company_id", "=", company)])
        vals = {"name": "property_product_pricelist", "fields_id": field, "company_id": company,
                "value_reference": f"product.pricelist,{pricelists['Cash']}", "type": "many2one"}
        o.call("ir.property", "write", [prop], vals) if prop else o.call("ir.property", "create", vals)

    say("Shops (where each kind of order is billed) and order routing:")
    wh = o.read("stock.warehouse", [], ["lot_stock_id"], limit=1)[0]
    for shop_name, order_type in SHOPS:
        sid, made = o.ensure("sale.shop", [("name", "=", shop_name)],
                             {"name": shop_name, "payment_default_id": term, "warehouse_id": wh["id"],
                              "location_id": wh["lot_stock_id"][0], "pricelist_id": False})
        if order_type:
            ot = o.one("order.type", [("name", "=", order_type)])
            if ot and not o.one("order.type.shop.map", [("order_type", "=", ot), ("location_name", "=", False)]):
                o.call("order.type.shop.map", "create", {"order_type": ot, "shop_id": sid})
            say(f"  {'+' if made else '='} {shop_name} <- {order_type}")
        else:
            say(f"  {'+' if made else '='} {shop_name} (card, consultation, bed-day, procedures)")

    say("Automatic billing settings:")
    for key in ("bahmni_sale.is_invoice_automated",):
        o.call("ir.config_parameter", "set_param", key, "True")
    say("  = invoice created automatically when an order is confirmed")

    say("CBHI members priced automatically:")
    model = o.one("ir.model", [("model", "=", "res.partner.attributes")])
    if model:
        act, made = o.ensure("base.automation", [("name", "=", "Shone: CBHI price list")],
                             {"name": "Shone: CBHI price list", "model_id": model, "trigger": "on_create_or_write",
                              "state": "code", "code": AUTOMATION_CODE}, update=True)
        say(f"  {'+' if made else '='} patients with a CBHI number in Bahmni get the CBHI price list")
    else:
        say("  ! res.partner.attributes not found (is bahmni_sale installed?)")

    say("Read-only account for the portal's finance reports:")
    reader = "shone-portal-reader"
    rgroups = [g for g in (o.ref("base.group_user"), o.ref("account.group_account_readonly"),
                           o.ref("sales_team.group_sale_salesman_all_leads"), o.ref("stock.group_stock_user")) if g]
    rid, made = o.ensure("res.users", [("login", "=", reader)],
                         {"name": "Shone General Hospital EMR Portal (reports)", "login": reader, "groups_id": [(6, 0, rgroups)]})
    rpw = read_secrets().get("ODOO_READER_PASSWORD") or strong_password()
    o.call("res.users", "write", [rid], {"password": rpw})
    write_secret("ODOO_READER_USER", reader)
    write_secret("ODOO_READER_PASSWORD", rpw)
    say(f"  {'+' if made else '='} {reader}")

    setup_accounts(o, company)

    say("Price account for the portal (writes prices only after a second person approves):")
    pgroups = [g for g in (o.ref("base.group_user"), o.ref("sales_team.group_sale_manager")) if g]
    pid_, made = o.ensure("res.users", [("login", "=", "shone-portal-prices")],
                          {"name": "Shone General Hospital EMR Portal (approved prices)", "login": "shone-portal-prices", "groups_id": [(6, 0, pgroups)]})
    ppw = read_secrets().get("ODOO_PRICES_PASSWORD") or strong_password()
    o.call("res.users", "write", [pid_], {"password": ppw})
    write_secret("ODOO_PRICES_USER", "shone-portal-prices")
    write_secret("ODOO_PRICES_PASSWORD", ppw)
    say(f"  {'+' if made else '='} shone-portal-prices")

    if args.change_admin_password:
        new = strong_password()
        o.call("res.users", "write", [o.uid], {"password": new})
        write_secret("ODOO_ADMIN_PASSWORD", new)
        say("  ~ Odoo admin password changed; the new one is in the server's secrets file (root only)")
    say("Setup finished.")


def setup_accounts(o, company):
    say("Accounts (IFRS presentation) and financial reports:")
    mod = o.read("ir.module.module", [("name", "=", "base_accounting_kit")], ["state"])
    if mod and mod[0]["state"] != "installed":
        o.call("ir.module.module", "button_immediate_install", [mod[0]["id"]])
        say("  + accounting kit installed: profit and loss, balance sheet, cash flow, trial balance, general ledger, aged receivables, budgets")
    ids = {}
    for code, name, kind, reconcile in ACCOUNTS:
        aid, made = o.ensure("account.account", [("code", "=", code), ("company_id", "=", company)],
                             {"code": code, "name": name, "account_type": kind, "reconcile": reconcile, "company_id": company})
        ids[code] = aid
        if made:
            say(f"  + {code} {name}")
    # Ethiopian fiscal year ends on 7 July (Sene 30)
    month, day = (_F.get("fiscal_year_end") or "07-07").split("-")
    o.call("res.company", "write", [company], {"fiscalyear_last_day": int(day), "fiscalyear_last_month": str(int(month))})
    say("  = fiscal year ends 7 July (Ethiopian fiscal year)")
    # Revenue per service line: each product category books to its own revenue account
    cats = o.read("product.category", [], ["name", "complete_name"])
    for c in cats:
        if c["complete_name"] in ("All", "All / Saleable", "All / Expenses", "All / Saleable / PoS"):
            continue
        _, code = category_for(c["name"])
        o.call("product.category", "write", [c["id"]], {"property_account_income_categ_id": ids[code]})
    for name, code, _ in CATEGORY_INCOME:
        cid, made = o.ensure("product.category", [("name", "=", name)], {"name": name})
        o.call("product.category", "write", [cid], {"property_account_income_categ_id": ids[code]})
    say(f"  = {len(cats)} item groups book revenue to their service line")
    for c in o.read("product.category", [("name", "in", ["Drug", "Drugs", "Pharmacy"])], ["id"]):
        o.call("product.category", "write", [c["id"]], {"property_account_expense_categ_id": ids["510100"]})


def norm(s):
    return " ".join((s or "").lower().split())


def prices(o, args):
    path = args.file or os.path.join(HERE, "prices.csv")
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    say(f"Prices from {path}: {len(rows)} rows — {'APPLY' if args.apply else 'PREVIEW (add --apply)'}")
    products = o.read("product.template", [("sale_ok", "=", True)], ["name", "default_code", "list_price", "detailed_type"])
    by_name = {norm(p["name"]): p for p in products}
    by_code = {p["default_code"]: p for p in products if p.get("default_code")}
    service_categ = o.one("product.category", [("name", "=", "Services")]) or o.call("product.category", "create", {"name": "Services"})
    changed = created = missing = 0
    report = []
    for r in rows:
        name, code = (r.get("item_name") or "").strip(), (r.get("code") or "").strip()
        price = (r.get("price_etb") or "").strip()
        if not name or price == "":
            continue
        try:
            value = 0.0 if (r.get("exempted") or "").strip().lower() in ("yes", "y", "1", "true") else float(price)
        except ValueError:
            say(f"  ! {name}: price '{price}' is not a number — skipped")
            continue
        p = by_code.get(code) or by_name.get(norm(name))
        if p:
            if abs((p["list_price"] or 0) - value) > 0.001:
                report.append(f"  ~ {p['name']}: {p['list_price']} -> {value}")
                changed += 1
                if args.apply:
                    o.call("product.template", "write", [p["id"]], {"list_price": value})
        elif (r.get("category") or "").strip().lower() in ("service", "services", "card", "consultation", "bed", "procedure"):
            report.append(f"  + {name}: new service at {value}")
            created += 1
            if args.apply:
                cat_name, _ = category_for(r.get("category"))
                categ = o.one("product.category", [("name", "=", cat_name)]) or service_categ
                o.call("product.template", "create", {"name": name, "default_code": code or False, "detailed_type": "service",
                                                      "list_price": value, "categ_id": categ, "sale_ok": True})
        else:
            report.append(f"  ? {name}: not found in Odoo. Drugs and tests arrive from Bahmni; check the spelling or wait for the sync.")
            missing += 1
    for line in report:
        say(line)
    say(f"{changed} price changes, {created} new services, {missing} not found.")


def stock(o, args):
    path = args.file or os.path.join(HERE, "stock_levels.csv")
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    say(f"Stock levels from {path}: {len(rows)} rows — {'APPLY' if args.apply else 'PREVIEW (add --apply)'}")
    wh = o.read("stock.warehouse", [], ["lot_stock_id"], limit=1)[0]
    for r in rows:
        name = (r.get("item_name") or "").strip()
        if not name:
            continue
        pp = o.read("product.product", [("name", "=ilike", name)], ["id", "name"], limit=1)
        if not pp:
            say(f"  ? {name}: not found in Odoo")
            continue
        vals = {"product_id": pp[0]["id"], "warehouse_id": wh["id"], "location_id": wh["lot_stock_id"][0],
                "product_min_qty": float(r.get("minimum") or 0), "product_max_qty": float(r.get("maximum") or 0)}
        existing = o.one("stock.warehouse.orderpoint", [("product_id", "=", pp[0]["id"]), ("location_id", "=", wh["lot_stock_id"][0])])
        say(f"  {'~' if existing else '+'} {pp[0]['name']}: min {vals['product_min_qty']:g}, max {vals['product_max_qty']:g}")
        if args.apply:
            if existing:
                o.call("stock.warehouse.orderpoint", "write", [existing], vals)
            else:
                o.call("stock.warehouse.orderpoint", "create", vals)


def users(o, args):
    say(f"Odoo accounts for billing, pharmacy and stock staff — {'APPLY' if args.apply else 'PREVIEW (add --apply)'}")
    new_pw = []
    for r in csv.DictReader(open(args.file or STAFF_CSV, encoding="utf-8")):
        login = (r.get("username") or "").strip()
        if not login or login.startswith("example."):
            continue
        roles = [x.strip() for x in (r.get("shone_roles") or "").split(";") if x.strip()]
        xmlids = sorted({g for role in roles for g in ROLE_GROUPS.get(role, [])})
        if not xmlids:
            continue
        gids = [g for g in (o.ref(x) for x in ["base.group_user"] + xmlids) if g]
        name = " ".join(filter(None, [r.get("given_name"), r.get("family_name")])) or login
        existing = o.one("res.users", [("login", "=", login)])
        say(f"  {'~' if existing else '+'} {login}: {', '.join(roles)}")
        if not args.apply:
            continue
        if existing:
            o.call("res.users", "write", [existing], {"groups_id": [(4, g) for g in gids]})
        else:
            pw = strong_password()
            o.call("res.users", "create", {"name": name, "login": login, "password": pw, "groups_id": [(6, 0, gids)],
                                           "tz": "Africa/Addis_Ababa"})
            new_pw.append((login, pw))
    if new_pw:
        path = os.path.join(HERE, "logs", f"odoo_new_passwords_{STAMP}.csv")
        with open(path, "w", newline="") as fh:
            csv.writer(fh).writerows([("login", "temporary_password")] + new_pw)
        os.chmod(path, 0o600)
        say(f"Temporary Odoo passwords: {path} (root only). Hand them out, then delete the file.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--change-admin-password", action="store_true")
    for name in ("prices", "stock", "users"):
        p = sub.add_parser(name)
        p.add_argument("--file")
        p.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    login = os.environ.get("ODOO_ADMIN_USER") or input("Odoo admin login [admin]: ") or "admin"
    pw = os.environ.get("ODOO_ADMIN_PASSWORD") or read_secrets().get("ODOO_ADMIN_PASSWORD") or getpass.getpass("Odoo admin password (not shown): ")
    o = Odoo(login, pw)
    say(f"Signed in to Odoo as {login}. Log: {LOG.name}")
    {"setup": setup, "prices": prices, "stock": stock, "users": users}[args.cmd](o, args)


if __name__ == "__main__":
    main()
