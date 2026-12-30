"""Finance and stock reports for the Shone portal, read from Odoo with a read-only account.

Revenue by payment scheme (cash, CBHI, credit…), by cashier and by department (shop),
outstanding balances, CBHI claims per period with the members' CBHI numbers, and items
below their minimum stock.
"""
import datetime as dt
import io
import os

ODOO = os.environ.get("ODOO_URL", "http://odoo:8069")
DB = os.environ.get("ODOO_DB_NAME", "odoo")
USER = os.environ.get("ODOO_READER_USER", "")
PASSWORD = os.environ.get("ODOO_READER_PASSWORD", "")


class Reader:
    """Odoo over JSON-RPC (it carries empty values that XML-RPC cannot)."""

    def __init__(self):
        if not USER:
            raise RuntimeError("Finance is not set up yet (run shone/finance/install_finance.sh).")
        self.uid = self._rpc("common", "authenticate", [DB, USER, PASSWORD, {}])
        if not self.uid:
            raise RuntimeError("The portal could not sign in to Odoo (check ODOO_READER_PASSWORD).")

    @staticmethod
    def _rpc(service, method, args):
        import requests
        r = requests.post(f"{ODOO}/jsonrpc", json={"jsonrpc": "2.0", "method": "call", "id": 1,
                                                   "params": {"service": service, "method": method, "args": args}}, timeout=60)
        r.raise_for_status()
        body = r.json()
        if body.get("error"):
            err = body["error"].get("data", {}).get("message") or body["error"].get("message")
            raise RuntimeError(f"Odoo: {err}")
        return body.get("result")

    def call(self, model, method, *args, **kw):
        return self._rpc("object", "execute_kw", [DB, self.uid, PASSWORD, model, method, list(args), kw])

    def group(self, model, domain, fields, groupby):
        return self.call(model, "read_group", domain, fields, groupby, lazy=False)

    def read(self, model, domain, fields, **kw):
        return self.call(model, "search_read", domain, fields=fields, **kw)


def _range(start, end):
    today = dt.date.today()
    s = dt.date.fromisoformat(start) if start else today
    e = dt.date.fromisoformat(end) if end else today
    return s.isoformat(), e.isoformat()


def _label(v):
    import re
    text = v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else (v or "—")
    return re.sub(r" \((All|Services|All / Saleable|Saleable)\)$", "", str(text))


def summary(start, end):
    s, e = _range(start, end)
    r = Reader()
    pay_dom = [("payment_type", "=", "inbound"), ("state", "=", "posted"), ("date", ">=", s), ("date", "<=", e)]
    inv_dom = [("move_type", "=", "out_invoice"), ("state", "=", "posted"), ("invoice_date", ">=", s), ("invoice_date", "<=", e)]
    by_journal = [{"name": _label(g["journal_id"]), "amount": g["amount"], "count": g["__count"]}
                  for g in r.group("account.payment", pay_dom, ["amount:sum"], ["journal_id"])]
    by_cashier = [{"name": _label(g["create_uid"]), "amount": g["amount"], "count": g["__count"]}
                  for g in r.group("account.payment", pay_dom, ["amount:sum"], ["create_uid"])]
    # Departments: Bahmni sends each order to a shop (Pharmacy, Laboratory, Radiology, Services)
    so_dom = [("state", "in", ["sale", "done"]), ("date_order", ">=", f"{s} 00:00:00"), ("date_order", "<=", f"{e} 23:59:59")]
    by_shop = [{"name": _label(g.get("shop_id")), "invoiced": g["amount_total"], "count": g["__count"]}
               for g in r.group("sale.order", so_dom, ["amount_total:sum"], ["shop_id"])]
    unpaid = r.group("account.move", inv_dom + [("payment_state", "in", ["not_paid", "partial"])], ["amount_residual:sum"], [])
    by_day = [{"day": g["date:day"], "amount": g["amount"]}
              for g in r.group("account.payment", pay_dom, ["amount:sum"], ["date:day"])]
    top = r.group("account.move.line", [("move_id.move_type", "=", "out_invoice"), ("move_id.state", "=", "posted"),
                                        ("move_id.invoice_date", ">=", s), ("move_id.invoice_date", "<=", e),
                                        ("display_type", "=", "product")],
                  ["price_subtotal:sum", "quantity:sum"], ["product_id"])
    top = sorted(({"name": _label(g["product_id"]), "amount": g["price_subtotal"], "qty": g["quantity"]} for g in top),
                 key=lambda x: -x["amount"])[:25]
    outstanding = r.group("account.move", [("move_type", "=", "out_invoice"), ("state", "=", "posted"),
                                           ("payment_state", "in", ["not_paid", "partial"])], ["amount_residual:sum"], [])
    return {"start": s, "end": e, "collected": sum(x["amount"] for x in by_journal),
            "invoiced": sum(x["invoiced"] for x in by_shop),
            "unpaid_period": (unpaid[0]["amount_residual"] if unpaid else 0) or 0,
            "outstanding_all_time": (outstanding[0]["amount_residual"] if outstanding else 0) or 0,
            "by_journal": by_journal, "by_cashier": by_cashier, "by_shop": by_shop, "by_day": by_day, "top_items": top}


