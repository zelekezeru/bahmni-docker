"""Price management with two-person approval.

Anyone with "Shone Price Editor" proposes a change (one item, or many from a CSV/Excel-exported
CSV). Someone else with "Shone Price Approver" approves or rejects it. Only an approved change is
written to Odoo, with a dedicated account, and read back to confirm. Every step is kept.
"""
import csv
import io
import os
import time

from finance import Reader, _label

# Items patients can be billed for (not Odoo's internal point-of-sale helpers like "Discount")
SELLABLE = [("sale_ok", "=", True), ("categ_id.complete_name", "not ilike", "PoS")]
PRICES_USER = os.environ.get("ODOO_PRICES_USER", "")
PRICES_PASSWORD = os.environ.get("ODOO_PRICES_PASSWORD", "")
# Groups whose items may be added here. Drugs and tests are added in Bahmni and reach billing by themselves.
NEW_GROUPS = {"card": "Consultation and card", "consultation": "Consultation and card", "bed": "Inpatient and bed",
              "procedure": "Procedures and surgery", "service": "Other services"}
TEMPLATE_FILE = os.environ.get("PRICE_TEMPLATE", "/finance/prices.csv")
COLUMNS = ["category", "item_name", "code", "price_etb", "exempted", "notes"]


def _norm(name):
    return " ".join((name or "").lower().split())


def template_csv():
    """The file to fill in and upload. Works before billing is set up."""
    try:
        with open(TEMPLATE_FILE, encoding="utf-8-sig") as f:
            return "\ufeff" + f.read()
    except OSError:
        return "\ufeff" + ",".join(COLUMNS) + "\n"


def prepare(conn):
    conn.executescript(SCHEMA)
    if "code" not in [c[1] for c in conn.execute("PRAGMA table_info(price_changes)")]:
        conn.execute("ALTER TABLE price_changes ADD COLUMN code TEXT")

SCHEMA = """
CREATE TABLE IF NOT EXISTS price_changes(id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER, product_name TEXT,
  category TEXT, old_price REAL, new_price REAL, reason TEXT, proposed_by TEXT, proposed_at REAL,
  status TEXT DEFAULT 'pending', decided_by TEXT, decided_at REAL, note TEXT, batch TEXT);
"""


def Writer():
    if not PRICES_USER:
        raise RuntimeError("Price changes are not set up yet (run shone/finance/install_finance.sh).")
    return Reader(PRICES_USER, PRICES_PASSWORD)


def items(q="", category="", page=1):
    r = Reader()
    dom = list(SELLABLE)
    if q:
        dom += ["|", ("name", "ilike", q), ("default_code", "ilike", q)]
    if category:
        dom.append(("categ_id.complete_name", "ilike", category))
    total = r.call("product.template", "search_count", dom)
    rows = r.read("product.template", dom, ["name", "default_code", "list_price", "categ_id", "detailed_type", "write_date"],
                  order="categ_id, name", limit=100, offset=(max(page, 1) - 1) * 100)
    cats = sorted({_label(c["categ_id"]) for c in r.read("product.template", SELLABLE, ["categ_id"])})
    return {"total": total, "page": page, "categories": cats,
            "items": [{"id": x["id"], "name": x["name"], "code": x["default_code"] or "", "price": x["list_price"],
                       "category": _label(x["categ_id"]), "type": x["detailed_type"], "changed": x["write_date"]} for x in rows]}


