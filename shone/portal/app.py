"""Shone Portal: language dictionary, staff profile and patient contact details.

Runs as one small container next to Bahmni. The proxy sends
/openmrs/shone-portal/... here, so the browser's OpenMRS session cookie
comes with every request. Each request is checked against OpenMRS
(/ws/rest/v1/session) before anything is read or changed.

Every change is written to the history table with who, when, old and new.
"""
import csv
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
from functools import wraps

import requests
from flask import Flask, Response, g, jsonify, request, send_from_directory

OPENMRS = os.environ.get("OPENMRS_URL", "http://openmrs:8080/openmrs")
BAHMNI_WEB = os.environ.get("BAHMNI_WEB_URL", "http://bahmni-web:8091")
CONFIG = os.environ.get("CONFIG_DIR", "/config")
DB_PATH = os.environ.get("DB_PATH", "/data/shone_portal.db")
SERVICE_USER = os.environ.get("PORTAL_SERVICE_USER", "")
SERVICE_PASS = os.environ.get("PORTAL_SERVICE_PASSWORD", "")
ADMIN_PRIVILEGE = "Shone Dictionary Admin"
ADMIN_ROLES = {"System Developer"}
PATIENT_EDIT_PRIVILEGE = "app:registration"
PATIENT_EDIT_ROLES = set(filter(None, os.environ.get(
    "PATIENT_DETAIL_EDIT_ROLES", "Shone OPD Doctor,Shone Emergency Doctor").split(",")))

MODULES = ["admin", "adt", "appointments", "clinical", "document-upload", "home",
           "ipd", "orders", "ot", "registration", "reports", "shone-guide"]
# Languages Bahmni web ships itself. For these, a custom file only needs the
# words we change; for any other language the file must hold every word.
BAHMNI_SHIPPED = {"en", "ar", "de", "el", "es", "fr", "hi", "hr", "it", "km", "ko",
                  "lo", "pt", "pt_BR", "ru", "te", "vi", "zh"}
SEED_LANGUAGES = [
    ("am", "Amharic", "አማርኛ"), ("om", "Afaan Oromo", "Afaan Oromoo"),
    ("ti", "Tigrinya", "ትግርኛ"), ("so", "Somali", "Af-Soomaali"),
    ("aa", "Afar", "Qafar af"), ("sid", "Sidama", "Sidaamu Afoo"),
]
PATIENT_FIELDS = {"phone": "phoneNumber", "alt_phone": "alternatePhoneNumber",
                  "national_id": "nationalId"}
PROVIDER_FIELDS = {"phone": "Phone Number", "national_id": "National ID"}
PHONE_RE = re.compile(r"^\+?[0-9 ]{9,15}$")
NATIONAL_ID_RE = re.compile(r"^[0-9A-Za-z \-]{6,20}$")
CODE_RE = re.compile(r"^[a-z]{2,3}(_[A-Z]{2})?$")

app = Flask(__name__, static_folder="static")
from flask.json.provider import DefaultJSONProvider


class _Json(DefaultJSONProvider):
    def default(self, o):
        import datetime as _dt
        import decimal
        if isinstance(o, (_dt.date, _dt.datetime)):
            return o.isoformat()
        if isinstance(o, decimal.Decimal):
            return float(o)
        if isinstance(o, set):
            return sorted(o)
        return super().default(o)


app.json = _Json(app)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
publish_lock = threading.Lock()


# ---------------------------------------------------------------- database
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS languages(code TEXT PRIMARY KEY, name TEXT, native_name TEXT,
  enabled INTEGER DEFAULT 1, created_by TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS entries(module TEXT, key TEXT, en TEXT, PRIMARY KEY(module,key));
CREATE TABLE IF NOT EXISTS translations(lang TEXT, module TEXT, key TEXT, text TEXT,
  updated_by TEXT, updated_at REAL, PRIMARY KEY(lang,module,key));
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, user TEXT,
  action TEXT, lang TEXT, module TEXT, key TEXT, old TEXT, new TEXT);
"""


def log(user, action, lang="", module="", key="", old="", new=""):
    db().execute("INSERT INTO history(ts,user,action,lang,module,key,old,new) VALUES(?,?,?,?,?,?,?,?)",
                 (time.time(), user, action, lang, module, key, old or "", new or ""))


# ------------------------------------------------------------ locale files
def flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                out.update(flatten(v, f"{prefix}{k}."))
            elif isinstance(v, str):
                out[f"{prefix}{k}"] = v
    return out


def custom_path(module, lang):
    return os.path.join(CONFIG, "openmrs", "i18n", module, f"locale_{lang}.json")


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def base_english(module):
    if module == "shone-guide":
        return read_json(custom_path(module, "en")) or {}
    try:
        r = requests.get(f"{BAHMNI_WEB}/bahmni/i18n/{module}/locale_en.json", timeout=15)
        if r.ok:
            return r.json()
    except requests.RequestException:
        pass
    return {}


def refresh_entries(conn):
    """Load every English word Bahmni and the hospital use, module by module."""
    count = 0
    for module in MODULES:
        words = flatten(base_english(module))
        if module != "shone-guide":
            words.update(flatten(read_json(custom_path(module, "en")) or {}))
        for key, en in words.items():
            conn.execute("INSERT INTO entries(module,key,en) VALUES(?,?,?) "
                         "ON CONFLICT(module,key) DO UPDATE SET en=excluded.en", (module, key, en))
            count += 1
    return count


def seed(conn):
    conn.executescript(SCHEMA)
    for code, name, native in SEED_LANGUAGES:
        conn.execute("INSERT OR IGNORE INTO languages VALUES(?,?,?,1,'setup',?)",
                     (code, name, native, time.time()))
    if conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 0:
        refresh_entries(conn)
    if conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 0:
        # Take in the translations already on the server, so nothing is lost.
        for (code,) in conn.execute("SELECT code FROM languages").fetchall():
            for module in MODULES:
                words = flatten(read_json(custom_path(module, code)) or {})
                for key, text in words.items():
                    row = conn.execute("SELECT en FROM entries WHERE module=? AND key=?",
                                       (module, key)).fetchone()
                    if row and text and text != row[0]:
                        conn.execute("INSERT OR IGNORE INTO translations VALUES(?,?,?,?,'setup',?)",
                                     (code, module, key, text, time.time()))
    conn.commit()


# ---------------------------------------------------------------- security
def openmrs_session():
    cookie = request.headers.get("Cookie", "")
    if not cookie:
        return None
    try:
        r = requests.get(f"{OPENMRS}/ws/rest/v1/session",
                         params={"v": "custom:(authenticated,user:(uuid,username,display,"
                                      "person:(uuid),privileges:(name),roles:(name)))"},
                         headers={"Cookie": cookie}, timeout=15)
    except requests.RequestException:
        return None
    if not r.ok:
        return None
    data = r.json()
    if not data.get("authenticated"):
        return None
    user = data["user"]
    user["privilege_names"] = {p["name"] for p in user.get("privileges") or []}
    user["role_names"] = {x["name"] for x in user.get("roles") or []}
    return user


def signed_in(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        user = openmrs_session()
        if not user:
            return jsonify(error="Please sign in first."), 401
        g.user = user
        return fn(*a, **kw)
    return wrapper


def is_admin(user):
    return ADMIN_PRIVILEGE in user["privilege_names"] or bool(ADMIN_ROLES & user["role_names"])


def can_edit_patient(user):
    return (PATIENT_EDIT_PRIVILEGE in user["privilege_names"]
            or bool(PATIENT_EDIT_ROLES & user["role_names"]) or is_admin(user))


def admin_only(fn):
    @wraps(fn)
    @signed_in
    def wrapper(*a, **kw):
        if not is_admin(g.user):
            return jsonify(error="Only the dictionary administrator can do this."), 403
        return fn(*a, **kw)
    return wrapper


def same_origin(fn):
    """Changes must come from a Bahmni page on this server (blocks cross-site posts)."""
    @wraps(fn)
    def wrapper(*a, **kw):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin") or request.headers.get("Referer") or ""
            host = request.headers.get("X-Forwarded-Host") or request.host
            if origin and host.split(",")[0].strip() not in origin:
                return jsonify(error="Request refused."), 403
        return fn(*a, **kw)
    return wrapper


def svc(method, path, **kw):
    """Call OpenMRS as the portal's own service user (writes only, after checks)."""
    if not SERVICE_USER:
        raise RuntimeError("PORTAL_SERVICE_USER is not set on the server.")
    return requests.request(method, f"{OPENMRS}/ws/rest/v1/{path}",
                            auth=(SERVICE_USER, SERVICE_PASS), timeout=20, **kw)


