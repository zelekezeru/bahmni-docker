"""Patient medical record as a downloadable PDF.

Built from the OpenMRS database (read-only account): demographics, contact
details, every visit with its records (encounters), diagnoses, observations,
orders, prescriptions and lab results. Each download is logged in the portal
history with who downloaded which patient.
"""
import datetime as dt
import io
import re

import pymysql

from reports import conn

NAME = """LEFT JOIN concept_name {a} ON {a}.concept_id={col} AND {a}.locale='en' AND {a}.locale_preferred=1 AND {a}.voided=0"""


def patient_record(patient_uuid):
    with conn() as c, c.cursor() as cur:
        cur.execute("""SELECT p.person_id, p.gender, p.birthdate, p.dead, p.death_date, p.uuid,
                TRIM(CONCAT_WS(' ', pn.given_name, pn.middle_name, pn.family_name)) AS name,
                (SELECT identifier FROM patient_identifier WHERE patient_id=p.person_id AND voided=0 ORDER BY preferred DESC LIMIT 1) AS identifier,
                pa.city_village, pa.county_district, pa.state_province, pa.address1, pa.address2
            FROM person p JOIN patient pt ON pt.patient_id=p.person_id AND pt.voided=0
            LEFT JOIN person_name pn ON pn.person_id=p.person_id AND pn.preferred=1 AND pn.voided=0
            LEFT JOIN person_address pa ON pa.person_id=p.person_id AND pa.preferred=1 AND pa.voided=0
            WHERE p.uuid=%s AND p.voided=0""", (patient_uuid,))
        person = cur.fetchone()
        if not person:
            return None
        pid = person["person_id"]
        cur.execute("""SELECT pat.name, pa.value FROM person_attribute pa
            JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id
            WHERE pa.person_id=%s AND pa.voided=0""", (pid,))
        attrs = {r["name"]: r["value"] for r in cur.fetchall()}
        cur.execute("""SELECT v.visit_id, v.date_started, v.date_stopped, vt.name AS visit_type, l.name AS location
            FROM visit v JOIN visit_type vt ON vt.visit_type_id=v.visit_type_id LEFT JOIN location l ON l.location_id=v.location_id
            WHERE v.patient_id=%s AND v.voided=0 ORDER BY v.date_started DESC""", (pid,))
        visits = cur.fetchall()
        cur.execute(f"""SELECT e.encounter_id, e.visit_id, e.encounter_datetime, et.name AS type, l.name AS location,
                GROUP_CONCAT(DISTINCT TRIM(CONCAT_WS(' ', ppn.given_name, ppn.family_name)) SEPARATOR ', ') AS providers
            FROM encounter e JOIN encounter_type et ON et.encounter_type_id=e.encounter_type
            LEFT JOIN location l ON l.location_id=e.location_id
            LEFT JOIN encounter_provider ep ON ep.encounter_id=e.encounter_id AND ep.voided=0
            LEFT JOIN provider pr ON pr.provider_id=ep.provider_id
            LEFT JOIN person_name ppn ON ppn.person_id=pr.person_id AND ppn.preferred=1 AND ppn.voided=0
            WHERE e.patient_id=%s AND e.voided=0 GROUP BY e.encounter_id ORDER BY e.encounter_datetime DESC""", (pid,))
        encounters = cur.fetchall()
        cur.execute(f"""SELECT o.encounter_id, o.obs_group_id, o.obs_id, o.obs_datetime, q.name AS question,
                COALESCE(o.value_text, a.name, CAST(o.value_numeric AS CHAR), DATE_FORMAT(o.value_datetime,'%%Y-%%m-%%d %%H:%%i')) AS answer,
                cn.units, o.comments
            FROM obs o {NAME.format(a='q', col='o.concept_id')} {NAME.format(a='a', col='o.value_coded')}
            LEFT JOIN concept_numeric cn ON cn.concept_id=o.concept_id
            WHERE o.person_id=%s AND o.voided=0 ORDER BY o.obs_datetime DESC, o.obs_id""", (pid,))
        obs = cur.fetchall()
        cur.execute(f"""SELECT o.encounter_id, o.date_activated, ot.name AS type, c.name AS what, o.order_action, o.urgency,
                o.date_stopped, o.instructions, d.name AS drug, dord.dose, du.name AS dose_units, fq.name AS frequency,
                dord.duration, dd.name AS duration_units, dord.dosing_instructions
            FROM orders o JOIN order_type ot ON ot.order_type_id=o.order_type_id {NAME.format(a='c', col='o.concept_id')}
            LEFT JOIN drug_order dord ON dord.order_id=o.order_id LEFT JOIN drug d ON d.drug_id=dord.drug_inventory_id
            {NAME.format(a='du', col='dord.dose_units')} {NAME.format(a='dd', col='dord.duration_units')}
            LEFT JOIN order_frequency of2 ON of2.order_frequency_id=dord.frequency {NAME.format(a='fq', col='of2.concept_id')}
            WHERE o.patient_id=%s AND o.voided=0 AND o.order_action <> 'DISCONTINUE' ORDER BY o.date_activated DESC""", (pid,))
        orders = cur.fetchall()
    return {"person": person, "attrs": attrs, "visits": visits, "encounters": encounters, "obs": obs, "orders": orders}