def propose(conn, user, changes, batch=""):
    """changes: [{product_id, new_price, reason}] for existing items."""
    r = Reader()
    ids = [int(c["product_id"]) for c in changes if c.get("product_id")]
    current = {x["id"]: x for x in r.read("product.template", [("id", "in", ids)], ["name", "list_price", "categ_id"])} if ids else {}
    made, skipped = 0, []
    known = None
    for c in changes:
        if not c.get("product_id") and c.get("name"):
            if known is None:
                known = {_norm(x["name"]) for x in r.read("product.template", SELLABLE, ["name"])}
            name = " ".join(str(c["name"]).split())[:200]
            group = NEW_GROUPS.get(_norm(c.get("category")).rstrip("s"))
            try:
                price = round(float(c.get("new_price")), 2)
            except (TypeError, ValueError):
                skipped.append(f"{name}: price is not a number")
                continue
            if not group:
                skipped.append(f"{name}: choose card, consultation, bed, procedure or service (add drugs and tests in Bahmni)")
            elif not 0 <= price < float("inf"):
                skipped.append(f"{name}: price must be 0 or more")
            elif _norm(name) in known:
                skipped.append(f"{name}: already on the price list")
            elif any(_norm(x[0]) == _norm(name) for x in conn.execute(
                    "SELECT product_name FROM price_changes WHERE status='pending' AND product_id=0")):
                skipped.append(f"{name}: already waiting for approval")
            else:
                conn.execute("INSERT INTO price_changes(product_id,product_name,category,old_price,new_price,reason,proposed_by,proposed_at,batch,code) "
                             "VALUES(0,?,?,NULL,?,?,?,?,?,?)", (name, group, price, (c.get("reason") or "").strip()[:300],
                                                               user, time.time(), batch, (c.get("code") or "").strip()[:40]))
                made += 1
            continue
        pid = int(c.get("product_id") or 0)
        if pid not in current:
            skipped.append(f"unknown item {pid}")
            continue
        try:
            price = round(float(c["new_price"]), 2)
        except (TypeError, ValueError):
            skipped.append(f"{current[pid]['name']}: price is not a number")
            continue
        if price < 0:
            skipped.append(f"{current[pid]['name']}: price below 0")
            continue
        if abs(price - (current[pid]["list_price"] or 0)) < 0.005:
            skipped.append(f"{current[pid]['name']}: same as now")
            continue
        if conn.execute("SELECT 1 FROM price_changes WHERE product_id=? AND status='pending'", (pid,)).fetchone():
            skipped.append(f"{current[pid]['name']}: already waiting for approval")
            continue
        conn.execute("INSERT INTO price_changes(product_id,product_name,category,old_price,new_price,reason,proposed_by,proposed_at,batch) "
                     "VALUES(?,?,?,?,?,?,?,?,?)", (pid, current[pid]["name"], _label(current[pid]["categ_id"]),
                                                   current[pid]["list_price"], price, (c.get("reason") or "").strip()[:300],
                                                   user, time.time(), batch))
        made += 1
    conn.commit()
    return {"proposed": made, "skipped": skipped}


def propose_from_csv(conn, user, raw, reason):
    text = raw.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    r = Reader()
    products = r.read("product.template", SELLABLE, ["name", "default_code"])
    by_code = {p["default_code"]: p["id"] for p in products if p.get("default_code")}
    by_name = {" ".join(p["name"].lower().split()): p["id"] for p in products}
    changes, not_found = [], []
    for row in rows:
        name = (row.get("item_name") or row.get("name") or "").strip()
        price = (row.get("price_etb") or row.get("price") or "").strip()
        if not name or price == "":
            continue
        if (row.get("exempted") or "").strip().lower() in ("yes", "y", "1", "true"):
            price = "0"
        pid = by_code.get((row.get("code") or "").strip()) or by_name.get(_norm(name))
        group = _norm(row.get("category")).rstrip("s")
        if pid:
            changes.append({"product_id": pid, "new_price": price, "reason": reason or "CSV upload"})
        elif group in NEW_GROUPS:
            changes.append({"name": name, "category": group, "code": row.get("code"), "new_price": price,
                            "reason": reason or "CSV upload"})
        else:
            not_found.append(name)
    out = propose(conn, user, changes, batch=f"csv-{int(time.time())}")
    out["not_found"] = not_found
    return out


def pending(conn, status="pending"):
    rows = conn.execute("SELECT * FROM price_changes WHERE (?='all' OR status=?) ORDER BY id DESC LIMIT 500",
                        (status, status)).fetchall()
    return [dict(x) for x in rows]