def uname():
    return g.user.get("username") or g.user.get("display") or "?"


# ------------------------------------------------------------ staff accounts
def can_manage_users(user):
    # "Shone Super Admin" inherits System Developer; the session lists only the direct role
    return bool((ADMIN_ROLES | {"Shone Super Admin"}) & user["role_names"]) or "Edit Users" in user["privilege_names"]


def user_admin(fn):
    """Runs a users.py action as the signed-in admin and turns refusals into messages."""
    @wraps(fn)
    @same_origin
    @signed_in
    def wrapper(*a, **kw):
        import users
        if not can_manage_users(g.user):
            return jsonify(error="Only a system administrator can manage users."), 403
        om = users.OpenMRS(OPENMRS, request.headers.get("Cookie", ""))
        try:
            out = fn(users, om, *a, **kw)
        except users.Refused as exc:
            db().commit()
            return jsonify(error=str(exc)), exc.status
        db().commit()
        return jsonify(out)
    return wrapper


@app.get("/api/users")
@user_admin
def users_list(users, om):
    return {**users.overview(om, db()), "me": g.user.get("uuid")}


@app.post("/api/users")
@user_admin
def users_create(users, om):
    body = request.get_json(force=True) or {}
    out = users.create(om, body)
    log(uname(), "user-add", key=out["username"], new=", ".join(body.get("roles") or []))
    return out


@app.get("/api/users/<uuid>")
@user_admin
def users_one(users, om, uuid):
    return users.names(om, uuid)


@app.put("/api/users/<uuid>")
@user_admin
def users_update(users, om, uuid):
    name, before, after = users.update(om, uuid, request.get_json(force=True) or {}, g.user.get("uuid"))
    log(uname(), "user-edit", key=name, old=", ".join(before), new=", ".join(after))
    return {"ok": True}


@app.post("/api/users/<uuid>/password")
@user_admin
def users_password(users, om, uuid):
    out = users.reset_password(om, uuid, g.user.get("uuid"))
    log(uname(), "user-password-reset", key=out["username"])
    return out


@app.post("/api/users/<uuid>/suspend")
@user_admin
def users_suspend(users, om, uuid):
    name, roles = users.suspend(om, db(), uuid, g.user.get("uuid"), uname())
    log(uname(), "user-suspend", key=name, old=", ".join(roles))
    return {"ok": True}


@app.post("/api/users/<uuid>/reactivate")
@user_admin
def users_reactivate(users, om, uuid):
    out = users.reactivate(om, db(), uuid, g.user.get("uuid"))
    log(uname(), "user-reactivate", key=out["username"])
    return out


@app.delete("/api/users/<uuid>")
@user_admin
def users_delete(users, om, uuid):
    reason = delete_reason()
    name = users.delete(om, db(), uuid, g.user.get("uuid"), uname())
    keep_deleted("account", uuid, name, reason)
    log(uname(), "user-delete", key=name, new=reason)
    return {"ok": True}


# ------------------------------------------------------------- recycle bin
BIN_SCHEMA = """CREATE TABLE IF NOT EXISTS deletions(kind TEXT, uuid TEXT, label TEXT, by_user TEXT, ts REAL,
  reason TEXT, ip TEXT, mac TEXT, browser TEXT, email TEXT, PRIMARY KEY(kind, uuid))"""
SUPER_ROLES = ADMIN_ROLES | {"Shone Super Admin"}


def delete_reason():
    reason = ((request.get_json(silent=True) or {}).get("reason") or "").strip()
    if len(reason) < 3:
        import users
        raise users.Refused("Write why this is being deleted.")
    return reason[:200]