def age(birthdate):
    if not birthdate:
        return ""
    today = dt.date.today()
    return str(today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day)))


def num(v):
    return "" if v is None else f"{v:g}" if isinstance(v, float) else str(v)


def fmt(v):
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, dt.date):
        return v.isoformat()
    return "" if v is None else str(v)


def history_pdf(rec, made_by):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether
    from pdftext import eth as x, cells

    p, a = rec["person"], rec["attrs"]
    buf = io.BytesIO()
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#607d8b"))
        canvas.drawString(14 * mm, 8 * mm, f"CONFIDENTIAL medical record · {p['identifier']} · downloaded {stamp} by {made_by}")
        canvas.drawRightString(A4[0] - 14 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"Medical record {p['identifier']}")
    st = getSampleStyleSheet()
    small = ParagraphStyle("s", parent=st["Normal"], fontSize=8, leading=10)
    h = ParagraphStyle("h", parent=st["Heading3"], textColor=colors.HexColor("#0f5c63"), spaceBefore=8)

    def table(rows, widths):
        rows = cells(rows, small)
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f0f1")), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cfd8dc")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    import facility
    f = facility.load()
    story = []
    if facility.logo_path():
        from reportlab.platypus import Image as RLImage
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(facility.logo_path()).getSize()
        story.append(RLImage(facility.logo_path(), width=16 * mm * iw / max(ih, 1), height=16 * mm))
    head = x(f.get("name") or "Hospital") + (f" · {x(f['name_am'])}" if f.get("name_am") else "")
    story.append(Paragraph(f"<font color='#0f5c63'>{head}</font> — Patient medical record", st["Title"]))
    address = ", ".join(filter(None, [p.get("address1"), p.get("city_village"), p.get("county_district"), p.get("state_province")]))
    demo = [["Name", p["name"] or "", "Patient ID", p["identifier"] or ""],
            ["Sex", p["gender"] or "", "Age / born", f"{age(p['birthdate'])} / {fmt(p['birthdate'])}"],
            ["Phone", a.get("phoneNumber", "") or "", "Second phone", a.get("alternatePhoneNumber", "") or ""],
            ["National ID", a.get("nationalId", "") or "", "Address", address]]
    if p["dead"]:
        demo.append(["Died", fmt(p["death_date"]), "", ""])
    t = Table(cells(demo, ParagraphStyle("d", parent=st["Normal"], fontSize=9)), colWidths=[28 * mm, 62 * mm, 28 * mm, 64 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#607d8b")),
                           ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#607d8b")),
                           ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#0f5c63"))]))
    story += [t, Spacer(1, 4)]

    diagnoses = [o for o in rec["obs"] if (o["question"] or "").lower() in ("coded diagnosis", "non-coded diagnosis")]
    if diagnoses:
        story.append(Paragraph("Diagnoses", h))
        story.append(table([["Date", "Diagnosis"]] + [[fmt(o["obs_datetime"]), Paragraph(x(o["answer"] or ""), small)]
                                                       for o in diagnoses], [32 * mm, 150 * mm]))
    drugs = [o for o in rec["orders"] if o["drug"] or "drug" in (o["type"] or "").lower()]
    if drugs:
        story.append(Paragraph("Medicines prescribed", h))
        story.append(table([["Date", "Medicine", "Dose · how often · how long", "Stopped"]] + [[
            fmt(o["date_activated"])[:10], Paragraph(x(o["drug"] or o["what"] or ""), small),
            Paragraph(x(" · ".join(filter(None, [f"{num(o['dose'])} {o['dose_units'] or ''}".strip(), o["frequency"] or "",
                                                  f"{o['duration'] or ''} {o['duration_units'] or ''}".strip()]))), small),
            fmt(o["date_stopped"])[:10]] for o in drugs], [24 * mm, 60 * mm, 72 * mm, 24 * mm]))
    tests = [o for o in rec["orders"] if o not in drugs]
    if tests:
        story.append(Paragraph("Tests and other orders", h))
        story.append(table([["Date", "Type", "Order", "Urgency"]] + [[fmt(o["date_activated"])[:10], o["type"] or "",
                            Paragraph(x(o["what"] or ""), small), o["urgency"] or ""] for o in tests], [24 * mm, 36 * mm, 98 * mm, 22 * mm]))

    obs_by_enc = {}
    for o in rec["obs"]:
        obs_by_enc.setdefault(o["encounter_id"], []).append(o)
    enc_by_visit = {}
    for e in rec["encounters"]:
        enc_by_visit.setdefault(e["visit_id"], []).append(e)
    story.append(Paragraph(f"Visits ({len(rec['visits'])})", h))
    for v in rec["visits"]:
        block = [Paragraph(f"<b>{fmt(v['date_started'])[:10]}</b> · {x(v['visit_type'] or '')} · {x(v['location'] or '')}"
                           f"{' · closed ' + fmt(v['date_stopped'])[:10] if v['date_stopped'] else ' · open'}", st["Normal"])]
        for e in enc_by_visit.get(v["visit_id"], []):
            rows = [[Paragraph(f"<b>{x(e['type'])}</b> {fmt(e['encounter_datetime'])} · {x(e['location'] or '')} · "
                               f"{x(e['providers'] or '')}", small), ""]]
            for o in obs_by_enc.get(e["encounter_id"], []):
                if o["answer"] is None and not o["comments"]:
                    continue  # a group heading; its members follow
                ans = o["answer"]
                try:
                    ans = f"{float(ans):g}" if ans is not None and re.fullmatch(r"-?\d+(\.\d+)?", str(ans)) else ans
                except ValueError:
                    pass
                val = f"{ans or ''} {o['units'] or ''}".strip() + (f" ({o['comments']})" if o["comments"] else "")
                rows.append([Paragraph(x(o["question"] or ""), small), Paragraph(x(val), small)])
            t = Table(rows, colWidths=[70 * mm, 110 * mm])
            t.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#f1f5f6")),
                                   ("LINEBELOW", (0, -1), (-1, -1), 0.25, colors.HexColor("#cfd8dc")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
            block.append(t)
        story += [KeepTogether(block[:2]), *block[2:], Spacer(1, 6)]
    story.append(Paragraph("<font size=7 color='#607d8b'>Printed from the hospital record system. Check with the treating clinician before acting on it. "
                           "This record is confidential: share it only with the patient or with people the patient allows.</font>", st["Normal"]))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
