"""Staff activity reports for the Shone portal (admin only).

Reads the OpenMRS database with a read-only account and counts, per staff
member and date range: patients registered, visits opened, patients seen,
records (encounters) by type, observations, orders by type, sign-ins and
audit-log events. Lab results per technician come from OpenELIS when it
can be reached. Output is JSON for the page and a PDF for download.
"""
import datetime as dt
import io
import os
import re

import pymysql

DB = dict(host=os.environ.get("OPENMRS_DB_HOST", "openmrsdb"),
          user=os.environ.get("REPORTS_DB_USER", ""),
          password=os.environ.get("REPORTS_DB_PASSWORD", ""),
          database=os.environ.get("OPENMRS_DB_NAME", "openmrs"),
          charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor, read_timeout=120)
ELIS = dict(host=os.environ.get("OPENELIS_DB_HOST", "openelisdb"),
            dbname=os.environ.get("OPENELIS_DB_NAME", "clinlims"),
            user=os.environ.get("OPENELIS_DB_USER", ""),
            password=os.environ.get("OPENELIS_DB_PASSWORD", ""))
# OpenELIS keeps who last changed a result in result.sys_user_id. If the
# hospital's OpenELIS differs, set OPENELIS_RESULTS_SQL in shone-portal.env.
ELIS_SQL = os.environ.get("OPENELIS_RESULTS_SQL", """
    SELECT su.login_name AS username, COUNT(*) AS n
    FROM clinlims.result r JOIN clinlims.system_user su ON su.id = r.sys_user_id
    WHERE r.lastupdated >= %s AND r.lastupdated < %s
    GROUP BY su.login_name""")


def conn():
    if not DB["user"]:
        raise RuntimeError("Reports are not set up yet (REPORTS_DB_USER missing). Run install_portal.sh.")
    return pymysql.connect(**DB)


def parse_range(start, end):
    today = dt.date.today()
    s = dt.date.fromisoformat(start) if start else today.replace(day=1)
    e = dt.date.fromisoformat(end) if end else today
    return s, e + dt.timedelta(days=1)  # end is inclusive for people, exclusive for SQL


STAFF_SQL = """
SELECT u.user_id, u.username, u.system_id,
       TRIM(CONCAT_WS(' ', pn.given_name, pn.middle_name, pn.family_name)) AS name,
       GROUP_CONCAT(DISTINCT ur.role ORDER BY ur.role SEPARATOR '; ') AS roles
FROM users u
LEFT JOIN person_name pn ON pn.person_id = u.person_id AND pn.preferred = 1 AND pn.voided = 0
LEFT JOIN user_role ur ON ur.user_id = u.user_id
WHERE u.retired = 0 AND u.username NOT IN ('daemon', 'shone-portal-service')
GROUP BY u.user_id, u.username, u.system_id, name
"""

