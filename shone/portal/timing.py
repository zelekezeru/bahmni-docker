"""How long patients take: each department, the whole visit, and what is running late.

Department times come from the queue (arrived, called, done). The visit runs from the
first reception ticket to "Discharge"; when nobody pressed it, the OpenMRS visit's own
start and stop are used if the visit was closed. Targets are set by the hospital.
"""
import datetime as dt
import time

import desk
import reports

VISIT = "Whole visit"
# starting values only: the hospital should set its own
DEFAULT_TARGETS = {"Card office": (15, 5), "Triage": (15, 10), "OPD 1": (45, 20), "OPD 2": (45, 20),
                   "OPD 3": (45, 20), "Emergency": (5, 45), "Laboratory": (30, 60), "Radiology": (30, 30),
                   "Pharmacy": (20, 10), "Cashier": (15, 5), VISIT: (0, 240)}
REASONS = ["Many patients waiting", "Doctor or staff not available", "Waiting for lab result",
           "Waiting for imaging", "Waiting for payment", "Machine or reagent problem",
           "Network or power problem", "Complex case", "Patient stepped out"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS targets(station TEXT PRIMARY KEY, wait_min INTEGER, serve_min INTEGER);
CREATE TABLE IF NOT EXISTS delays(ticket INTEGER, reason TEXT, user TEXT, at REAL);
"""


def targets(conn):
    out = dict(DEFAULT_TARGETS)
    for r in conn.execute("SELECT station,wait_min,serve_min FROM targets"):
        out[r[0]] = (r[1], r[2])
    return out


def set_target(conn, station, wait, serve):
    if station not in DEFAULT_TARGETS:
        raise ValueError("Unknown department.")
    wait, serve = int(wait), int(serve)
    if not (0 <= wait <= 10000 and 0 <= serve <= 10000):
        raise ValueError("Minutes must be between 0 and 10000.")
    conn.execute("INSERT OR REPLACE INTO targets VALUES(?,?,?)", (station, wait, serve))
    conn.commit()


def add_reason(conn, ticket, reason, user):
    reason = " ".join(str(reason or "").split())[:120]
    if not reason or not conn.execute("SELECT 1 FROM queue WHERE id=?", (ticket,)).fetchone():
        raise ValueError("Choose a reason.")
    conn.execute("INSERT INTO delays VALUES(?,?,?,?)", (ticket, reason, user, time.time()))
    conn.commit()


def minutes(a, b):
    return max(0, round((b - a) / 60))


def late(conn, now=None):
    """Everyone who has been waiting, or being served, or in the hospital, longer than the target."""
    now = now or time.time()
    goal = targets(conn)
    reasons = {r[0]: r[1] for r in conn.execute("SELECT ticket,reason FROM delays ORDER BY at")}
    out = []
    for r in conn.execute("SELECT * FROM queue WHERE day=? AND status IN ('waiting','called')", (desk.today(),)).fetchall():
        called = r["status"] == "called"
        spent = minutes(r["called_at"] if called else r["created_at"], now)
        limit = goal[r["station"]][1 if called else 0]
        first = conn.execute("SELECT MIN(created_at) FROM queue WHERE day=? AND identifier=? AND status<>'cancelled'",
                             (r["day"], r["identifier"])).fetchone()[0] if r["identifier"] else r["created_at"]
        total = minutes(first, now)
        stage_late, visit_late = limit and spent > limit, goal[VISIT][1] and total > goal[VISIT][1]
        if stage_late or visit_late:
            out.append({"id": r["id"], "number": r["number"], "name": r["name"], "station": r["station"],
                        "state": r["status"], "minutes": spent, "limit": limit, "total": total,
                        "visit_late": bool(visit_late), "stage_late": bool(stage_late), "reason": reasons.get(r["id"], "")})
    return sorted(out, key=lambda x: x["limit"] - x["minutes"])


def estimate(conn, station, ahead):
    """About how long until this patient is seen: people ahead x the usual service time."""
    row = conn.execute("SELECT AVG(done_at-called_at) FROM queue WHERE station=? AND status='done' "
                       "AND called_at IS NOT NULL AND done_at>?", (station, time.time() - 30 * 86400)).fetchone()
    usual = row[0] / 60 if row and row[0] else targets(conn)[station][1]
    return round(ahead * usual)


# ------------------------------------------------------------ reports
def date_range(start, end):
    today = dt.date.fromisoformat(desk.today())
    e = dt.date.fromisoformat(end) if end else today
    s = dt.date.fromisoformat(start) if start else e - dt.timedelta(days=29)
    if s > e or (e - s).days > 400:
        raise ValueError("Choose up to about a year, start before end.")
    return s, e


VISIT_SQL = """
SELECT pi.identifier, DATE(v.date_started) AS day, vt.name AS kind, v.date_started AS started,
       TIMESTAMPDIFF(MINUTE, v.date_started, v.date_stopped) AS mins,
       (SELECT GROUP_CONCAT(DISTINCT COALESCE(vn.name, o.value_text) SEPARATOR '; ')
          FROM encounter en
          JOIN obs o ON o.encounter_id=en.encounter_id AND o.voided=0
          JOIN concept_name qn ON qn.concept_id=o.concept_id AND qn.voided=0 AND qn.locale='en'
               AND qn.concept_name_type='FULLY_SPECIFIED' AND qn.name IN ('Coded Diagnosis','Non-coded Diagnosis')
          LEFT JOIN concept_name vn ON vn.concept_id=o.value_coded AND vn.voided=0 AND vn.locale='en'
               AND vn.concept_name_type='FULLY_SPECIFIED'
         WHERE en.visit_id=v.visit_id AND en.voided=0) AS diagnosis
FROM visit v
JOIN visit_type vt ON vt.visit_type_id=v.visit_type_id
JOIN patient_identifier pi ON pi.patient_id=v.patient_id AND pi.voided=0 AND pi.preferred=1
WHERE v.voided=0 AND v.date_started>=%s AND v.date_started<%s"""


def record_visits(start, end):
    conn = reports.conn()
    try:
        with conn.cursor() as cur:
            cur.execute(VISIT_SQL, (start, end + dt.timedelta(days=1)))
            return cur.fetchall()
    finally:
        conn.close()


def _mean(values):
    return round(sum(values) / len(values)) if values else None


def _median(values):
    v = sorted(values)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else round((v[m - 1] + v[m]) / 2)


def report(conn, start, end, records=None):
    """General, department, case and per-patient figures for the dates given."""
    goal = targets(conn)
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM queue WHERE day>=? AND day<=? AND status<>'cancelled' ORDER BY created_at",
        (start.isoformat(), end.isoformat()))]
    why = {}
    for r in conn.execute("SELECT ticket,reason FROM delays ORDER BY at"):
        why[r[0]] = r[1]

    visits = {}  # one per patient per day
    for r in rows:
        key = (r["identifier"] or f"ticket{r['id']}", r["day"])
        v = visits.setdefault(key, {"identifier": r["identifier"], "name": r["name"], "day": r["day"], "steps": [],
                                    "first": r["created_at"], "discharged": None, "case": "", "kind": "", "minutes": None})
        wait = minutes(r["created_at"], r["called_at"]) if r["called_at"] else None
        serve = minutes(r["called_at"], r["done_at"]) if r["called_at"] and r["done_at"] else None
        total = minutes(r["created_at"], r["done_at"]) if r["done_at"] else None
        over = (wait is not None and goal[r["station"]][0] and wait > goal[r["station"]][0]) or \
               (serve is not None and goal[r["station"]][1] and serve > goal[r["station"]][1])
        v["steps"].append({"station": r["station"], "arrived": _clock(r["created_at"]), "wait": wait, "serve": serve,
                           "total": total, "late": bool(over), "reason": why.get(r["id"], ""), "open": not r["done_at"]})
        if r["discharged_at"]:
            v["discharged"] = r["discharged_at"]

    seen = {}
    for rec in records or []:
        seen.setdefault((rec["identifier"], str(rec["day"])), rec)
    for key, rec in seen.items():
        v = visits.get(key)
        if v is None:  # a visit recorded in the system without passing through the queue
            v = visits[key] = {"identifier": rec["identifier"], "name": "", "day": key[1], "steps": [],
                               "first": None, "discharged": None, "case": "", "kind": "", "minutes": None}
        v["case"], v["kind"], v["record_minutes"] = rec.get("diagnosis") or "", rec.get("kind") or "", rec.get("mins")

    for v in visits.values():
        recorded = v.pop("record_minutes", None)
        first = v.pop("first")
        end_at = v.pop("discharged")
        if first and end_at:
            v["minutes"], v["ended"] = minutes(first, end_at), "discharged"
        elif recorded is not None:
            v["minutes"], v["ended"] = int(recorded), "visit closed"
        else:
            v["ended"] = ""
        v["case"] = v["case"] or "No diagnosis recorded"
        v["late"] = bool(v["minutes"] is not None and goal[VISIT][1] and v["minutes"] > goal[VISIT][1])

    departments = []
    for station in desk.STATIONS:
        steps = [s for v in visits.values() for s in v["steps"] if s["station"] == station]
        if not steps:
            continue
        reasons = {}
        for s in steps:
            if s["reason"]:
                reasons[s["reason"]] = reasons.get(s["reason"], 0) + 1
        wait = _mean([s["wait"] for s in steps if s["wait"] is not None])
        serve = _mean([s["serve"] for s in steps if s["serve"] is not None])
        departments.append({
            "department": station, "patients": len(steps), "avg_wait": wait, "avg_serve": serve,
            "avg_total": _mean([s["total"] for s in steps if s["total"] is not None]),
            "target": f"{goal[station][0]} + {goal[station][1]}",
            "late_percent": round(100 * sum(s["late"] for s in steps) / len(steps)),
            "mostly": "" if wait is None or serve is None else ("waiting in line" if wait >= serve else "the service itself"),
            "reasons": "; ".join(f"{k} ({n})" for k, n in sorted(reasons.items(), key=lambda x: -x[1])[:3])})
    departments.sort(key=lambda d: -(d["avg_total"] or 0))

    cases = {}
    for v in visits.values():
        if v["minutes"] is not None:
            cases.setdefault(v["case"], []).append(v["minutes"])
    case_rows = sorted(({"case": k, "visits": len(x), "average": _mean(x), "median": _median(x), "longest": max(x)}
                        for k, x in cases.items()), key=lambda c: -c["average"])
    for v in visits.values():
        same = cases.get(v["case"], [])
        # with five or more of the same case, point out the unusually long ones
        v["longer_than_usual"] = bool(len(same) >= 5 and v["minutes"] is not None and v["minutes"] > 1.5 * _mean(same))

    timed = [v["minutes"] for v in visits.values() if v["minutes"] is not None]
    general = {"visits": len(visits), "timed": len(timed), "average": _mean(timed), "median": _median(timed),
               "longest": max(timed) if timed else None, "over_target": sum(v["late"] for v in visits.values()),
               "slowest": departments[0]["department"] if departments else ""}
    patients = sorted(visits.values(), key=lambda v: (v["day"], v["minutes"] or 0), reverse=True)
    return {"from": start, "to": end, "general": general, "departments": departments, "cases": case_rows,
            "patients": patients}


def _clock(stamp):
    return (dt.datetime.fromtimestamp(stamp, dt.timezone.utc) + dt.timedelta(hours=3)).strftime("%H:%M")


def to_csv(data, kind):
    import csv
    import io
    out = io.StringIO()
    w = csv.writer(out)

    def safe(v):  # stop a spreadsheet running typed text as a formula
        v = "" if v is None else str(v)
        return "'" + v if v and v[0] in "=+-@\t\r" else v
    if kind == "patients":
        w.writerow(["Day", "Patient ID", "Name", "Case", "Visit minutes", "Department", "Arrived", "Wait",
                    "Service", "In department", "Delay reason"])
        for v in data["patients"]:
            for s in v["steps"] or [{}]:
                w.writerow([safe(x) for x in (v["day"], v["identifier"], v["name"], v["case"], v["minutes"], s.get("station"),
                                              s.get("arrived"), s.get("wait"), s.get("serve"), s.get("total"), s.get("reason"))])
    else:
        rows = data["cases"] if kind == "cases" else data["departments"] if kind == "departments" else [data["general"]]
        if rows:
            w.writerow(rows[0].keys())
            for r in rows:
                w.writerow([safe(x) for x in r.values()])
    return "\ufeff" + out.getvalue()