def cbhi_claims(start, end):
    s, e = _range(start, end)
    r = Reader()
    attrs = r.read("res.partner.attributes", [("name", "=", "cbhiNumber"), ("value", "!=", False)], ["partner_id", "value"])
    numbers = {a["partner_id"][0]: a["value"] for a in attrs if a.get("partner_id")}
    if not numbers:
        return {"start": s, "end": e, "claims": [], "total": 0, "members": 0}
    moves = r.read("account.move", [("move_type", "=", "out_invoice"), ("state", "=", "posted"),
                                    ("invoice_date", ">=", s), ("invoice_date", "<=", e),
                                    ("partner_id", "in", list(numbers))],
                   ["name", "invoice_date", "partner_id", "amount_total", "invoice_origin", "invoice_line_ids"], order="invoice_date")
    origins = sorted({m["invoice_origin"] for m in moves if m.get("invoice_origin")})
    shops = {o["name"]: _label(o["shop_id"]) for o in r.read("sale.order", [("name", "in", origins)], ["name", "shop_id"])} if origins else {}
    line_ids = [i for m in moves for i in m["invoice_line_ids"]]
    lines = {l["id"]: l for l in r.read("account.move.line", [("id", "in", line_ids), ("display_type", "=", "product")],
                                        ["product_id", "quantity", "price_subtotal"])} if line_ids else {}
    claims = []
    for m in moves:
        pid = m["partner_id"][0]
        items = [f"{_label(lines[i]['product_id'])} ×{lines[i]['quantity']:g}" for i in m["invoice_line_ids"] if i in lines]
        claims.append({"date": m["invoice_date"], "invoice": m["name"], "patient": _label(m["partner_id"]),
                       "cbhi_number": numbers.get(pid, ""), "department": shops.get(m.get("invoice_origin"), "—"),
                       "items": "; ".join(items), "amount": m["amount_total"]})
    return {"start": s, "end": e, "claims": claims, "total": sum(c["amount"] for c in claims),
            "members": len({c["cbhi_number"] for c in claims})}


def low_stock():
    r = Reader()
    rows = r.read("stock.warehouse.orderpoint", [], ["product_id", "product_min_qty", "product_max_qty", "qty_on_hand",
                                                    "qty_forecast", "location_id"])
    out = [{"item": _label(x["product_id"]), "on_hand": x.get("qty_on_hand") or 0, "forecast": x.get("qty_forecast") or 0,
            "minimum": x["product_min_qty"], "maximum": x["product_max_qty"], "location": _label(x["location_id"]),
            "to_order": max(0, x["product_max_qty"] - (x.get("qty_forecast") or 0))}
           for x in rows if (x.get("qty_on_hand") or 0) < x["product_min_qty"]]
    return sorted(out, key=lambda x: x["on_hand"] - x["minimum"])