COUNT_SQL = {
    "patients_registered": "SELECT creator AS user_id, COUNT(*) n FROM patient WHERE voided=0 AND date_created>=%s AND date_created<%s GROUP BY creator",
    "visits_opened": "SELECT creator AS user_id, COUNT(*) n FROM visit WHERE voided=0 AND date_created>=%s AND date_created<%s GROUP BY creator",
    "records_entered": "SELECT creator AS user_id, COUNT(*) n FROM encounter WHERE voided=0 AND date_created>=%s AND date_created<%s GROUP BY creator",
    "observations": "SELECT creator AS user_id, COUNT(*) n FROM obs WHERE voided=0 AND date_created>=%s AND date_created<%s GROUP BY creator",
    "patients_seen": """SELECT u.user_id, COUNT(DISTINCT e.patient_id) n FROM encounter_provider ep
        JOIN encounter e ON e.encounter_id=ep.encounter_id AND e.voided=0
        JOIN provider p ON p.provider_id=ep.provider_id JOIN users u ON u.person_id=p.person_id
        WHERE ep.voided=0 AND e.encounter_datetime>=%s AND e.encounter_datetime<%s GROUP BY u.user_id""",
    "sign_ins": "SELECT user_id, COUNT(*) n FROM audit_log WHERE event_type LIKE 'USER_LOGIN_SUCCESS%%' AND date_created>=%s AND date_created<%s GROUP BY user_id",
    "audit_events": "SELECT user_id, COUNT(*) n FROM audit_log WHERE date_created>=%s AND date_created<%s GROUP BY user_id",
    # Days the person used Bahmni: any day with a sign-in, a logged action or something they entered.
    "days_active": """SELECT user_id, COUNT(DISTINCT d) n FROM (
        SELECT user_id, DATE(date_created) d FROM audit_log WHERE date_created>=%(s)s AND date_created<%(e)s
        UNION SELECT creator, DATE(date_created) FROM encounter WHERE date_created>=%(s)s AND date_created<%(e)s
        UNION SELECT creator, DATE(date_created) FROM obs WHERE date_created>=%(s)s AND date_created<%(e)s
        UNION SELECT creator, DATE(date_created) FROM patient WHERE date_created>=%(s)s AND date_created<%(e)s
        UNION SELECT creator, DATE(date_created) FROM orders WHERE date_created>=%(s)s AND date_created<%(e)s
        ) x GROUP BY user_id""",
    "admissions": """SELECT e.creator AS user_id, COUNT(*) n FROM encounter e JOIN encounter_type et ON et.encounter_type_id=e.encounter_type
        WHERE e.voided=0 AND et.name='ADMISSION' AND e.date_created>=%s AND e.date_created<%s GROUP BY e.creator""",
    "discharges": """SELECT e.creator AS user_id, COUNT(*) n FROM encounter e JOIN encounter_type et ON et.encounter_type_id=e.encounter_type
        WHERE e.voided=0 AND et.name='DISCHARGE' AND e.date_created>=%s AND e.date_created<%s GROUP BY e.creator""",
    # Operating theatre (Bahmni OT module): completed surgeries as main surgeon, and as other team member.
    "surgeries_main": """SELECT u.user_id, COUNT(*) n FROM surgical_appointment sa
        JOIN surgical_block sb ON sb.surgical_block_id=sa.surgical_block_id
        JOIN provider p ON p.provider_id=sb.primary_provider_id JOIN users u ON u.person_id=p.person_id
        WHERE sa.voided=0 AND sa.status='COMPLETED' AND sb.start_datetime>=%s AND sb.start_datetime<%s GROUP BY u.user_id""",
    "surgeries_team": """SELECT u.user_id, COUNT(DISTINCT sap.surgical_appointment_id) n FROM surgical_appointment_provider sap
        JOIN surgical_appointment sa ON sa.surgical_appointment_id=sap.surgical_appointment_id AND sa.voided=0 AND sa.status='COMPLETED'
        JOIN surgical_block sb ON sb.surgical_block_id=sa.surgical_block_id
        JOIN provider p ON p.provider_id=sap.provider_id JOIN users u ON u.person_id=p.person_id
        WHERE sb.start_datetime>=%s AND sb.start_datetime<%s GROUP BY u.user_id""",
    "appointments_booked": "SELECT creator AS user_id, COUNT(*) n FROM patient_appointment WHERE voided=0 AND date_created>=%s AND date_created<%s GROUP BY creator",
}
BY_TYPE_SQL = {
    "records_by_type": """SELECT e.creator AS user_id, et.name AS kind, COUNT(*) n FROM encounter e
        JOIN encounter_type et ON et.encounter_type_id=e.encounter_type
        WHERE e.voided=0 AND e.date_created>=%s AND e.date_created<%s GROUP BY e.creator, et.name""",
    "orders_by_type": """SELECT u.user_id, ot.name AS kind, COUNT(*) n FROM orders o
        JOIN order_type ot ON ot.order_type_id=o.order_type_id
        JOIN provider p ON p.provider_id=o.orderer JOIN users u ON u.person_id=p.person_id
        WHERE o.voided=0 AND o.order_action='NEW' AND o.date_activated>=%s AND o.date_activated<%s
        GROUP BY u.user_id, ot.name""",
}
LABELS = [("days_active", "Days in the system"), ("patients_registered", "Patients registered"), ("visits_opened", "Visits opened"),
          ("patients_seen", "Patients seen"), ("records_entered", "Records entered"),
          ("observations", "Observations"), ("orders_total", "Orders placed"),
          ("lab_orders", "Lab orders"), ("radiology_orders", "Imaging orders"), ("drug_orders", "Prescriptions"),
          ("lab_results", "Lab results"), ("admissions", "Admissions"), ("discharges", "Discharges"),
          ("surgeries_main", "Surgeries (main)"), ("surgeries_team", "Surgeries (team)"),
          ("appointments_booked", "Appointments booked"),
          ("payments_collected", "Payments taken"), ("amount_collected", "ETB collected"), ("sign_ins", "Sign-ins"), ("audit_events", "Logged actions")]


