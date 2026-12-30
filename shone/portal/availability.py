"""Stop doctors ordering what the hospital cannot supply today.

The pharmacy marks medicines that are out of stock and the laboratory or radiology marks tests
that cannot be done (no reagent, machine broken). The proxy sends every consultation save through
the portal, which refuses a new order for a marked item before Bahmni stores it, so it is never
billed. Optionally a medicine is also blocked when the Odoo stock count for it is zero.
"""
import time

import reports

SCHEMA = """
CREATE TABLE IF NOT EXISTS unavailable(kind TEXT, uuid TEXT, name TEXT, reason TEXT, expected TEXT, by_user TEXT,
  ts REAL, PRIMARY KEY(kind, uuid));
CREATE TABLE IF NOT EXISTS availability_settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS availability_reasons(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, text TEXT COLLATE NOCASE,
  active INTEGER DEFAULT 1, by_user TEXT, UNIQUE(kind, text));
"""
COMMON_REASONS = {
    "drug": ["Out of stock", "Expired stock", "Waiting for supplier", "Recalled or quality problem",
             "Kept for emergencies only"],
    "test": ["No reagent", "Machine broken", "Machine under maintenance or calibration", "No power or water",
             "Trained staff not available", "No supplies (tubes, strips, films)"],
}
TEST_CLASSES = ("LabTest", "LabSet", "Lab Set", "Test", "Radiology", "Radiology/Imaging Procedure")
PHARMACY_ROLES = {"Shone Pharmacist", "Shone Store Keeper"}
LAB_ROLES = {"Shone Lab Technician", "Shone Lab Head", "Shone Radiology Technician"}
CHECK_ROLES = {"Shone Cashier"}
_cache = {}


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _cached(key, seconds, make):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < seconds:
        return hit[1]
    value = make()
    _cache[key] = (time.time(), value)
    return value


def _query(sql, args=()):
    conn = reports.conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        conn.close()


def _load_catalog():
    marks = ",".join(["%s"] * len(TEST_CLASSES))
    tests = {}
    for r in _query(f"""SELECT c.uuid, n.name, n.concept_name_type AS kind FROM concept c
            JOIN concept_class k ON k.concept_class_id = c.class_id
            JOIN concept_name n ON n.concept_id = c.concept_id AND n.voided = 0 AND n.locale = 'en'
              AND n.concept_name_type IN ('FULLY_SPECIFIED', 'SHORT')
            WHERE c.retired = 0 AND k.name IN ({marks})""", TEST_CLASSES):
        t = tests.setdefault(r["uuid"], {"uuid": r["uuid"], "name": "", "short": ""})
        t["short" if r["kind"] == "SHORT" else "name"] = r["name"]
    drugs = {r["uuid"]: r for r in _query("""SELECT d.uuid, d.name, c.uuid AS concept FROM drug d
            JOIN concept c ON c.concept_id = d.concept_id WHERE d.retired = 0""")}
    members = {}
    for r in _query("""SELECT p.uuid AS parent, m.uuid AS child FROM concept_set s
            JOIN concept p ON p.concept_id = s.concept_set JOIN concept m ON m.concept_id = s.concept_id"""):
        members.setdefault(r["parent"], []).append(r["child"])
    return {"test": tests, "drug": drugs, "members": members}


def catalog():
    return _cached("catalog", 120, _load_catalog)


def seed_reasons(db):
    for kind, texts in COMMON_REASONS.items():
        for text in texts:
            db.execute("INSERT OR IGNORE INTO availability_reasons(kind, text, by_user) VALUES(?,?,'')", (kind, text))


def reasons(db, everything=False):
    out = {"test": [], "drug": []}
    where = "" if everything else " WHERE active=1"
    for r in db.execute(f"SELECT * FROM availability_reasons{where} ORDER BY id"):
        out[r["kind"]].append({"id": r["id"], "text": r["text"], "active": bool(r["active"]), "by": r["by_user"]})
    return out


def _clean_reason(text):
    text = " ".join((text or "").split())[:120]
    if len(text) < 3:
        raise Refused("Say why it is not available.")
    return text


