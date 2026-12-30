"""Recycle bin: everything that was deleted, who deleted it, when, why and from which device.

Bahmni never erases a deleted record: OpenMRS marks it "voided" with the user, the
time and the reason. This module lists those marks, puts records back through
OpenMRS, and (super admin only) removes them for good. Staff accounts deleted on
the Users page are kept the same way.

The device (network address, hardware address, browser) is not known to OpenMRS.
The proxy logs every change request and the server logs which hardware address
holds which network address; the two logs are matched here.
"""
import bisect
import calendar
import os
import time
from urllib.parse import unquote

import pymysql

LOG_DIR = os.environ.get("DEVICE_LOG_DIR", "/devices")

PERSON = """LEFT JOIN person_name pn ON pn.person_name_id =
  (SELECT MIN(person_name_id) FROM person_name x WHERE x.person_id = {pid})"""
NAME = "CONCAT_WS(' ', pn.given_name, pn.middle_name, pn.family_name)"

# kind: (table, id column, person id, description, extra joins, extra condition, OpenMRS REST resource or None)
KINDS = {
    "patient": ("patient", "patient_id", "t.patient_id", "'Patient file'", "", "", "patient"),
    "visit": ("visit", "visit_id", "t.patient_id", "d.name",
              "LEFT JOIN visit_type d ON d.visit_type_id = t.visit_type_id JOIN patient p ON p.patient_id = t.patient_id",
              "AND p.voided = 0", "visit"),
    "encounter": ("encounter", "encounter_id", "t.patient_id", "d.name",
                  "LEFT JOIN encounter_type d ON d.encounter_type_id = t.encounter_type JOIN patient p ON p.patient_id = t.patient_id "
                  "LEFT JOIN visit v ON v.visit_id = t.visit_id",
                  "AND p.voided = 0 AND COALESCE(v.voided, 0) = 0", "encounter"),
    # An edited observation is also marked voided, with a newer row pointing back at it: that is history, not a deletion.
    "obs": ("obs", "obs_id", "t.person_id", "d.name",
            "LEFT JOIN concept_name d ON d.concept_id = t.concept_id AND d.locale = 'en' AND d.concept_name_type = 'FULLY_SPECIFIED' "
            "AND d.voided = 0 LEFT JOIN encounter e ON e.encounter_id = t.encounter_id LEFT JOIN obs g ON g.obs_id = t.obs_group_id",
            "AND COALESCE(e.voided, 0) = 0 AND COALESCE(g.voided, 0) = 0 "
            "AND NOT EXISTS (SELECT 1 FROM obs n WHERE n.previous_version = t.obs_id)", "obs"),
    "order": ("orders", "order_id", "t.patient_id", "d.name",
              "LEFT JOIN concept_name d ON d.concept_id = t.concept_id AND d.locale = 'en' AND d.concept_name_type = 'FULLY_SPECIFIED' AND d.voided = 0",
              "", "order"),
    "program": ("patient_program", "patient_program_id", "t.patient_id", "d.name",
                "LEFT JOIN program d ON d.program_id = t.program_id", "", "programenrollment"),
    "allergy": ("allergy", "allergy_id", "t.patient_id", "'Allergy'", "", "", None),
    "condition": ("conditions", "condition_id", "t.patient_id", "t.condition_non_coded", "", "", None),
    "appointment": ("patient_appointment", "patient_appointment_id", "t.patient_id", "t.appointment_number", "", "", None),
}


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def sql(kind):
    table, key, pid, what, joins, cond, _ = KINDS[kind]
    voided_col, when, why, by = "t.voided", "t.date_voided", "t.void_reason", "t.voided_by"
    return f"""SELECT t.uuid, {what}, {NAME},
      (SELECT identifier FROM patient_identifier i WHERE i.patient_id = {pid} ORDER BY preferred DESC, patient_identifier_id LIMIT 1),
      u.username, u.system_id, UNIX_TIMESTAMP({when}), {why}
      FROM {table} t {joins} {PERSON.format(pid=pid)} LEFT JOIN users u ON u.user_id = {by}
      WHERE {voided_col} = 1 AND {when} IS NOT NULL {cond} ORDER BY {when} DESC LIMIT %s"""