def add_role_standard(rows):
    """Compare each person with the median of everyone holding the same main role."""
    import statistics
    groups = {}
    for st in rows:
        main = (st["roles"] or "No role").split("; ")[0]
        st["main_role"] = main
        groups.setdefault(main, []).append(st)
    for main, members in groups.items():
        med = {}
        for k, _ in LABELS:
            vals = [m["counts"].get(k, 0) for m in members]
            med[k] = statistics.median(vals) if vals else 0
        for m in members:
            m["role_median"] = med
            m["role_size"] = len(members)
    return rows


def staff_summary(start, end, role=""):
    s, e = parse_range(start, end)
    notes = []
    with conn() as c, c.cursor() as cur:
        cur.execute(STAFF_SQL)
        staff = {r["user_id"]: {**r, "counts": {}, "records_by_type": {}, "orders_by_type": {}} for r in cur.fetchall()}
        for key, sql in COUNT_SQL.items():
            try:
                cur.execute(sql, {"s": s, "e": e} if "%(s)s" in sql else (s, e))
                for r in cur.fetchall():
                    if r["user_id"] in staff:
                        staff[r["user_id"]]["counts"][key] = r["n"]
            except pymysql.MySQLError as exc:
                notes.append(f"{key}: not available ({exc.args[-1]})")
        for key, sql in BY_TYPE_SQL.items():
            cur.execute(sql, (s, e))
            for r in cur.fetchall():
                if r["user_id"] in staff:
                    staff[r["user_id"]][key][r["kind"]] = r["n"]
    for st in staff.values():
        st["counts"]["orders_total"] = sum(st["orders_by_type"].values())
        st["counts"]["lab_orders"] = sum(v for k, v in st["orders_by_type"].items() if "lab" in k.lower() or "test" in k.lower())
        st["counts"]["radiology_orders"] = sum(v for k, v in st["orders_by_type"].items() if "radiology" in k.lower())
        st["counts"]["drug_orders"] = sum(v for k, v in st["orders_by_type"].items() if "drug" in k.lower())
    try:
        import finance
        by_username = {st["username"]: st for st in staff.values()}
        for login, (n, amount) in finance.payments_by_login(s.isoformat(), (e - dt.timedelta(days=1)).isoformat()).items():
            if login in by_username:
                by_username[login]["counts"]["payments_collected"] = n
                by_username[login]["counts"]["amount_collected"] = round(amount or 0)
    except Exception as exc:
        notes.append(f"Payments per cashier: not available ({exc})")
    try:
        lab = lab_results_by_user(s, e)
        by_username = {st["username"]: st for st in staff.values()}
        for username, n in lab.items():
            if username in by_username:
                by_username[username]["counts"]["lab_results"] = n
            else:
                notes.append(f"OpenELIS user '{username}' has {n} results but no staff account with the same username")
    except Exception as exc:
        notes.append(f"Lab results per technician: not available ({exc})")
    rows = add_role_standard([st for st in staff.values() if not role or role in (st["roles"] or "")])
    rows = [st for st in rows if any(st["counts"].values())] + [st for st in rows if not any(st["counts"].values())]
    return {"start": s.isoformat(), "end": (e - dt.timedelta(days=1)).isoformat(), "staff": rows, "notes": notes}


def lab_results_by_user(s, e):
    if not ELIS["user"]:
        raise RuntimeError("OpenELIS connection not set")
    import psycopg2
    with psycopg2.connect(connect_timeout=10, **ELIS) as pg, pg.cursor() as cur:
        cur.execute(ELIS_SQL, (s, e))
        return {u: n for u, n in cur.fetchall()}