def add_reason(db, user, kind, text):
    if kind not in COMMON_REASONS:
        raise Refused("Choose tests or medicines.")
    db.execute("INSERT OR IGNORE INTO availability_reasons(kind, text, by_user) VALUES(?,?,?)",
               (kind, _clean_reason(text), user))


def change_reason(db, reason_id, text=None, active=None):
    """Rename, hide or show a reason. Hidden reasons stay on record."""
    if not db.execute("SELECT 1 FROM availability_reasons WHERE id=?", (reason_id,)).fetchone():
        raise Refused("That reason is not on the list.", 404)
    if text is not None:
        new = _clean_reason(text)
        clash = db.execute("""SELECT 1 FROM availability_reasons a JOIN availability_reasons b ON a.kind=b.kind
                              WHERE b.id=? AND a.id<>b.id AND a.text=?""", (reason_id, new)).fetchone()
        if clash:
            raise Refused("That reason is already on the list.")
        db.execute("UPDATE availability_reasons SET text=? WHERE id=?", (new, reason_id))
    if active is not None:
        db.execute("UPDATE availability_reasons SET active=? WHERE id=?", (1 if active else 0, reason_id))


def follow_stock(db):
    row = db.execute("SELECT value FROM availability_settings WHERE key='follow_stock'").fetchone()
    return bool(row) and row[0] == "1"


def set_follow_stock(db, on):
    db.execute("INSERT OR REPLACE INTO availability_settings VALUES('follow_stock', ?)", ("1" if on else "0",))


def _stock_empty():
    """Names (lower case) of stocked Odoo products that have none left."""
    from finance import Reader
    rows = Reader().read("product.product", [("detailed_type", "=", "product")], ["name", "qty_available"])
    return {r["name"].strip().lower() for r in rows if (r.get("qty_available") or 0) <= 0}


def blocked(db):
    """({(kind, uuid): row}, note)"""
    out, note = {}, ""
    for r in db.execute("SELECT * FROM unavailable"):
        out[(r["kind"], r["uuid"])] = dict(r, auto=False)
    if follow_stock(db):
        try:
            empty = _cached("stock", 60, _stock_empty)
            for d in catalog()["drug"].values():
                if d["name"].strip().lower() in empty:
                    out.setdefault(("drug", d["uuid"]), {"kind": "drug", "uuid": d["uuid"], "name": d["name"],
                                                        "reason": "Out of stock", "expected": "", "by_user": "stock count",
                                                        "ts": None, "auto": True})
        except Exception as exc:
            note = f"Stock counts cannot be read: {str(exc)[:150]}"
    return out, note


def listing(db):
    items, note = blocked(db)
    try:
        tests = catalog()["test"]
    except Exception:
        tests = {}
    for (kind, uuid), row in items.items():
        row["short"] = tests.get(uuid, {}).get("short", "") if kind == "test" else ""
    return sorted(items.values(), key=lambda r: (r["kind"], r["name"].lower())), note


def search(db, kind, q):
    if kind not in ("test", "drug"):
        raise Refused("Choose tests or medicines.")
    items, _ = blocked(db)
    q = (q or "").strip().lower()
    rows = [x for x in catalog()[kind].values() if q in (x["name"] + " " + x.get("short", "")).lower()]
    rows.sort(key=lambda x: x["name"].lower())
    return {"total": len(rows), "items": [{"uuid": x["uuid"], "name": x["name"] or x.get("short", ""),
                                           "blocked": (kind, x["uuid"]) in items} for x in rows[:100]]}


def mark(db, user, kind, uuids, reason, expected=""):
    reason = _clean_reason(reason)
    known = catalog().get(kind) if kind in ("test", "drug") else None
    if known is None or not uuids or any(u not in known for u in uuids):
        raise Refused("Choose items from the list.")
    add_reason(db, user, kind, reason)  # a newly typed reason joins the drop-down
    names = []
    for u in uuids:
        name = known[u]["name"] or known[u].get("short", "")
        db.execute("INSERT OR REPLACE INTO unavailable VALUES(?,?,?,?,?,?,?)",
                   (kind, u, name, reason, (expected or "")[:40], user, time.time()))
        names.append(name)
    return names