def keep_deleted(kind, uuid, label, reason):
    import recycle
    d = recycle.client(request.headers, request.remote_addr)
    db().execute(BIN_SCHEMA)
    db().execute("INSERT OR REPLACE INTO deletions VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (kind, uuid, label, uname(), time.time(), reason, d["ip"], d["mac"], d["browser"], d["email"]))


def can_see_bin(user):
    return can_manage_users(user) or "Shone Recycle Bin" in user["privilege_names"]


def bin_action(fn):
    @wraps(fn)
    @same_origin
    @signed_in
    def wrapper(*a, **kw):
        import recycle
        import users
        if not can_see_bin(g.user):
            return jsonify(error="Only an administrator can open the recycle bin."), 403
        om = users.OpenMRS(OPENMRS, request.headers.get("Cookie", ""))
        try:
            out = fn(recycle, users, om, *a, **kw)
        except (users.Refused, recycle.Refused) as exc:
            db().commit()
            return jsonify(error=str(exc)), exc.status
        db().commit()
        return jsonify(out)
    return wrapper


@app.get("/api/recycle")
@bin_action
def recycle_list(recycle, users, om):
    import reports
    note, skipped, rows = "", [], []
    try:
        rows, skipped = recycle.records(reports.conn)
    except Exception as exc:
        note = f"Deleted patient records cannot be read: {str(exc)[:200]}"
    devices = recycle.Devices()
    for r in rows:
        r.update(devices.find(r["ts"], r["uuid"]))
        if r.get("typed_reason"):
            r["reason"] = r["typed_reason"]
    db().execute(BIN_SCHEMA)
    for d in db().execute("SELECT * FROM deletions").fetchall():
        rows.append({"kind": d["kind"], "uuid": d["uuid"], "what": d["label"], "patient": "", "number": "", "by": d["by_user"],
                     "ts": d["ts"], "reason": d["reason"], "ip": d["ip"], "mac": d["mac"], "browser": d["browser"],
                     "email": d["email"], "restorable": True})
    rows.sort(key=lambda r: -r["ts"])
    return {"rows": rows, "note": note, "can_erase": bool(SUPER_ROLES & g.user["role_names"])}


@app.post("/api/recycle/<kind>/<uuid>/restore")
@bin_action
def recycle_restore(recycle, users, om, kind, uuid):
    if kind == "account":
        if not can_manage_users(g.user):
            raise recycle.Refused("Only someone who manages users can restore an account.", 403)
        out = users.reactivate(om, db(), uuid, g.user.get("uuid"))
        db().execute("DELETE FROM deletions WHERE kind='account' AND uuid=?", (uuid,))
        log(uname(), "restore", module=kind, key=out["username"])
        return out
    recycle.restore(om, kind, uuid)
    log(uname(), "restore", module=kind, key=uuid)
    return {"ok": True}


@app.delete("/api/recycle/<kind>/<uuid>")
@bin_action
def recycle_erase(recycle, users, om, kind, uuid):
    import reports
    if not SUPER_ROLES & g.user["role_names"]:
        raise recycle.Refused("Only the super admin can delete something for good.", 403)
    reason = delete_reason()
    if kind == "account":
        name = users.erase(om, db(), uuid, g.user.get("uuid"))
        db().execute("DELETE FROM deletions WHERE kind='account' AND uuid=?", (uuid,))
    else:
        recycle.erase(om, reports.conn, kind, uuid)
        name = uuid
    d = recycle.client(request.headers, request.remote_addr)
    log(uname(), "erase-for-good", module=kind, key=name, new=f"{reason} | {d['ip']} {d['mac']}")
    return {"ok": True}


# ------------------------------------------------------------ availability
def availability_rights(user):
    admin = bool((ADMIN_ROLES | {"Shone Super Admin"}) & user["role_names"])
    tests = admin or bool(_avail().LAB_ROLES & user["role_names"])
    drugs = admin or bool(_avail().PHARMACY_ROLES & user["role_names"])
    return {"test": tests, "drug": drugs, "check": tests or drugs or bool(_avail().CHECK_ROLES & user["role_names"])}


def _avail():
    import availability
    availability_db = db()
    availability_db.executescript(availability.SCHEMA)
    availability.seed_reasons(availability_db)
    return availability


def availability_action(fn):
    @wraps(fn)
    @same_origin
    @signed_in
    def wrapper(*a, **kw):
        av = _avail()
        try:
            out = fn(av, availability_rights(g.user), *a, **kw)
        except av.Refused as exc:
            return jsonify(error=str(exc)), exc.status
        except Exception as exc:
            app.logger.exception("availability")
            return jsonify(error=f"Could not do that: {str(exc)[:200]}"), 500
        db().commit()
        return jsonify(out)
    return wrapper


def _may(rights, kind):
    if not rights.get(kind):
        raise _avail().Refused("Your role cannot change this list.", 403)


@app.get("/api/availability")
@availability_action
def availability_list(av, rights):
    items, note = av.listing(db())
    admin = _reason_admin(g.user)
    return {"items": items, "note": note, "rights": rights, "follow_stock": av.follow_stock(db()),
            "reasons": av.reasons(db(), everything=admin), "manage_reasons": admin}


@app.get("/api/availability/catalog")
@availability_action
def availability_catalog(av, rights):
    kind = request.args.get("kind", "test")
    _may(rights, kind)
    return av.search(db(), kind, request.args.get("q", ""))


@app.post("/api/availability")
@availability_action
def availability_mark(av, rights):
    body = request.get_json(silent=True) or {}
    kind = body.get("kind")
    _may(rights, kind)
    for name in av.mark(db(), uname(), kind, body.get("uuids"), body.get("reason"), body.get("expected")):
        log(uname(), "unavailable", module=kind, key=name, new=body.get("reason", "")[:120])
    return {"ok": True}


@app.post("/api/availability/clear")
@availability_action
def availability_clear(av, rights):
    body = request.get_json(silent=True) or {}
    kind = body.get("kind")
    _may(rights, kind)
    for name in av.clear(db(), kind, body.get("uuids")):
        log(uname(), "available", module=kind, key=name)
    return {"ok": True}


@app.post("/api/availability/follow-stock")
@availability_action
def availability_follow(av, rights):
    _may(rights, "drug")
    on = bool((request.get_json(silent=True) or {}).get("on"))
    av.set_follow_stock(db(), on)
    log(uname(), "follow-stock", new="on" if on else "off")
    return {"ok": True}


def _reason_admin(user):
    return bool((ADMIN_ROLES | {"Shone Super Admin"}) & user["role_names"])


@app.post("/api/availability/reasons")
@app.post("/api/availability/reasons/<int:reason_id>")
@availability_action
def availability_reasons(av, rights, reason_id=None):
    if not _reason_admin(g.user):
        raise av.Refused("Only an administrator can manage the list of reasons.", 403)
    body = request.get_json(silent=True) or {}
    if reason_id is None:
        av.add_reason(db(), uname(), body.get("kind"), body.get("text"))
    else:
        av.change_reason(db(), reason_id, body.get("text"), body.get("active"))
    log(uname(), "reason-list", key=str(reason_id or ""), new=str(body)[:200])
    return {"ok": True}


@app.get("/api/availability/affected")
@availability_action
def availability_affected(av, rights):
    if not rights["check"]:
        raise av.Refused("Your role cannot see this list.", 403)
    return {"rows": av.affected(db())}


# The proxy sends Bahmni's consultation save (/bahmniencounter) here. Everything is passed
# to OpenMRS unchanged, except a new order for something marked unavailable.
HOP = {"host", "content-length", "connection", "keep-alive", "transfer-encoding", "content-encoding",
       "accept-encoding", "te", "upgrade", "expect"}


@app.route("/guard/encounter", defaults={"rest": ""}, methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/guard/encounter/", defaults={"rest": ""}, methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/guard/encounter/<path:rest>", methods=["GET", "POST", "PUT", "DELETE"])
def guard_encounter(rest):
    data = request.get_data()
    if request.method == "POST":
        try:
            found = _avail().problems(db(), json.loads(data or b"{}"))
        except Exception:
            app.logger.exception("availability check failed; the save was let through")
            found = []
        if found:
            text = "Not available: " + "; ".join(found) + ". Remove it and save again. Nothing was saved."
            return jsonify(error={"message": text}), 400
    url = f"{OPENMRS}/ws/rest/v1/bahmnicore/bahmniencounter" + (f"/{rest}" if rest else "")
    if request.query_string:
        url += "?" + request.query_string.decode("latin-1")
    r = requests.request(request.method, url, data=data, timeout=180, allow_redirects=False,
                         headers={k: v for k, v in request.headers.items() if k.lower() not in HOP})
    out = app.response_class(r.content, status=r.status_code)
    out.headers.clear()
    for k, v in r.raw.headers.items():
        if k.lower() not in HOP:
            out.headers.add(k, v)
    return out


# ----------------------------------------------------- staff own profile
def attr_type_uuid(kind, name):
    r = svc("GET", f"{kind}", params={"q": name, "v": "default"})
    for t in r.json().get("results", []):
        if t.get("display") == name or t.get("name") == name:
            return t["uuid"]
    return None


def own_provider(user):
    """The staff (provider) record linked to this user's person."""
    person_uuid = (user.get("person") or {}).get("uuid")
    if not person_uuid:
        return None
    candidates = []
    for q in (user.get("username", ""), user.get("display", "")):
        if q:
            r = svc("GET", "provider", params={"q": q, "v": "full"})
            candidates += r.json().get("results", []) if r.ok else []
    if not any((p.get("person") or {}).get("uuid") == person_uuid for p in candidates):
        person = svc("GET", f"person/{person_uuid}", params={"v": "default"})
        name = person.json().get("display", "") if person.ok else ""
        if name:
            r = svc("GET", "provider", params={"q": name, "v": "full"})
            candidates += r.json().get("results", []) if r.ok else []
    for p in candidates:
        if (p.get("person") or {}).get("uuid") == person_uuid and not p.get("retired"):
            return p
    return None


def provider_values(provider):
    vals = {}
    for a in provider.get("attributes") or []:
        if a.get("voided"):
            continue
        name = (a.get("attributeType") or {}).get("display")
        for field, type_name in PROVIDER_FIELDS.items():
            if name == type_name:
                vals[field] = a.get("value")
    return vals


@app.get("/api/me")
@signed_in
def me():
    import facility as _f
    out = {"username": uname(), "uuid": g.user.get("uuid"), "features": sorted(_f.features()),
           "has_photo": bool(_f.photo_file(g.user.get("uuid", ""))), "roles": sorted(g.user["role_names"]),
           "privileges": sorted(g.user["privilege_names"]), "is_admin": is_admin(g.user),
           "can_manage_users": can_manage_users(g.user), "can_see_bin": can_see_bin(g.user),
           "can_edit_patient_details": can_edit_patient(g.user), "profile": {}, "missing": [],
           "availability": availability_rights(g.user)}
    try:
        provider = own_provider(g.user)
        if provider:
            out["profile"] = provider_values(provider)
            out["missing"] = [f for f in PROVIDER_FIELDS if not out["profile"].get(f)]
    except Exception as exc:  # the help panel still works without this
        out["profile_error"] = str(exc)
    return jsonify(out)


@app.post("/api/me/profile")
@same_origin
@signed_in
def save_profile():
    body = request.get_json(force=True) or {}
    errors = validate(body, {"phone": PHONE_RE, "national_id": NATIONAL_ID_RE})
    if errors:
        return jsonify(error=errors), 400
    provider = own_provider(g.user)
    if not provider:
        return jsonify(error="No staff (provider) record is linked to your account. Ask the admin."), 404
    current = provider_values(provider)
    for field, type_name in PROVIDER_FIELDS.items():
        value = (body.get(field) or "").strip()
        if not value or value == current.get(field):
            continue
        type_uuid = attr_type_uuid("providerattributetype", type_name)
        if not type_uuid:
            return jsonify(error=f"Attribute '{type_name}' is missing. Run the setup script."), 500
        for a in provider.get("attributes") or []:
            if (a.get("attributeType") or {}).get("display") == type_name and not a.get("voided"):
                svc("DELETE", f"provider/{provider['uuid']}/attribute/{a['uuid']}")
        r = svc("POST", f"provider/{provider['uuid']}/attribute",
                json={"attributeType": type_uuid, "value": value})
        if not r.ok:
            return jsonify(error=f"OpenMRS refused the change: {r.text[:200]}"), 502
        log(uname(), "staff-profile", key=field, old=current.get(field), new=value)
    db().commit()
    return jsonify(ok=True)


# -------------------------------------------------- patient contact details
def patient_person(patient_uuid):
    r = svc("GET", f"person/{patient_uuid}", params={"v": "full"})
    return r.json() if r.ok else None


def person_values(person):
    vals = {}
    for a in person.get("attributes") or []:
        if a.get("voided"):
            continue
        name = (a.get("attributeType") or {}).get("display")
        for field, type_name in PATIENT_FIELDS.items():
            if name == type_name:
                vals[field] = a.get("value")
    return vals


@app.get("/api/patient/<uuid>/details")
@signed_in
def patient_details(uuid):
    if not re.fullmatch(r"[0-9a-fA-F\-]{36}", uuid):
        return jsonify(error="Bad patient id"), 400
    person = patient_person(uuid)
    if not person:
        return jsonify(error="Patient not found"), 404
    vals = person_values(person)
    return jsonify(values=vals if can_edit_patient(g.user) else {},
                   missing=[f for f in ("phone", "national_id") if not vals.get(f)],
                   can_edit=can_edit_patient(g.user))


@app.post("/api/patient/<uuid>/details")
@same_origin
@signed_in
def save_patient_details(uuid):
    if not can_edit_patient(g.user):
        return jsonify(error="You do not have permission to change patient details."), 403
    if not re.fullmatch(r"[0-9a-fA-F\-]{36}", uuid):
        return jsonify(error="Bad patient id"), 400
    body = request.get_json(force=True) or {}
    errors = validate(body, {"phone": PHONE_RE, "alt_phone": PHONE_RE, "national_id": NATIONAL_ID_RE})
    if errors:
        return jsonify(error=errors), 400
    person = patient_person(uuid)
    if not person:
        return jsonify(error="Patient not found"), 404
    current = person_values(person)
    changes = {}
    for field, type_name in PATIENT_FIELDS.items():
        value = (body.get(field) or "").strip()
        if value and value != current.get(field):
            type_uuid = attr_type_uuid("personattributetype", type_name)
            if not type_uuid:
                return jsonify(error=f"Attribute '{type_name}' is missing. Run the setup script."), 500
            changes[type_uuid] = value
            log(uname(), "patient-details", module=uuid, key=field, old=current.get(field), new=value)
    if changes:
        r = svc("POST", f"person/{uuid}",
                json={"attributes": [{"attributeType": t, "value": v} for t, v in changes.items()]})
        if not r.ok:
            return jsonify(error=f"OpenMRS refused the change: {r.text[:200]}"), 502
    db().commit()
    return jsonify(ok=True, changed=len(changes))


def validate(body, rules):
    errors = {}
    for field, rx in rules.items():
        value = (body.get(field) or "").strip()
        if value and not rx.match(value):
            errors[field] = "invalid"
    return errors


# -------------------------------------------------------------- front desk
def can_use_desk(user):
    return is_admin(user) or any(p.startswith("app:") for p in user["privilege_names"])


def desk_staff(fn):
    @wraps(fn)
    @signed_in
    def wrapper(*a, **kw):
        if not can_use_desk(g.user):
            return jsonify(error="Your role does not use the front desk."), 403
        _desk.prepare(db())
        db().executescript(_timing.SCHEMA)
        return fn(*a, **kw)
    return wrapper


@app.get("/desk")
def desk_page():
    return send_from_directory(app.static_folder, "desk.html")


def desk_languages():
    rows = db().execute("SELECT code,name,native_name FROM languages WHERE enabled=1 ORDER BY code<>'am', name").fetchall()
    return [{"code": "en", "name": "English"}] + [{"code": r["code"], "name": r["native_name"] or r["name"]}
                                                  for r in rows if r["code"] != "en"]


def desk_choice():
    """The language and paper asked for, else the hospital's default."""
    f = _facility.load()
    codes = {x["code"] for x in desk_languages()}
    lang = next((x for x in (request.args.get("lang"), f.get("slip_language"), f.get("default_language"))
                 if x in codes), "en")
    return (lang, request.args.get("paper") or f.get("slip_paper") or "80",
            request.args.get("width") or f.get("slip_width") or "80")


def desk_words(lang):
    return _desk.words(lang, read_json(custom_path("shone-guide", lang)))


@app.get("/api/desk/info")
@desk_staff
def desk_info():
    f = _facility.load()
    lang, paper, width = desk_choice()
    return jsonify(stations=_desk.STATIONS, name=_facility.system_name(), calendar=f.get("calendar") or "et",
                   languages=desk_languages(), lang=lang, paper=paper, width=width, words=desk_words(lang),
                   admin=is_admin(g.user),
                   reports=is_admin(g.user) or "Shone Staff Reports" in g.user["privilege_names"])


@app.post("/api/desk/defaults")
@same_origin
@desk_staff
def desk_defaults():
    if not is_admin(g.user):
        return jsonify(error="Only the administrator can change the hospital default."), 403
    b = request.get_json(force=True) or {}
    lang, paper, width = str(b.get("lang")), str(b.get("paper")), str(b.get("width") or "")[:4]
    known = paper == "auto" or _desk.paper_size(paper, width)[0] != "auto"
    if lang not in {x["code"] for x in desk_languages()} or not known:
        return jsonify(error="Choose a language and a paper size."), 400
    _facility.set_desk_defaults(lang, paper, width, uname())
    log(uname(), "facility-edit", key="slip", new=f"{lang} {paper} {width}")
    db().commit()
    return jsonify(ok=True)


@app.get("/api/desk/card/<uuid>.pdf")
@desk_staff
def desk_card(uuid):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", uuid):
        return jsonify(error="Unknown patient."), 404
    # with the person's own session, so OpenMRS decides what they may see
    r = requests.get(f"{OPENMRS}/ws/rest/v1/patient/{uuid}",
                     params={"v": "custom:(identifiers:(identifier,preferred),person:(display,gender,birthdate))"},
                     headers={"Cookie": request.headers.get("Cookie", "")}, timeout=15)
    if not r.ok:
        return jsonify(error="Patient not found."), 404
    data = r.json()
    ids = data.get("identifiers") or []
    if not ids:
        return jsonify(error="This patient has no ID number."), 400
    ident = next((i for i in ids if i.get("preferred")), ids[0])["identifier"]
    person = data.get("person") or {}
    pdf = _desk.card_pdf({"name": person.get("display", ""), "identifier": ident,
                          "gender": person.get("gender"), "birthdate": person.get("birthdate")}, _facility.load(),
                         desk_words(desk_choice()[0]))
    log(uname(), "card-print", key=ident)
    db().commit()
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": "inline; filename=patient-card.pdf"})


@app.get("/api/queue")
@desk_staff
def queue_list():
    station = request.args.get("station") or None
    rows = _desk.tickets(db(), station)
    ahead = 0
    for r in rows:
        if station and r["status"] == "waiting":
            r["estimate"] = _timing.estimate(db(), station, ahead)
            ahead += 1
    return jsonify(tickets=rows, late=_timing.late(db()))


@app.get("/api/queue/board")
@desk_staff
def queue_board():
    return jsonify(board=_desk.board(db()))


@app.post("/api/queue")
@same_origin
@desk_staff
def queue_add():
    b = request.get_json(force=True) or {}
    try:
        number = _desk.add_ticket(db(), b.get("station"), str(b.get("patient_uuid") or "")[:36],
                                  str(b.get("identifier") or "").strip(), str(b.get("name") or "").strip(),
                                  b.get("urgent"), uname())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True, number=number)