def decide(conn, user, ids, approve, note=""):
    done, refused = [], []
    writer = Writer() if approve else None
    for cid in ids:
        row = conn.execute("SELECT * FROM price_changes WHERE id=?", (cid,)).fetchone()
        if not row or row["status"] != "pending":
            refused.append(f"{cid}: not waiting for approval")
            continue
        if row["proposed_by"] == user:
            refused.append(f"{row['product_name']}: you proposed it, so someone else must approve")
            continue
        if not approve:
            conn.execute("UPDATE price_changes SET status='rejected', decided_by=?, decided_at=?, note=? WHERE id=?",
                         (user, time.time(), note, cid))
            done.append(cid)
            continue
        try:
            if not row["product_id"]:
                if writer.read("product.template", [("name", "=ilike", row["product_name"])], ["id"]):
                    raise RuntimeError("an item with this name now exists; propose a price change instead")
                found = writer.read("product.category", [("name", "=", row["category"])], ["id"], limit=1)
                categ = found[0]["id"] if found else writer.call("product.category", "create", {"name": row["category"]})
                writer.call("product.template", "create", {"name": row["product_name"], "default_code": row["code"] or False,
                                                           "detailed_type": "service", "list_price": row["new_price"],
                                                           "categ_id": categ, "sale_ok": True})
                conn.execute("UPDATE price_changes SET status='applied', decided_by=?, decided_at=?, note=? WHERE id=?",
                             (user, time.time(), note, cid))
                done.append(cid)
                continue
            now = writer.read("product.template", [("id", "=", row["product_id"])], ["list_price"])
            if now and abs((now[0]["list_price"] or 0) - (row["old_price"] or 0)) > 0.005:
                note2 = f"price changed in Odoo since the proposal ({row['old_price']} -> {now[0]['list_price']})"
                conn.execute("UPDATE price_changes SET status='failed', decided_by=?, decided_at=?, note=? WHERE id=?",
                             (user, time.time(), note2, cid))
                refused.append(f"{row['product_name']}: {note2}; propose again")
                continue
            writer.call("product.template", "write", [row["product_id"]], {"list_price": row["new_price"]})
            check = writer.read("product.template", [("id", "=", row["product_id"])], ["list_price"])[0]["list_price"]
            ok = abs(check - row["new_price"]) < 0.005
            conn.execute("UPDATE price_changes SET status=?, decided_by=?, decided_at=?, note=? WHERE id=?",
                         ("applied" if ok else "failed", user, time.time(), note if ok else f"read back {check}", cid))
            (done if ok else refused).append(cid if ok else f"{row['product_name']}: Odoo shows {check}")
        except Exception as exc:
            conn.execute("UPDATE price_changes SET status='failed', decided_by=?, decided_at=?, note=? WHERE id=?",
                         (user, time.time(), str(exc)[:300], cid))
            refused.append(f"{row['product_name']}: {exc}")
    conn.commit()
    return {"done": done, "refused": refused}


def price_list_csv():
    r = Reader()
    rows = r.read("product.template", SELLABLE, ["name", "default_code", "list_price", "categ_id"], order="categ_id, name")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["category", "item_name", "code", "price_etb", "exempted"])
    for x in rows:
        w.writerow([_label(x["categ_id"]), x["name"], x["default_code"] or "", f"{x['list_price']:.2f}", "yes" if not x["list_price"] else "no"])
    return "\ufeff" + out.getvalue()


def price_list_pdf(made_by):
    from reportlab.platypus import Paragraph, Spacer
    from reports import _pdf_base, _table
    import datetime as dt
    r = Reader()
    rows = r.read("product.template", SELLABLE, ["name", "default_code", "list_price", "categ_id"], order="categ_id, name")
    buf, doc, story, st = _pdf_base("Price list", f"Prices in ETB as of {dt.date.today().isoformat()}", landscape_page=False)
    story.append(_table([["Group", "Item", "Code", "Price (ETB)"]] +
                        [[_label(x["categ_id"]), x["name"], x["default_code"] or "", f"{x['list_price']:,.2f}"] for x in rows],
                        [120, 250, 70, 70]))
    story += [Spacer(1, 8), Paragraph(f"<font size=7 color='#607d8b'>Made {dt.datetime.now():%Y-%m-%d %H:%M} by {made_by} from Odoo.</font>", st["Normal"])]
    doc.build(story)
    return buf.getvalue()