def payments_by_login(start, end):
    """For the staff report: money collected per Odoo login (same as the Bahmni username)."""
    s, e = _range(start, end)
    r = Reader()
    groups = r.group("account.payment", [("payment_type", "=", "inbound"), ("state", "=", "posted"),
                                         ("date", ">=", s), ("date", "<=", e)], ["amount:sum"], ["create_uid"])
    ids = [g["create_uid"][0] for g in groups if g.get("create_uid")]
    logins = {u["id"]: u["login"] for u in r.read("res.users", [("id", "in", ids)], ["login"])} if ids else {}
    return {logins.get(g["create_uid"][0]): (g["__count"], g["amount"]) for g in groups if g.get("create_uid")}


def money(v):
    return f"{v:,.2f}"


def summary_pdf(data, made_by):
    from reportlab.platypus import Paragraph, Spacer
    from reports import _pdf_base, _table, bar_chart
    buf, doc, story, st = _pdf_base("Revenue and billing report", f"Period: {data['start']} to {data['end']} · amounts in ETB",
                                    landscape_page=False)
    story.append(_table([["Collected", "Billed", "Unpaid in period", "Unpaid (all time)"],
                         [money(data["collected"]), money(data["invoiced"]), money(data["unpaid_period"]), money(data["outstanding_all_time"])]],
                        [120, 120, 120, 120]))
    for title, rows, cols in (
            ("By payment scheme", data["by_journal"], [("name", "Scheme / journal"), ("count", "Payments"), ("amount", "Amount")]),
            ("By cashier", data["by_cashier"], [("name", "Cashier"), ("count", "Payments"), ("amount", "Amount")]),
            ("By department", data["by_shop"], [("name", "Department"), ("count", "Orders"), ("invoiced", "Billed")]),
            ("Top items", data["top_items"], [("name", "Item"), ("qty", "Quantity"), ("amount", "Amount")])):
        if not rows:
            continue
        story += [Spacer(1, 8), Paragraph(title, st["Heading3"]),
                  _table([[c[1] for c in cols]] + [[money(r[k]) if isinstance(r[k], float) else str(r[k]) for k, _ in cols] for r in rows],
                         [220] + [90] * (len(cols) - 1))]
    if data["by_day"]:
        story += [Spacer(1, 8), bar_chart([d["day"] for d in data["by_day"]][-31:], [round(d["amount"]) for d in data["by_day"]][-31:],
                                          "Collected per day (ETB)", width=500)]
    story += [Spacer(1, 8), Paragraph(f"<font size=7 color='#607d8b'>Made {dt.datetime.now():%Y-%m-%d %H:%M} by {made_by} from Odoo.</font>", st["Normal"])]
    doc.build(story)
    return buf.getvalue()


def cbhi_pdf(data, made_by):
    from reportlab.platypus import Paragraph, Spacer
    from reports import _pdf_base, _table
    buf, doc, story, st = _pdf_base("CBHI claim", f"Period: {data['start']} to {data['end']} · {data['members']} members · "
                                    f"{len(data['claims'])} invoices · total ETB {money(data['total'])}")
    rows = [["Date", "Invoice", "Patient", "CBHI number", "Department", "Services and items", "Amount (ETB)"]]
    rows += [[c["date"], c["invoice"], c["patient"], c["cbhi_number"], c["department"], c["items"], money(c["amount"])] for c in data["claims"]]
    rows.append(["", "", "", "", "", "Total", money(data["total"])])
    story.append(_table(rows, [55, 70, 110, 80, 70, 250, 70]))
    story += [Spacer(1, 14), Paragraph("Prepared by: ____________________   Checked by: ____________________   "
                                       "Hospital stamp: ____________", st["Normal"]),
              Spacer(1, 6), Paragraph(f"<font size=7 color='#607d8b'>Made {dt.datetime.now():%Y-%m-%d %H:%M} by {made_by} from Odoo.</font>", st["Normal"])]
    doc.build(story)
    return buf.getvalue()


def cbhi_csv(data):
    import csv
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "invoice", "patient", "cbhi_number", "department", "items", "amount_etb"])
    for c in data["claims"]:
        w.writerow([c["date"], c["invoice"], c["patient"], c["cbhi_number"], c["department"], c["items"], f"{c['amount']:.2f}"])
    return "\ufeff" + out.getvalue()