@app.post("/api/queue/<int:ticket>/<action>")
@same_origin
@desk_staff
def queue_move(ticket, action):
    if action in ("up", "down"):
        if not _desk.reorder(db(), ticket, action):
            return jsonify(error="It cannot move further."), 409
    elif action == "discharge":
        if not _desk.discharge(db(), ticket):
            return jsonify(error="That ticket is already closed."), 409
    elif action not in ("call", "done", "cancel") or not _desk.move(db(), ticket, action):
        return jsonify(error="That ticket is already closed."), 409
    return jsonify(ok=True)


@app.post("/api/queue/<int:ticket>/send")
@same_origin
@desk_staff
def queue_send(ticket):
    try:
        number = _desk.send_on(db(), ticket, (request.get_json(force=True) or {}).get("station"), uname())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True, number=number)


@app.post("/api/queue/<int:ticket>/reason")
@same_origin
@desk_staff
def queue_reason(ticket):
    try:
        _timing.add_reason(db(), ticket, (request.get_json(force=True) or {}).get("reason"), uname())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True)


@app.get("/api/times/settings")
@desk_staff
def times_settings():
    return jsonify(targets=_timing.targets(db()), reasons=_timing.REASONS, admin=is_admin(g.user))


@app.put("/api/times/target")
@same_origin
@desk_staff
def times_target():
    if not is_admin(g.user):
        return jsonify(error="Only the administrator can change target times."), 403
    b = request.get_json(force=True) or {}
    try:
        _timing.set_target(db(), b.get("station"), b.get("wait"), b.get("serve"))
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400
    log(uname(), "target-time", key=b.get("station"), new=f"{b.get('wait')} + {b.get('serve')}")
    db().commit()
    return jsonify(ok=True)