ACTIVITY_SQL = """
(SELECT a.date_created AS at, a.event_type AS what, CAST(a.message AS CHAR(500)) AS detail, pi.identifier AS patient
   FROM audit_log a LEFT JOIN patient_identifier pi ON pi.patient_id=a.patient_id AND pi.preferred=1 AND pi.voided=0
   WHERE a.user_id=%(u)s AND a.date_created>=%(s)s AND a.date_created<%(e)s)
UNION ALL
(SELECT p.date_created, 'PATIENT_REGISTERED', '', pi.identifier FROM patient p
   LEFT JOIN patient_identifier pi ON pi.patient_id=p.patient_id AND pi.preferred=1 AND pi.voided=0
   WHERE p.creator=%(u)s AND p.date_created>=%(s)s AND p.date_created<%(e)s)
UNION ALL
(SELECT e.date_created, CONCAT('RECORD: ', et.name), '', pi.identifier FROM encounter e
   JOIN encounter_type et ON et.encounter_type_id=e.encounter_type
   LEFT JOIN patient_identifier pi ON pi.patient_id=e.patient_id AND pi.preferred=1 AND pi.voided=0
   WHERE e.creator=%(u)s AND e.voided=0 AND e.date_created>=%(s)s AND e.date_created<%(e)s)
UNION ALL
(SELECT o.date_activated, CONCAT('ORDER: ', ot.name), IFNULL(cn.name,''), pi.identifier FROM orders o
   JOIN order_type ot ON ot.order_type_id=o.order_type_id
   JOIN provider pr ON pr.provider_id=o.orderer JOIN users u ON u.person_id=pr.person_id AND u.user_id=%(u)s
   LEFT JOIN concept_name cn ON cn.concept_id=o.concept_id AND cn.locale='en' AND cn.concept_name_type='FULLY_SPECIFIED' AND cn.voided=0
   LEFT JOIN patient_identifier pi ON pi.patient_id=o.patient_id AND pi.preferred=1 AND pi.voided=0
   WHERE o.voided=0 AND o.order_action='NEW' AND o.date_activated>=%(s)s AND o.date_activated<%(e)s)
UNION ALL
(SELECT sb.start_datetime, CONCAT('SURGERY ', sa.status), IFNULL(sa.notes,''), pi.identifier FROM surgical_appointment sa
   JOIN surgical_block sb ON sb.surgical_block_id=sa.surgical_block_id
   JOIN provider pr ON pr.provider_id=sb.primary_provider_id JOIN users u ON u.person_id=pr.person_id AND u.user_id=%(u)s
   LEFT JOIN patient_identifier pi ON pi.patient_id=sa.patient_id AND pi.preferred=1 AND pi.voided=0
   WHERE sa.voided=0 AND sb.start_datetime>=%(s)s AND sb.start_datetime<%(e)s)
ORDER BY at DESC LIMIT 2000
"""


def user_activity(username, start, end):
    s, e = parse_range(start, end)
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT user_id FROM users WHERE username=%s", (username,))
        row = cur.fetchone()
        if not row:
            return None
        try:
            cur.execute(ACTIVITY_SQL, {"u": row["user_id"], "s": s, "e": e})
        except pymysql.MySQLError:  # OT module tables missing: leave surgeries out
            cur.execute(ACTIVITY_SQL.split("UNION ALL\n(SELECT sb.start_datetime")[0] + "ORDER BY at DESC LIMIT 2000",
                        {"u": row["user_id"], "s": s, "e": e})
        rows = cur.fetchall()
    for r in rows:
        r["at"] = r["at"].strftime("%Y-%m-%d %H:%M") if r["at"] else ""
    summary = staff_summary(start, end)
    me = next((st for st in summary["staff"] if st["username"] == username), None)
    return {"username": username, "start": s.isoformat(), "end": (e - dt.timedelta(days=1)).isoformat(),
            "summary": me, "events": rows, "notes": summary["notes"]}


# ---------------------------------------------------------------- PDF
def _pdf_base(title, subtitle, landscape_page=True):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from reportlab.lib.units import mm
    buf = io.BytesIO()
    size = landscape(A4) if landscape_page else A4
    doc = SimpleDocTemplate(buf, pagesize=size, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title=title)
    st = getSampleStyleSheet()
    import facility
    from pdftext import eth
    story = []
    logo = facility.logo_path()
    if logo:
        from reportlab.platypus import Image as RLImage
        from reportlab.lib.utils import ImageReader
        w, h = ImageReader(logo).getSize()
        story.append(RLImage(logo, width=18 * mm * w / max(h, 1), height=18 * mm))
    f = facility.load()
    head = eth(f.get("name") or "Hospital") + (f" · {eth(f['name_am'])}" if f.get("name_am") else "")
    story += [Paragraph(f"<font color='#0f5c63'>{head}</font> — {title}", st["Title"]),
              Paragraph(subtitle, st["Normal"]), Spacer(1, 6 * mm)]
    return buf, doc, story, st


