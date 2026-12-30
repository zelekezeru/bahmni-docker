"""Front desk: patient card with QR code, waiting queue, and the monthly tally.

The card's QR code holds only the patient ID, so a USB scanner types it straight
into any Bahmni or desk search box. The waiting-room board shows ticket numbers
only, never names. The monthly tally is read from OpenMRS with the read-only
reports account; it is a working tally, not the Ministry's official form.
"""
import datetime as dt
import io
import time

import reports
from pdftext import register

STATIONS = ["Card office", "Triage", "OPD 1", "OPD 2", "OPD 3", "Emergency", "Laboratory",
            "Radiology", "Pharmacy", "Cashier"]
AGE_GROUPS = ["under 5", "5-14", "15-29", "30-64", "65+", "unknown"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, number INTEGER,
  station TEXT, patient_uuid TEXT, identifier TEXT, name TEXT, urgent INTEGER DEFAULT 0,
  status TEXT DEFAULT 'waiting', created_at REAL, created_by TEXT, called_at REAL, done_at REAL, pos REAL,
  discharged_at REAL);
"""


def prepare(conn):
    conn.executescript(SCHEMA)
    have = [r[1] for r in conn.execute("PRAGMA table_info(queue)")]
    for column in ("pos", "discharged_at"):
        if column not in have:
            conn.execute(f"ALTER TABLE queue ADD COLUMN {column} REAL")
    conn.commit()


def today():
    # Ethiopia is UTC+3 all year
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).date().isoformat()


def add_ticket(conn, station, uuid, identifier, name, urgent, user, number=None):
    if station not in STATIONS:
        raise ValueError("Choose where the patient is going.")
    if not (identifier or name):
        raise ValueError("Find the patient first.")
    day = today()
    conn.execute("BEGIN IMMEDIATE")
    held = conn.execute("SELECT number FROM queue WHERE day=? AND station=? AND identifier=? "
                        "AND identifier<>'' AND status IN ('waiting','called')",
                        (day, station, identifier)).fetchone()
    if held:
        conn.rollback()
        raise ValueError(f"Already in this queue with number {held[0]}.")
    number = number or conn.execute("SELECT COALESCE(MAX(number),0)+1 FROM queue WHERE day=?", (day,)).fetchone()[0]
    pos = conn.execute("SELECT MAX(COALESCE(MAX(pos),0), COALESCE(MAX(number),0))+1 FROM queue WHERE day=?", (day,)).fetchone()[0]
    conn.execute("INSERT INTO queue(day,number,station,patient_uuid,identifier,name,urgent,created_at,created_by,pos) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (day, number, station, uuid, identifier[:50], name[:120], int(bool(urgent)), time.time(), user, pos))
    conn.commit()
    return number


def tickets(conn, station=None):
    sql = "SELECT * FROM queue WHERE day=? AND status IN ('waiting','called')"
    args = [today()]
    if station:
        sql += " AND station=?"
        args.append(station)
    sql += " ORDER BY status='called' DESC, urgent DESC, COALESCE(pos,number), number"
    return [dict(r) for r in conn.execute(sql, args)]


def board(conn):
    """For the waiting-room screen: numbers only."""
    rows = tickets(conn)
    return [{"station": s,
             "now": [r["number"] for r in rows if r["station"] == s and r["status"] == "called"],
             "next": [r["number"] for r in rows if r["station"] == s and r["status"] == "waiting"][:5]}
            for s in STATIONS if any(r["station"] == s for r in rows)]


def move(conn, ticket, action):
    status, stamp = {"call": ("called", "called_at"), "done": ("done", "done_at"),
                     "cancel": ("cancelled", "done_at")}[action]
    cur = conn.execute(f"UPDATE queue SET status=?, {stamp}=? WHERE id=? AND status IN ('waiting','called')",
                       (status, time.time(), ticket))
    conn.commit()
    return cur.rowcount == 1


def send_on(conn, ticket, station, user):
    """Finish here and join the next department's queue with the same number."""
    r = conn.execute("SELECT * FROM queue WHERE id=? AND day=? AND status IN ('waiting','called')",
                     (ticket, today())).fetchone()
    if not r or station not in STATIONS or station == r["station"]:
        raise ValueError("Choose another department.")
    number = add_ticket(conn, station, r["patient_uuid"], r["identifier"], r["name"], r["urgent"], user, r["number"])
    move(conn, ticket, "done")
    return number