def clear(db, kind, uuids):
    names = []
    for u in uuids or []:
        row = db.execute("SELECT name FROM unavailable WHERE kind=? AND uuid=?", (kind, u)).fetchone()
        if row:
            db.execute("DELETE FROM unavailable WHERE kind=? AND uuid=?", (kind, u))
            names.append(row[0])
    return names


def _inside(uuid, members, seen):
    """A panel and every test in it."""
    if uuid in seen:
        return
    seen.add(uuid)
    for child in members.get(uuid, []):
        _inside(child, members, seen)


def problems(db, body):
    """Messages for the new orders in a consultation save that cannot be supplied."""
    items, _ = blocked(db)
    if not items or not isinstance(body, dict):
        return []
    try:
        cat = catalog()
    except Exception:
        cat = {"test": {}, "drug": {}, "members": {}}  # direct matches still work
    found = []

    def say(row):
        text = f"{row['name']} ({row['reason']})"
        if text not in found:
            found.append(text)

    for o in body.get("orders") or []:
        if o.get("uuid") or o.get("voided") or o.get("action") == "DISCONTINUE":
            continue  # already ordered, or being removed
        ordered = set()
        _inside((o.get("concept") or {}).get("uuid") or o.get("conceptUuid"), cat["members"], ordered)
        for u in ordered:
            if ("test", u) in items:
                say(items[("test", u)])
    names = {r["name"].strip().lower(): r for (k, _), r in items.items() if k == "drug"}
    for o in body.get("drugOrders") or []:
        if o.get("uuid") or o.get("voided") or o.get("action") == "DISCONTINUE":
            continue
        drug = (o.get("drug") or {}).get("uuid") or o.get("drugUuid")
        typed = (o.get("drugNonCoded") or "").strip().lower()
        if drug:
            if ("drug", drug) in items:
                say(items[("drug", drug)])
        elif typed:
            if typed in names:
                say(names[typed])
        else:  # ordered by ingredient: refuse only if no form of it is left
            concept = (o.get("concept") or {}).get("uuid")
            forms = [d["uuid"] for d in cat["drug"].values() if d["concept"] == concept]
            if forms and all(("drug", f) in items for f in forms):
                say(items[("drug", forms[0])])
    return found


def affected(db):
    """Orders from today and yesterday for something that has since become unavailable."""
    items, _ = blocked(db)
    if not items:
        return []
    cat = catalog()
    rows = _query("""SELECT o.order_number AS number, o.date_activated AS at, c.uuid AS concept, d.uuid AS drug,
          (SELECT i.identifier FROM patient_identifier i WHERE i.patient_id = o.patient_id AND i.voided = 0
             ORDER BY i.preferred DESC LIMIT 1) AS card,
          (SELECT CONCAT_WS(' ', n.given_name, n.family_name) FROM person_name n WHERE n.person_id = o.patient_id
             AND n.voided = 0 ORDER BY n.preferred DESC LIMIT 1) AS patient
        FROM orders o JOIN concept c ON c.concept_id = o.concept_id
        LEFT JOIN drug_order x ON x.order_id = o.order_id LEFT JOIN drug d ON d.drug_id = x.drug_inventory_id
        WHERE o.voided = 0 AND o.order_action <> 'DISCONTINUE' AND o.date_stopped IS NULL
          AND o.date_activated >= CURDATE() - INTERVAL 1 DAY ORDER BY o.date_activated DESC""")
    out = []
    for r in rows:
        keys = []
        if r["drug"]:
            keys = [("drug", r["drug"])]
        else:
            ordered = set()
            _inside(r["concept"], cat["members"], ordered)
            keys = [("test", u) for u in ordered]
        for k in keys:
            if k in items:
                out.append({"number": r["number"], "at": str(r["at"]), "card": r["card"], "patient": r["patient"],
                            "item": items[k]["name"], "reason": items[k]["reason"]})
                break
    return out