def _times():
    if not (is_admin(g.user) or "Shone Staff Reports" in g.user["privilege_names"]):
        return None, (jsonify(error="Only staff allowed to see reports can open this."), 403)
    try:
        start, end = _timing.date_range(request.args.get("from"), request.args.get("to"))
    except ValueError as exc:
        return None, (jsonify(error=str(exc)), 400)
    records, warning = [], ""
    try:
        records = _timing.record_visits(start, end)
    except Exception:  # the queue figures are still useful without the medical records
        app.logger.exception("visit records")
        warning = "Diagnoses and visit records could not be read; only queue times are shown."
    data = _timing.report(db(), start, end, records)
    data["warning"] = warning
    return data, None


@app.get("/api/times")
@desk_staff
def times_json():
    data, err = _times()
    return err or jsonify(data)


@app.get("/api/times.csv")
@desk_staff
def times_file():
    data, err = _times()
    if err:
        return err
    kind = request.args.get("kind") if request.args.get("kind") in ("general", "departments", "cases", "patients") else "patients"
    return Response(_timing.to_csv(data, kind), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={kind}-{data['from']}.csv"})


@app.get("/api/queue/slip/<int:number>")
@desk_staff
def queue_slip(number):
    ticket = _desk.slip(db(), number)
    if not ticket:
        return jsonify(error="No such ticket today."), 404
    lang, paper, width = desk_choice()
    return Response(_desk.slip_html(ticket, _facility.load(), lang, desk_words(lang), paper, width),
                    mimetype="text/html")


def _monthly():
    if not (is_admin(g.user) or "Shone Staff Reports" in g.user["privilege_names"]):
        return None, (jsonify(error="Only staff allowed to see reports can open this."), 403)
    try:
        return _desk.monthly(int(request.args.get("year", 0)), int(request.args.get("month", 0)),
                             request.args.get("calendar", "et")), None
    except ValueError:
        return None, (jsonify(error="Choose a month."), 400)
    except Exception:
        app.logger.exception("monthly report")
        return None, (jsonify(error="The report could not be read from the database."), 502)


@app.get("/api/monthly")
@signed_in
def monthly_json():
    data, err = _monthly()
    return err or jsonify(data)


@app.get("/api/monthly.csv")
@signed_in
def monthly_file():
    data, err = _monthly()
    return err or Response(_desk.monthly_csv(data), mimetype="text/csv; charset=utf-8",
                           headers={"Content-Disposition": f"attachment; filename=monthly-{data['from']}.csv"})


# -------------------------------------------------------------- dictionary
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "admin.html")


@app.get("/api/languages")
@admin_only
def languages():
    rows = db().execute("""SELECT l.*, (SELECT COUNT(*) FROM translations t WHERE t.lang=l.code) AS done
                           FROM languages l ORDER BY created_at""").fetchall()
    total = db().execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    return jsonify(total=total, languages=[dict(r) for r in rows])


@app.post("/api/languages")
@same_origin
@admin_only
def add_language():
    body = request.get_json(force=True) or {}
    code = (body.get("code") or "").strip()
    name = (body.get("name") or "").strip()
    native = (body.get("native_name") or name).strip()
    if not CODE_RE.match(code) or not name:
        return jsonify(error="Give a language code (2-3 small letters, e.g. 'gez') and a name."), 400
    if code == "en":
        return jsonify(error="English is the base language and cannot be changed here."), 400
    cur = db().execute("INSERT OR IGNORE INTO languages VALUES(?,?,?,1,?,?)",
                       (code, name, native, uname(), time.time()))
    if not cur.rowcount:
        return jsonify(error="That language already exists."), 409
    log(uname(), "add-language", lang=code, new=f"{name} / {native}")
    db().commit()
    return jsonify(ok=True)


@app.patch("/api/languages/<code>")
@same_origin
@admin_only
def update_language(code):
    body = request.get_json(force=True) or {}
    row = db().execute("SELECT * FROM languages WHERE code=?", (code,)).fetchone()
    if not row:
        return jsonify(error="Unknown language"), 404
    for field in ("name", "native_name", "enabled"):
        if field in body:
            db().execute(f"UPDATE languages SET {field}=? WHERE code=?", (body[field], code))
            log(uname(), f"language-{field}", lang=code, old=str(row[field]), new=str(body[field]))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/entries")
@admin_only
def entries():
    lang = request.args.get("lang", "am")
    q = f"%{request.args.get('q', '').strip()}%"
    module = request.args.get("module", "")
    missing = request.args.get("missing") == "1"
    page = max(int(request.args.get("page", 1)), 1)
    sql = """SELECT e.module, e.key, e.en, t.text, t.updated_by, t.updated_at FROM entries e
             LEFT JOIN translations t ON t.lang=? AND t.module=e.module AND t.key=e.key
             WHERE (e.en LIKE ? OR e.key LIKE ? OR IFNULL(t.text,'') LIKE ?)"""
    args = [lang, q, q, q]
    if module:
        sql += " AND e.module=?"
        args.append(module)
    if missing:
        sql += " AND (t.text IS NULL OR t.text='')"
    count = db().execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    rows = db().execute(sql + " ORDER BY e.module, e.en LIMIT 100 OFFSET ?", args + [(page - 1) * 100]).fetchall()
    return jsonify(count=count, page=page, rows=[dict(r) for r in rows])


@app.put("/api/translation")
@same_origin
@admin_only
def put_translation():
    b = request.get_json(force=True) or {}
    lang, module, key, text = b.get("lang"), b.get("module"), b.get("key"), (b.get("text") or "").strip()
    if not db().execute("SELECT 1 FROM languages WHERE code=?", (lang,)).fetchone():
        return jsonify(error="Unknown language"), 404
    row = db().execute("SELECT en FROM entries WHERE module=? AND key=?", (module, key)).fetchone()
    if not row:
        return jsonify(error="Unknown word"), 404
    err = placeholder_problem(row["en"], text)
    if text and err:
        return jsonify(error=err), 400
    old = db().execute("SELECT text FROM translations WHERE lang=? AND module=? AND key=?",
                       (lang, module, key)).fetchone()
    apply_translation(lang, module, key, text)
    log(uname(), "edit", lang, module, key, old[0] if old else "", text)
    db().commit()
    return jsonify(ok=True)


def apply_translation(lang, module, key, text):
    if text:
        db().execute("INSERT INTO translations VALUES(?,?,?,?,?,?) ON CONFLICT(lang,module,key) "
                     "DO UPDATE SET text=excluded.text, updated_by=excluded.updated_by, "
                     "updated_at=excluded.updated_at", (lang, module, key, text, uname(), time.time()))
    else:
        db().execute("DELETE FROM translations WHERE lang=? AND module=? AND key=?", (lang, module, key))


PH_RE = re.compile(r"\{\{[^}]*\}\}|%s|\{\d+\}")
TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")


def placeholder_problem(en, text):
    """{{name}}-style parts must stay exactly; HTML tags may be dropped but not added."""
    a, b = sorted(PH_RE.findall(en)), sorted(PH_RE.findall(text))
    if a != b:
        return ("Keep these parts exactly as in English: " + " ".join(a)) if a else \
               ("Remove these parts, they are not in the English: " + " ".join(b))
    extra = set(TAG_RE.findall(text)) - set(TAG_RE.findall(en))
    if extra:
        return "Remove these tags, they are not in the English: " + " ".join(sorted(extra))
    return None


def read_upload_rows(upload):
    name = (upload.filename or "").lower()
    raw = upload.read()
    rows = []
    if name.endswith(".pdf"):
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    rows.extend([[c or "" for c in r] for r in table])
                if rows:
                    continue
                # No table lines: split each text line where the widest gap between words is.
                lines = {}
                for w in page.extract_words(keep_blank_chars=False, use_text_flow=False):
                    lines.setdefault(round(w["top"] / 3), []).append(w)
                for _, ws in sorted(lines.items()):
                    ws.sort(key=lambda w: w["x0"])
                    text_line = " ".join(w["text"] for w in ws)
                    sep = next((sp for sp in ("\t", " | ", " = ", " - ") if sp in text_line), None)
                    if sep:
                        rows.append([x.strip() for x in text_line.split(sep, 1)])
                        continue
                    if len(ws) < 2:
                        continue
                    gaps = [(ws[i + 1]["x0"] - ws[i]["x1"], i) for i in range(len(ws) - 1)]
                    gap, i = max(gaps)
                    if gap > 8:
                        rows.append([" ".join(w["text"] for w in ws[:i + 1]), " ".join(w["text"] for w in ws[i + 1:])])
    else:
        text = raw.decode("utf-8-sig", errors="replace")
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
    return rows