def _table(data, widths=None):
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Table, TableStyle
    from pdftext import cells
    head = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7, leading=8.5, textColor=colors.white)
    body = ParagraphStyle("td", fontName="Helvetica", fontSize=8, leading=10)
    data = cells(data[:1], head) + cells(data[1:], body)
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f5c63")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f6")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cfd8dc")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def _footer(made_by):
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"Made {stamp} by {made_by} from the hospital database. Counts include only records that were not deleted."


PRIMARY = [("Cashier", "amount_collected"), ("Surgeon", "surgeries_main"), ("Theatre", "surgeries_team"), ("Lab", "lab_results"),
           ("Radiology", "records_entered"), ("Registration", "patients_registered"), ("Records", "patients_registered"),
           ("Doctor", "patients_seen"), ("Midwife", "patients_seen"), ("Nurse", "observations"),
           ("Pharmacist", "days_active")]


def primary_measure(role):
    return next((k for word, k in PRIMARY if word.lower() in role.lower()), "records_entered")


def chart_name(m):
    """Charts use one Latin font, so a name in Ethiopic letters is shown as the username."""
    name = m.get("name") or m["username"]
    return m["username"] if re.search(r"[\u1200-\u139F\u2D80-\u2DDF\uAB00-\uAB2F]", name) else name


def bar_chart(names, values, label, width=500, height=None):
    from reportlab.graphics.charts.barcharts import HorizontalBarChart
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    n = len(names)
    height = height or max(60, 16 * n + 30)
    d = Drawing(width, height)
    c = HorizontalBarChart()
    c.x, c.y, c.width, c.height = 150, 20, width - 190, height - 30
    c.data = [list(reversed(values))]
    c.categoryAxis.categoryNames = list(reversed([x[:28] for x in names]))  # chart text: Latin only
    c.categoryAxis.labels.fontSize = 7
    c.valueAxis.labels.fontSize = 7
    c.valueAxis.valueMin = 0
    c.bars[0].fillColor = colors.HexColor("#15803d")
    c.barLabelFormat = "%d"
    c.barLabels.fontSize = 6
    c.barLabels.nudge = 7
    d.add(c)
    d.add(String(150, height - 8, label, fontSize=8, fillColor=colors.HexColor("#0f5c63")))
    return d


def summary_pdf(data, made_by):
    from reportlab.platypus import Paragraph, Spacer, KeepTogether
    from pdftext import eth
    buf, doc, story, st = _pdf_base("Staff activity report", f"Period: {data['start']} to {data['end']}. "
                                    "Each role is compared with the median (middle value) of everyone in the same role.")
    groups = {}
    for m in data["staff"]:
        groups.setdefault(m.get("main_role") or "No role", []).append(m)
    # Overview chart: days on Bahmni for everyone who used it
    active = sorted([m for m in data["staff"] if m["counts"].get("days_active")],
                    key=lambda m: -m["counts"]["days_active"])[:40]
    if active:
        story += [bar_chart([chart_name(m) for m in active], [m["counts"]["days_active"] for m in active],
                            "Days each person worked in the system (top 40)", width=760), Spacer(1, 6)]
    for role in sorted(groups):
        members = groups[role]
        keys = [(k, l) for k, l in LABELS if any(m["counts"].get(k) for m in members)] or LABELS[:1]
        head = ["Staff member"] + [l for _, l in keys]
        rows = [head]
        for m in sorted(members, key=lambda m: -m["counts"].get(primary_measure(role), 0)):
            rows.append([Paragraph(f"{eth(m['name'] or '')} <font size=7 color='#607d8b'>({eth(m['username'])})</font>", st["Normal"])] +
                        [str(m["counts"].get(k, 0)) for k, _ in keys])
        med = members[0].get("role_median", {})
        rows.append([Paragraph("<b>Role median (standard)</b>", st["Normal"])] + [f"{med.get(k, 0):g}" for k, _ in keys])
        width_each = max(46, min(70, int(560 / max(len(keys), 1))))
        block = [Paragraph(f"{role.replace('Shone ', '')} — {len(members)} staff", st["Heading3"]),
                 _table(rows, [170] + [width_each] * len(keys))]
        pk = primary_measure(role)
        withv = [m for m in members if m["counts"].get(pk)]
        if len(withv) > 1:
            withv.sort(key=lambda m: -m["counts"][pk])
            block += [Spacer(1, 4), bar_chart([chart_name(m) for m in withv[:25]],
                                              [m["counts"][pk] for m in withv[:25]],
                                              dict(LABELS).get(pk, pk) + " by person", width=560)]
        story += [KeepTogether(block[:2]), *block[2:], Spacer(1, 8)]
    for note in data["notes"]:
        story += [Spacer(1, 4), Paragraph(f"<font size=7 color='#b45309'>Note: {note}</font>", st["Normal"])]
    story += [Spacer(1, 8), Paragraph(f"<font size=7 color='#607d8b'>{_footer(made_by)} "
                                      "A count far below the role median is a question to ask, not a judgement: "
                                      "check shifts, leave and which department the person works in.</font>", st["Normal"])]
    doc.build(story)
    return buf.getvalue()