def discharge(conn, ticket):
    """The patient leaves the hospital: the visit's clock stops."""
    now = time.time()
    cur = conn.execute("UPDATE queue SET status='done', done_at=?, discharged_at=? WHERE id=? "
                       "AND status IN ('waiting','called')", (now, now, ticket))
    conn.commit()
    return cur.rowcount == 1


def reorder(conn, ticket, direction):
    """Swap a waiting ticket with the one before or after it. Urgent patients stay ahead."""
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT station, urgent FROM queue WHERE id=? AND day=? AND status='waiting'",
                       (ticket, today())).fetchone()
    line = [r for r in tickets(conn, row[0]) if r["status"] == "waiting" and r["urgent"] == row[1]] if row else []
    ids = [r["id"] for r in line]
    i = ids.index(ticket) if ticket in ids else -1
    j = i + (-1 if direction == "up" else 1)
    if i < 0 or not 0 <= j < len(line):
        conn.rollback()
        return False
    a, b = line[i], line[j]
    for who, pos in ((a, b["pos"] or b["number"]), (b, a["pos"] or a["number"])):
        conn.execute("UPDATE queue SET pos=? WHERE id=?", (pos, who["id"]))
    conn.commit()
    return True


def slip(conn, number):
    """Today's ticket by number, with how many are waiting before it at the same place."""
    row = conn.execute("SELECT * FROM queue WHERE day=? AND number=? ORDER BY id DESC", (today(), number)).fetchone()
    if not row:
        return None
    ids = [r["id"] for r in tickets(conn, row["station"]) if r["status"] == "waiting"]
    return {**dict(row), "ahead": ids.index(row["id"]) if row["id"] in ids else 0}