def interpret(rows):
    """Accepts: key,english,translation  |  english,translation  |  module,key,english,translation."""
    if not rows:
        return []
    header = [c.strip().lower() for c in rows[0]]
    items = []
    if {"translation"} & set(header) or {"english"} & set(header):
        idx = {h: i for i, h in enumerate(header)}
        for r in rows[1:]:
            get = lambda h: r[idx[h]].strip() if h in idx and idx[h] < len(r) else ""
            items.append({"module": get("module"), "key": get("key"), "en": get("english"),
                          "text": get("translation") or get("text")})
    else:
        for r in rows:
            r = [c.strip() for c in r if c is not None]
            if len(r) >= 2 and r[0] and r[-1]:
                items.append({"module": "", "key": "", "en": r[0], "text": r[-1]})
    return [i for i in items if i["text"] and (i["key"] or i["en"])]


@app.post("/api/import")
@same_origin
@admin_only
def import_file():
    lang = request.form.get("lang", "")
    dry = request.form.get("dry_run", "1") == "1"
    overwrite = request.form.get("overwrite", "0") == "1"
    if not db().execute("SELECT 1 FROM languages WHERE code=?", (lang,)).fetchone():
        return jsonify(error="Choose a language first."), 400
    if "file" not in request.files:
        return jsonify(error="Attach a CSV or PDF file."), 400
    items = interpret(read_upload_rows(request.files["file"]))
    matched, unmatched, skipped, bad = 0, [], 0, []
    by_en = {}
    for r in db().execute("SELECT module,key,en FROM entries"):
        by_en.setdefault(r["en"].strip().lower(), []).append((r["module"], r["key"], r["en"]))
    for it in items:
        if it["key"]:
            targets = [(r["module"], r["key"], r["en"]) for r in db().execute(
                "SELECT module,key,en FROM entries WHERE key=? AND (?='' OR module=?)",
                (it["key"], it["module"], it["module"]))]
        else:
            targets = by_en.get(it["en"].strip().lower(), [])
        if not targets:
            unmatched.append(it["en"] or it["key"])
            continue
        for module, key, en in targets:
            if placeholder_problem(en, it["text"]):
                bad.append(en)
                continue
            old = db().execute("SELECT text FROM translations WHERE lang=? AND module=? AND key=?",
                               (lang, module, key)).fetchone()
            if old and not overwrite:
                skipped += 1
                continue
            matched += 1
            if not dry:
                apply_translation(lang, module, key, it["text"])
                log(uname(), "import", lang, module, key, old[0] if old else "", it["text"])
    if not dry:
        db().commit()
    return jsonify(dry_run=dry, rows=len(items), will_change=matched, kept_existing=skipped,
                   not_found=unmatched[:200], not_found_count=len(unmatched),
                   placeholder_mismatch=bad[:50])


@app.get("/api/export")
@admin_only
def export_csv():
    lang = request.args.get("lang", "am")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["module", "key", "english", "translation"])
    for r in db().execute("""SELECT e.module,e.key,e.en,IFNULL(t.text,'') FROM entries e LEFT JOIN translations t
                             ON t.lang=? AND t.module=e.module AND t.key=e.key ORDER BY e.module,e.key""", (lang,)):
        w.writerow(list(r))
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=shone_dictionary_{lang}.csv"})


@app.post("/api/refresh")
@same_origin
@admin_only
def refresh():
    n = refresh_entries(db())
    log(uname(), "refresh-words", new=str(n))
    db().commit()
    return jsonify(ok=True, words=n)


def unflatten_like(template, values, prefix=""):
    out = {}
    for k, v in template.items():
        path = f"{prefix}{k}"
        out[k] = unflatten_like(v, values, path + ".") if isinstance(v, dict) else values.get(path, v)
    return out


def atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


@app.post("/api/publish")
@same_origin
@admin_only
def publish():
    """Write the locale files Bahmni reads and update the login language list."""
    with publish_lock:
        langs = [dict(r) for r in db().execute("SELECT * FROM languages WHERE enabled=1")]
        written = 0
        for lang in langs:
            code = lang["code"]
            for module in MODULES:
                if module == "shone-guide":
                    template = read_json(custom_path(module, "en")) or {}
                else:
                    template = base_english(module)
                    custom_en = read_json(custom_path(module, "en")) or {}
                    template = {**template, **custom_en} if template else custom_en
                if not template:
                    continue
                values = {r["key"]: r["text"] for r in db().execute(
                    "SELECT key,text FROM translations WHERE lang=? AND module=?", (code, module))}
                if code in BAHMNI_SHIPPED and module != "shone-guide":
                    # Bahmni already has this language: write only the words we changed.
                    data = {k: v for k, v in values.items() if "." not in k}
                    if not data:
                        continue
                else:
                    data = unflatten_like(template, values)  # every word, English where not yet translated
                    if module == "shone-guide":  # leave untranslated desk words to the built-in ones
                        for k in [k for k in data if k.startswith("UI_DESK_") and k not in values]:
                            del data[k]
                atomic_write(custom_path(module, code), data)
                written += 1
        # Login screen language names
        names_path = os.path.join(CONFIG, "openmrs", "apps", "home", "locale_languages.json")
        raw = read_json(names_path) or {}
        names = raw.get("locales", []) if isinstance(raw, dict) else raw
        known = {n.get("code") for n in names if isinstance(n, dict)}
        for lang in langs:
            if lang["code"] not in known:
                names.append({"code": lang["code"], "nativeName": lang["native_name"]})
        enabled = {l["code"] for l in langs}
        managed = {r[0] for r in db().execute("SELECT code FROM languages")}
        # drop languages an admin switched off; keep everything else as it was
        names = [n for n in names if n.get("code") not in managed or n.get("code") in enabled]
        atomic_write(names_path, {"locales": names} if isinstance(raw, dict) or not raw else names)
        allowed_result = update_allowed_locales([n["code"] for n in names])
        log(uname(), "publish", new=f"{written} files; locales: {allowed_result}")
        db().commit()
    return jsonify(ok=True, files=written, allowed_locales=allowed_result)


def update_allowed_locales(codes):
    cookie = request.headers.get("Cookie", "")
    r = requests.get(f"{OPENMRS}/ws/rest/v1/systemsetting", params={"q": "locale.allowed.list", "v": "full"},
                     headers={"Cookie": cookie}, timeout=15)
    res = [s for s in (r.json().get("results", []) if r.ok else []) if s.get("property") == "locale.allowed.list"]
    if not res:
        return "not changed (setting not found)"
    current = [c.strip() for c in (res[0].get("value") or "").split(",") if c.strip()]
    wanted = current + [c for c in codes if c not in current]
    if wanted == current:
        return ", ".join(current)
    r = requests.post(f"{OPENMRS}/ws/rest/v1/systemsetting/{res[0]['uuid']}", json={"value": ", ".join(wanted)},
                      headers={"Cookie": cookie}, timeout=15)
    return ", ".join(wanted) if r.ok else f"not changed ({r.status_code})"


@app.get("/api/history")
@admin_only
def history():
    lang = request.args.get("lang", "")
    rows = db().execute("SELECT * FROM history WHERE (?='' OR lang=?) ORDER BY id DESC LIMIT 300",
                        (lang, lang)).fetchall()
    return jsonify(rows=[dict(r) for r in rows])


@app.get("/health")
def health():
    return "ok"


with app.app_context():
    try:
        import facility as _f0
        if not os.path.exists(os.path.join(_f0.DIR, "theme-vars.css")):
            _f0.write_theme_css()
    except OSError:
        pass
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    seed(conn)
    conn.close()


# ------------------------------------------- automatic department assignment
# A user who is given a Shone role in the normal OpenMRS user screen, but no
# departments, gets the departments where that role works (departments.csv).
# Users who already have departments are never touched.
DEPARTMENTS_CSV = os.environ.get("DEPARTMENTS_CSV") or next(
    (p for p in ("/config/openmrs/apps/facility/departments.csv", "/setup/departments.csv") if os.path.exists(p)),
    "/setup/departments.csv")