def activity_pdf(data, made_by):
    from reportlab.platypus import Paragraph, Spacer
    from pdftext import eth
    s = data["summary"] or {"name": "", "roles": "", "counts": {}, "records_by_type": {}, "orders_by_type": {}}
    buf, doc, story, st = _pdf_base(f"Activity of {eth(s.get('name') or data['username'])}",
                                    f"User: {eth(data['username'])} · Roles: {eth(s.get('roles') or '-')} · "
                                    f"Period: {data['start']} to {data['end']}", landscape_page=False)
    med = s.get("role_median", {})
    story.append(_table([["Measure", "Count", f"Median for {(s.get('main_role') or '').replace('Shone ', '')}"]] +
                        [[label, str(s["counts"].get(k, 0)), f"{med.get(k, 0):g}"] for k, label in LABELS], [220, 70, 140]))
    days = {}
    for ev in data["events"]:
        if ev["at"]:
            days[ev["at"][:10]] = days.get(ev["at"][:10], 0) + 1
    if days:
        from reportlab.graphics.charts.barcharts import VerticalBarChart
        from reportlab.graphics.shapes import Drawing, String
        from reportlab.lib import colors
        keys = sorted(days)[-31:]
        d = Drawing(500, 150)
        c = VerticalBarChart()
        c.x, c.y, c.width, c.height = 30, 30, 450, 100
        c.data = [[days[k] for k in keys]]
        c.categoryAxis.categoryNames = [k[5:] for k in keys]
        c.categoryAxis.labels.fontSize = 5
        c.categoryAxis.labels.angle = 60
        c.categoryAxis.labels.dy = -8
        c.valueAxis.labels.fontSize = 6
        c.valueAxis.valueMin = 0
        c.bars[0].fillColor = colors.HexColor("#0f5c63")
        d.add(c)
        d.add(String(30, 140, "Actions per day (last 31 active days)", fontSize=8, fillColor=colors.HexColor("#0f5c63")))
        story += [Spacer(1, 6), d]
    for title, key in (("Records by type", "records_by_type"), ("Orders by type", "orders_by_type")):
        if s.get(key):
            story += [Spacer(1, 8), Paragraph(title, st["Heading3"]),
                      _table([["Type", "Count"]] + [[k, str(v)] for k, v in sorted(s[key].items())], [260, 80])]
    story += [Spacer(1, 8), Paragraph(f"Activity log ({len(data['events'])} entries, newest first)", st["Heading3"])]
    rows = [["When", "What", "Patient ID", "Detail"]]
    for ev in data["events"]:
        rows.append([ev["at"], ev["what"] or "", ev["patient"] or "", (ev["detail"] or "")[:160]])
    story.append(_table(rows, [80, 150, 70, 210]))
    for note in data["notes"]:
        story += [Spacer(1, 4), Paragraph(f"<font size=7 color='#b45309'>Note: {note}</font>", st["Normal"])]
    story += [Spacer(1, 8), Paragraph(f"<font size=7 color='#607d8b'>{_footer(made_by)}</font>", st["Normal"])]
    doc.build(story)
    return buf.getvalue()