def slip_html(t, facility, width):
    """A page sized for a thermal roll; the browser prints it through the printer's own driver."""
    from html import escape
    e = lambda v: escape(str(v or ""))
    when = dt.datetime.fromtimestamp(t["created_at"], dt.timezone.utc) + dt.timedelta(hours=3)
    width = 58 if width == 58 else 80
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Ticket {e(t['number'])}</title>
<style>@page{{size:{width}mm auto;margin:0}}body{{width:{width - 8}mm;margin:0 auto;padding:3mm 0 8mm;color:#000;background:#fff;
font:12px/1.4 Arial,"Noto Sans Ethiopic",sans-serif;text-align:center}}h1{{font-size:14px;margin:0}}.n{{font-size:54px;font-weight:700;line-height:1.1}}
.s{{font-size:18px;font-weight:700}}hr{{border:0;border-top:1px dashed #000}}.u{{border:2px solid #000;font-weight:700}}</style></head><body>
<h1>{e(facility.get('name'))}</h1><div>{e(facility.get('name_am'))}</div><hr>
<div>Queue number / የወረፋ ቁጥር</div><div class="n">{e(t['number'])}</div><div class="s">{e(t['station'])}</div>
{'<div class="u">URGENT / አስቸኳይ</div>' if t['urgent'] else ''}<hr>
<div><b>{e(t['name'])}</b></div><div>{e(t['identifier'])}</div>
<div>Waiting before you / ከእርስዎ በፊት: <b>{e(t['ahead'])}</b></div>
<div>{when.strftime('%d/%m/%Y %H:%M')}</div><hr><div>Please wait until your number is called.<br>ቁጥርዎ እስኪጠራ ይጠብቁ።</div>
<script>onload=function(){{print()}}</script></body></html>"""


# ------------------------------------------------------------ patient card
def card_pdf(patient, facility):
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas
    register()
    out = io.BytesIO()
    w, h = 85.6 * mm, 54 * mm
    c = canvas.Canvas(out, pagesize=(w, h))

    def line(text, x, y, size, width, bold=False):
        text = str(text or "")
        ethiopic = any("\u1200" <= ch <= "\u139f" for ch in text)
        font = ("Ethiopic-Bold" if bold else "Ethiopic") if ethiopic else ("Helvetica-Bold" if bold else "Helvetica")
        while size > 5 and stringWidth(text, font, size) > width:
            size -= 0.5
        c.setFont(font, size)
        c.drawString(x, y, text)

    c.setFillColorRGB(0.11, 0.14, 0.25)
    c.rect(0, h - 14 * mm, w, 14 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    line(facility.get("name"), 4 * mm, h - 6.5 * mm, 11, w - 8 * mm, True)
    line(facility.get("name_am"), 4 * mm, h - 11.5 * mm, 9, w - 8 * mm)
    c.setFillColorRGB(0, 0, 0)
    text_w = w - 36 * mm
    line(patient["name"], 4 * mm, h - 23 * mm, 11, text_w, True)
    line(patient["identifier"], 4 * mm, h - 31 * mm, 14, text_w, True)
    line(f"Sex: {patient.get('gender') or '-'}    Born: {(patient.get('birthdate') or '-')[:4]}",
         4 * mm, h - 38 * mm, 8, text_w)
    line("Bring this card every visit.", 4 * mm, 4 * mm, 7, text_w)
    side = 30 * mm
    qr = QrCodeWidget(patient["identifier"])
    x0, y0, x1, y1 = qr.getBounds()
    d = Drawing(side, side, transform=[side / (x1 - x0), 0, 0, side / (y1 - y0), 0, 0])
    d.add(qr)
    renderPDF.draw(d, c, w - side - 2 * mm, 5 * mm)
    c.save()
    return out.getvalue()


# ------------------------------------------------------------ monthly tally
def et_to_gregorian(y, m, d=1):
    """Ethiopian date to Gregorian (same arithmetic as the calendar in guide.js)."""
    jdn = 1723856 + 365 + 365 * (y - 1) + y // 4 + 30 * m + d - 31
    return dt.date.fromordinal(jdn - 1721425)


def month_range(year, month, calendar):
    if calendar == "et":
        if not (1900 < year < 2200 and 1 <= month <= 13):
            raise ValueError("Choose a month.")
        start = et_to_gregorian(year, month)
        end = et_to_gregorian(year + 1, 1) if month == 13 else et_to_gregorian(year, month + 1)
    else:
        if not (1900 < year < 2200 and 1 <= month <= 12):
            raise ValueError("Choose a month.")
        start = dt.date(year, month, 1)
        end = dt.date(year + month // 12, month % 12 + 1, 1)
    return start, end


def _age(column):
    a = f"TIMESTAMPDIFF(YEAR, p.birthdate, {column})"
    return (f"CASE WHEN p.birthdate IS NULL THEN 'unknown' WHEN {a}<5 THEN 'under 5' WHEN {a}<15 THEN '5-14' "
            f"WHEN {a}<30 THEN '15-29' WHEN {a}<65 THEN '30-64' ELSE '65+' END")


VISITS_SQL = f"""
SELECT CONCAT(vt.name, IF(EXISTS(SELECT 1 FROM visit o WHERE o.patient_id=v.patient_id AND o.voided=0
         AND o.date_started<v.date_started), ' (repeat)', ' (new)')) AS item,
       p.gender AS sex, {_age('v.date_started')} AS age, COUNT(*) AS n
FROM visit v JOIN visit_type vt ON vt.visit_type_id=v.visit_type_id
JOIN person p ON p.person_id=v.patient_id
WHERE v.voided=0 AND v.date_started>=%s AND v.date_started<%s
GROUP BY item, sex, age"""

# Bahmni keeps a diagnosis as a group of observations. Revised and ruled-out ones are left out.
DIAGNOSIS_SQL = f"""
SELECT COALESCE(vn.name, o.value_text) AS item, p.gender AS sex, {_age('o.obs_datetime')} AS age,
       COUNT(DISTINCT o.person_id, DATE(o.obs_datetime)) AS n
FROM obs o
JOIN concept_name qn ON qn.concept_id=o.concept_id AND qn.voided=0 AND qn.concept_name_type='FULLY_SPECIFIED'
     AND qn.locale='en' AND qn.name IN ('Coded Diagnosis','Non-coded Diagnosis')
LEFT JOIN concept_name vn ON vn.concept_id=o.value_coded AND vn.voided=0
     AND vn.concept_name_type='FULLY_SPECIFIED' AND vn.locale='en'
JOIN person p ON p.person_id=o.person_id
WHERE o.voided=0 AND o.obs_datetime>=%s AND o.obs_datetime<%s
  AND NOT EXISTS(SELECT 1 FROM obs s JOIN concept_name sn ON sn.concept_id=s.concept_id AND sn.voided=0
        AND sn.concept_name_type='FULLY_SPECIFIED' AND sn.locale='en'
      LEFT JOIN concept_name sv ON sv.concept_id=s.value_coded AND sv.voided=0
        AND sv.concept_name_type='FULLY_SPECIFIED' AND sv.locale='en'
      WHERE s.obs_group_id=o.obs_group_id AND s.voided=0 AND (
        (sn.name='Bahmni Diagnosis Revised' AND (s.value_coded=(SELECT CAST(property_value AS UNSIGNED)
              FROM global_property WHERE property='concept.true') OR LOWER(sv.name) IN ('true','yes')))
        OR (sn.name='Diagnosis Certainty' AND sv.name LIKE '%%Ruled Out%%')))
GROUP BY item, sex, age ORDER BY item"""


def tally(rows):
    """Rows of (item, sex, age, n) into one line per item with a column per age group and sex."""
    out = {}
    for r in rows:
        line = out.setdefault(r["item"] or "(not written)", {})
        key = f"{r['sex'] if r['sex'] in ('M', 'F') else 'other'} {r['age']}"
        line[key] = line.get(key, 0) + int(r["n"])
        line["total"] = line.get("total", 0) + int(r["n"])
    return sorted(({"item": k, **v} for k, v in out.items()), key=lambda x: (-x["total"], x["item"]))


def monthly(year, month, calendar):
    start, end = month_range(year, month, calendar)
    conn = reports.conn()
    try:
        with conn.cursor() as cur:
            cur.execute(VISITS_SQL, (start, end))
            visits = tally(cur.fetchall())
            cur.execute(DIAGNOSIS_SQL, (start, end))
            diagnoses = tally(cur.fetchall())
    finally:
        conn.close()
    columns = [f"{s} {a}" for s in ("M", "F", "other") for a in AGE_GROUPS]
    used = [c for c in columns if any(c in r for r in visits + diagnoses)]
    return {"from": start, "to": end - dt.timedelta(days=1), "columns": used,
            "visits": visits, "diagnoses": diagnoses}


def monthly_csv(data):
    import csv
    out = io.StringIO()
    w = csv.writer(out)

    def safe(v):  # stop a spreadsheet running a diagnosis text as a formula
        v = str(v)
        return "'" + v if v and v[0] in "=+-@\t\r" else v
    w.writerow(["From", data["from"], "To", data["to"]])
    for title, key in (("Visits", "visits"), ("Diagnoses", "diagnoses")):
        w.writerow([])
        w.writerow([title] + data["columns"] + ["total"])
        for r in data[key]:
            w.writerow([safe(r["item"])] + [r.get(c, 0) for c in data["columns"]] + [r["total"]])
    return "\ufeff" + out.getvalue()