SYNC_MINUTES = int(os.environ.get("DEPARTMENT_SYNC_MINUTES", "10"))


def department_map():
    out = {}
    try:
        with open(DEPARTMENTS_CSV, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for role in filter(None, (row.get("roles_working_here") or "").split(";")):
                    out.setdefault(role.strip(), set()).add(row["location_name"])
    except OSError:
        pass
    return out


def sync_departments_once():
    if not SERVICE_USER:
        return 0
    dmap = department_map()
    locs = {l["display"]: l["uuid"] for l in svc("GET", "location", params={"v": "default", "limit": 500}).json().get("results", [])}
    login_type = attr_type_uuid("providerattributetype", "Login Locations")
    if not login_type:
        return 0
    changed = 0
    start = 0
    while True:
        page = svc("GET", "user", params={"v": "full", "limit": 100, "startIndex": start}).json()
        for user in page.get("results", []):
            roles = {r["display"] for r in user.get("roles") or []}
            wanted = set().union(*[dmap.get(r, set()) for r in roles]) if roles else set()
            wanted = {locs[w] for w in wanted if w in locs}
            if not wanted:
                continue
            provider = own_provider(user)
            if not provider:
                continue
            has_any = any((a.get("attributeType") or {}).get("uuid") == login_type and not a.get("voided")
                          for a in provider.get("attributes") or [])
            if has_any:
                continue
            for uuid in wanted:
                svc("POST", f"provider/{provider['uuid']}/attribute", json={"attributeType": login_type, "value": uuid})
            conn = sqlite3.connect(DB_PATH)
            conn.execute("INSERT INTO history(ts,user,action,key,new) VALUES(?,?,?,?,?)",
                         (time.time(), "auto", "departments-assigned", user.get("username"), str(len(wanted))))
            conn.commit()
            conn.close()
            changed += 1
        if not any(l.get("rel") == "next" for l in page.get("links", [])):
            return changed
        start += 100


def sync_loop():
    while True:
        try:
            sync_departments_once()
        except Exception as exc:  # keep running; the next round tries again
            print("department sync:", exc, flush=True)
        time.sleep(SYNC_MINUTES * 60)


if os.environ.get("DEPARTMENT_SYNC", "on") == "on":
    threading.Thread(target=sync_loop, daemon=True).start()


# ------------------------------------------------------------ staff reports
REPORTS_PRIVILEGE = "Shone Staff Reports"


def reports_only(fn):
    @wraps(fn)
    @signed_in
    def wrapper(*a, **kw):
        if not (REPORTS_PRIVILEGE in g.user["privilege_names"] or is_admin(g.user)):
            return jsonify(error="Only administrators can see staff reports."), 403
        return fn(*a, **kw)
    return wrapper


def _report_args():
    return request.args.get("start", ""), request.args.get("end", ""), request.args.get("role", "")


@app.get("/api/reports/staff")
@reports_only
def report_staff():
    import reports
    start, end, role = _report_args()
    try:
        data = reports.staff_summary(start, end, role)
    except Exception as exc:
        return jsonify(error=str(exc)), 500
    log(uname(), "report-view", new=f"{data['start']}..{data['end']} {role}")
    db().commit()
    return jsonify({**data, "labels": reports.LABELS})


@app.get("/api/reports/staff.pdf")
@reports_only
def report_staff_pdf():
    import reports
    start, end, role = _report_args()
    data = reports.staff_summary(start, end, role)
    log(uname(), "report-pdf", new=f"{data['start']}..{data['end']} {role}")
    db().commit()
    return Response(reports.summary_pdf(data, uname()), mimetype="application/pdf", headers={
        "Content-Disposition": f"attachment; filename=shone_staff_report_{data['start']}_{data['end']}.pdf"})


@app.get("/api/reports/user/<username>")
@reports_only
def report_user(username):
    import reports
    start, end, _ = _report_args()
    data = reports.user_activity(username, start, end)
    if not data:
        return jsonify(error="No such user"), 404
    log(uname(), "report-user", key=username)
    db().commit()
    if request.args.get("format") == "pdf":
        return Response(reports.activity_pdf(data, uname()), mimetype="application/pdf", headers={
            "Content-Disposition": f"attachment; filename=activity_{username}_{data['start']}_{data['end']}.pdf"})
    return jsonify({**data, "labels": reports.LABELS})


# ------------------------------------------------- patient medical record PDF
RECORD_PRIVILEGES = {"app:clinical", "app:registration", "app:adt"}


@app.get("/api/patient/<uuid>/record.pdf")
@signed_in
def patient_record_pdf(uuid):
    import history
    if not re.fullmatch(r"[0-9a-fA-F\-]{36}", uuid):
        return jsonify(error="Bad patient id"), 400
    if not (RECORD_PRIVILEGES & g.user["privilege_names"] or is_admin(g.user)):
        return jsonify(error="You do not have permission to download medical records."), 403
    rec = history.patient_record(uuid)
    if not rec:
        return jsonify(error="Patient not found"), 404
    log(uname(), "record-download", module=uuid, key=rec["person"]["identifier"] or "")
    db().commit()
    pdf = history.history_pdf(rec, uname())
    return Response(pdf, mimetype="application/pdf", headers={
        "Content-Disposition": f"attachment; filename=medical_record_{rec['person']['identifier'] or 'patient'}.pdf",
        "Cache-Control": "no-store"})


# ------------------------------------------------------- finance and stock
FINANCE_PRIVILEGE = "Shone Finance Reports"
STOCK_ROLES = {"Shone Pharmacist", "Shone Store Keeper", "Shone Management", "Shone Auditor", "Shone Super Admin"}


def finance_only(fn):
    @wraps(fn)
    @signed_in
    def wrapper(*a, **kw):
        if not (FINANCE_PRIVILEGE in g.user["privilege_names"] or is_admin(g.user)):
            return jsonify(error="Only finance managers and administrators can see revenue reports."), 403
        return fn(*a, **kw)
    return wrapper


def _finance_call(fn, *args):
    try:
        return fn(*args), None
    except Exception as exc:  # Odoo down or not set up: say so plainly
        return None, (jsonify(error=f"Finance data not available: {exc}"), 503)


@app.get("/api/finance/summary")
@finance_only
def finance_summary():
    import finance
    data, err = _finance_call(finance.summary, request.args.get("start", ""), request.args.get("end", ""))
    if err:
        return err
    log(uname(), "finance-view", new=f"{data['start']}..{data['end']}")
    db().commit()
    if request.args.get("format") == "pdf":
        return Response(finance.summary_pdf(data, uname()), mimetype="application/pdf", headers={
            "Content-Disposition": f"attachment; filename=shone_revenue_{data['start']}_{data['end']}.pdf"})
    return jsonify(data)


@app.get("/api/finance/cbhi")
@finance_only
def finance_cbhi():
    import finance
    data, err = _finance_call(finance.cbhi_claims, request.args.get("start", ""), request.args.get("end", ""))
    if err:
        return err
    log(uname(), "cbhi-claim", new=f"{data['start']}..{data['end']} {len(data['claims'])} invoices")
    db().commit()
    fmt = request.args.get("format")
    if fmt == "pdf":
        return Response(finance.cbhi_pdf(data, uname()), mimetype="application/pdf", headers={
            "Content-Disposition": f"attachment; filename=cbhi_claim_{data['start']}_{data['end']}.pdf"})
    if fmt == "csv":
        return Response(finance.cbhi_csv(data), mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename=cbhi_claim_{data['start']}_{data['end']}.csv"})
    return jsonify(data)


@app.get("/api/stock/low")
@signed_in
def stock_low():
    import finance
    if not (STOCK_ROLES & g.user["role_names"] or is_admin(g.user) or FINANCE_PRIVILEGE in g.user["privilege_names"]):
        return jsonify(error="Only pharmacy, store and management staff can see stock levels."), 403
    data, err = _finance_call(finance.low_stock)
    if err:
        return err
    return jsonify(items=data)


# ------------------------------------------------------------ sales performance
@app.get("/api/finance/sales")
@finance_only
def finance_sales():
    import finance
    data, err = _finance_call(finance.sales_performance, request.args.get("start", ""), request.args.get("end", ""))
    if err:
        return err
    log(uname(), "sales-view", new=f"{data['start']}..{data['end']}")
    db().commit()
    if request.args.get("format") == "pdf":
        return Response(finance.sales_pdf(data, uname()), mimetype="application/pdf", headers={
            "Content-Disposition": f"attachment; filename=shone_sales_{data['start']}_{data['end']}.pdf"})
    return jsonify(data)


# ------------------------------------------------- prices with two-person approval
PRICE_EDIT = "Shone Price Editor"
PRICE_APPROVE = "Shone Price Approver"


def _price_db():
    import prices
    prices.prepare(db())
    return db()


def price_access(fn):
    @wraps(fn)
    @signed_in
    def wrapper(*a, **kw):
        p = g.user["privilege_names"]
        if not ({PRICE_EDIT, PRICE_APPROVE, FINANCE_PRIVILEGE} & p or is_admin(g.user)):
            return jsonify(error="Only price editors, approvers and finance managers can see prices here."), 403
        return fn(*a, **kw)
    return wrapper


@app.get("/api/prices")
@price_access
def price_items():
    import prices
    try:
        data = prices.items(request.args.get("q", ""), request.args.get("category", ""), int(request.args.get("page", 1)))
    except Exception as exc:
        return jsonify(error=f"Prices not available: {exc}"), 503
    p = g.user["privilege_names"]
    data["can_propose"] = PRICE_EDIT in p
    data["can_approve"] = PRICE_APPROVE in p
    return jsonify(data)


@app.get("/api/prices/template")
@price_access
def price_template():
    import prices
    return Response(prices.template_csv(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=shone_price_template.csv"})


@app.get("/api/prices/export")
@price_access
def price_export():
    import prices
    if request.args.get("format") == "pdf":
        return Response(prices.price_list_pdf(uname()), mimetype="application/pdf",
                        headers={"Content-Disposition": "attachment; filename=shone_price_list.pdf"})
    return Response(prices.price_list_csv(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=shone_price_list.csv"})


@app.post("/api/prices/propose")
@same_origin
@signed_in
def price_propose():
    import prices
    if PRICE_EDIT not in g.user["privilege_names"]:
        return jsonify(error="You do not have permission to propose price changes."), 403
    conn = _price_db()
    try:
        if "file" in request.files:
            out = prices.propose_from_csv(conn, uname(), request.files["file"].read(), request.form.get("reason", ""))
        else:
            body = request.get_json(force=True) or {}
            out = prices.propose(conn, uname(), body.get("changes", []))
    except Exception as exc:
        return jsonify(error=f"Prices not available: {exc}"), 503
    log(uname(), "price-propose", new=f"{out['proposed']} proposed")
    db().commit()
    return jsonify(out)


@app.get("/api/prices/changes")
@price_access
def price_changes():
    import prices
    return jsonify(rows=prices.pending(_price_db(), request.args.get("status", "pending")))


@app.post("/api/prices/decide")
@same_origin
@signed_in
def price_decide():
    import prices
    if PRICE_APPROVE not in g.user["privilege_names"]:
        return jsonify(error="You do not have permission to approve price changes."), 403
    body = request.get_json(force=True) or {}
    try:
        out = prices.decide(_price_db(), uname(), [int(i) for i in body.get("ids", [])], bool(body.get("approve")), body.get("note", ""))
    except Exception as exc:
        return jsonify(error=f"Prices not available: {exc}"), 503
    log(uname(), "price-approve" if body.get("approve") else "price-reject", new=f"{len(out['done'])} done, {len(out['refused'])} refused")
    db().commit()
    return jsonify(out)


# ------------------------------------------------- facility: name, logo, plan
import facility as _facility
import desk as _desk
import timing as _timing

FEATURE_BY_PATH = [  # the plan decides which parts of the portal are on
    ("/api/languages", "dictionary"), ("/api/entries", "dictionary"), ("/api/translation", "dictionary"),
    ("/api/import", "dictionary"), ("/api/export", "dictionary"), ("/api/publish", "dictionary"), ("/api/refresh", "dictionary"),
    ("/api/reports/", "staff_reports"), ("/api/finance/sales", "sales"), ("/api/finance/cbhi", "cbhi"),
    ("/api/finance/", "finance"), ("/api/stock/", "stock"), ("/api/prices", "prices"),
]


@app.before_request
def plan_gate():
    path = request.path
    if path.startswith("/api/patient/") and path.endswith("/record.pdf"):
        need = "record_pdf"
    elif path.startswith("/api/patient/"):
        need = "patient_details"
    else:
        need = next((f for prefix, f in FEATURE_BY_PATH if path.startswith(prefix)), None)
    if need and need not in _facility.features():
        return jsonify(error=f"This part is not in the {_facility.plan_label() or 'current'} plan."), 402


@app.get("/api/facility")
def facility_info():
    f = _facility.load()
    public = {k: f.get(k, "") for k in ("system_name", "name", "name_am", "short_name", "address", "city", "region", "phone", "email", "logo", "plan", "type")}
    return jsonify({**public, "plan_label": _facility.plan_label(), "features": sorted(_facility.features())})


@app.put("/api/facility")
@same_origin
@admin_only
def facility_update():
    try:
        before, after = _facility.save(request.get_json(force=True) or {}, uname())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    for k in _facility.EDITABLE:
        if (before.get(k) or "") != (after.get(k) or ""):
            log(uname(), "facility-edit", key=k, old=before.get(k), new=after.get(k))
    db().commit()
    return jsonify(ok=True, facility=after)


IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")


def _image_upload():
    f = request.files.get("file")
    if not f or (f.mimetype not in IMAGE_TYPES):
        return None, (jsonify(error="Choose a PNG, JPEG or WebP picture."), 400)
    raw = f.read()
    if len(raw) > 5 * 1024 * 1024:
        return None, (jsonify(error="The picture is larger than 5 MB."), 400)
    return raw, None


@app.post("/api/facility/logo")
@same_origin
@admin_only
def facility_logo():
    raw, err = _image_upload()
    if err:
        return err
    try:
        url = _facility.save_logo(raw)
    except Exception as exc:
        return jsonify(error=f"Could not read the picture: {exc}"), 400
    log(uname(), "facility-logo", new=url)
    db().commit()
    return jsonify(ok=True, logo=url)


@app.post("/api/me/photo")
@same_origin
@signed_in
def my_photo_upload():
    raw, err = _image_upload()
    if err:
        return err
    try:
        _facility.save_photo(g.user["uuid"], raw)
    except Exception as exc:
        return jsonify(error=f"Could not read the picture: {exc}"), 400
    log(uname(), "staff-photo")
    db().commit()
    return jsonify(ok=True)


@app.get("/api/staff/<uuid>/photo")
@signed_in
def staff_photo(uuid):
    if not re.fullmatch(r"[0-9A-Za-z\-]{1,40}", uuid):
        return jsonify(error="Bad id"), 400
    p = _facility.photo_file(uuid)
    if not p:
        return jsonify(error="No photo"), 404
    return send_from_directory(os.path.dirname(p), os.path.basename(p), max_age=300)


# ------------------------------------------------------------ appearance
@app.get("/api/theme")
def theme_get():
    return jsonify(theme=_facility.theme(), defaults=_facility.THEME_DEFAULT, presets=_facility.THEME_PRESETS)


@app.put("/api/theme")
@same_origin
@admin_only
def theme_put():
    body = request.get_json(force=True) or {}
    try:
        if body.get("reset"):
            t = _facility.save_theme(dict(_facility.THEME_DEFAULT), uname())
        else:
            t = _facility.save_theme(body.get("theme") or {}, uname())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    log(uname(), "appearance", new=json.dumps(t, ensure_ascii=False)[:500])
    db().commit()
    return jsonify(ok=True, theme=t, css=_facility.theme_css(t))


@app.get("/api/theme/preview.css")
def theme_preview_css():
    """CSS for a theme that is not saved yet (Settings shows it live before saving)."""
    t = {**_facility.theme()}
    for k in t:
        if k in request.args:
            t[k] = request.args[k]
    try:
        t2 = _facility.THEME_DEFAULT | t
        css = _facility.theme_css({**t2, "radius": int(float(t2["radius"])), "heading_scale": float(t2["heading_scale"]),
                                   "heading_weight": int(float(t2["heading_weight"])), "text_size": int(float(t2["text_size"]))})
    except Exception as exc:
        return Response(f"/* {exc} */", mimetype="text/css")
    return Response(css, mimetype="text/css")