def records(connect, limit=300):
    """Deleted records from the Bahmni database, newest first. Unknown tables are skipped."""
    out, skipped = [], []
    with connect() as c, c.cursor(pymysql.cursors.Cursor) as cur:
        for kind in KINDS:
            try:
                cur.execute(sql(kind), (limit,))
            except Exception:  # a module this hospital does not run
                skipped.append(kind)
                continue
            for uuid, what, patient, ident, user, system_id, ts, why in cur.fetchall():
                out.append({"kind": kind, "uuid": uuid, "what": what or "", "patient": patient or "", "number": ident or "",
                            "by": user or system_id or "", "ts": float(ts or 0), "reason": why or "",
                            "restorable": KINDS[kind][6] is not None})
    out.sort(key=lambda r: -r["ts"])
    return out[:limit], skipped


# ---------------------------------------------------------------- devices
def _lines(name):
    try:
        with open(os.path.join(LOG_DIR, name), encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines()
    except OSError:
        return []


class Devices:
    def __init__(self):
        self.writes = []  # (ts, ip, method, uri, browser, email, reason)
        for line in _lines("writes.log"):
            p = line.split("|")
            if len(p) < 8 or not p[0].isdigit():
                continue
            outside = p[6] if p[6] not in ("-", "") else ""
            self.writes.append((int(p[0]), outside or p[1], p[2], p[3], p[4],
                                p[5] if p[5] != "-" else "", unquote(p[7]) if p[7] != "-" else ""))
        self.writes.sort()
        self.times = [w[0] for w in self.writes]
        self.macs = {}
        for line in _lines("neighbours.log"):
            p = line.split()
            if len(p) == 3 and p[0].isdigit():
                self.macs.setdefault(p[1], []).append((int(p[0]), p[2]))

    def mac(self, ip, ts):
        seen = [m for t, m in self.macs.get(ip, []) if t <= ts + 120]
        return seen[-1] if seen else ""

    def describe(self, w):
        return {"ip": w[1], "mac": self.mac(w[1], w[0]), "browser": w[4][:160], "email": w[5], "typed_reason": w[6]}

    def find(self, ts, uuid):
        """The change request that caused a deletion at time ts."""
        lo, hi = bisect.bisect_left(self.times, ts - 120), bisect.bisect_right(self.times, ts + 120)
        near = self.writes[lo:hi]
        named = [w for w in near if uuid and uuid in w[3]]
        if not named:  # deleted as part of saving a form: take requests in the same few seconds, if one device sent them
            named = [w for w in near if abs(w[0] - ts) <= 3]
            if len({w[1] for w in named}) != 1:
                return {}
        return self.describe(min(named, key=lambda w: abs(w[0] - ts)))


# ------------------------------------------------------- restore and erase
def restore(om, kind, uuid):
    resource = KINDS.get(kind, (None,) * 7)[6]
    if not resource:
        raise Refused("This kind of record cannot be put back from the portal.")
    om.call("POST", f"{resource}/{uuid}", json={"deleted": "false"})


def erase(om, connect, kind, uuid):
    """Remove for good. Only something that is already in the recycle bin."""
    info = KINDS.get(kind)
    if not info or not info[6]:
        raise Refused("This kind of record cannot be erased from the portal.")
    with connect() as c, c.cursor() as cur:
        cur.execute(f"SELECT 1 FROM {info[0]} WHERE uuid = %s AND voided = 1", (uuid,))
        if not cur.fetchone():
            raise Refused("Only a record that is in the recycle bin can be erased.", 409)
    om.call("DELETE", f"{info[6]}/{uuid}", params={"purge": "true"})


def client(headers, remote):
    """The device making this portal request."""
    ip = headers.get("Cf-Connecting-Ip") or (headers.get("X-Forwarded-For") or remote or "").split(",")[0].strip()
    d = Devices()
    return {"ip": ip, "mac": d.mac(ip, calendar.timegm(time.gmtime())), "browser": headers.get("User-Agent", "")[:160],
            "email": headers.get("Cf-Access-Authenticated-User-Email", "")}
