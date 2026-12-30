"""Staff accounts: list, add, edit, reset password, suspend, reactivate, delete.

Every call to OpenMRS is made with the signed-in admin's own session, so OpenMRS
applies that person's privileges and records them as the one who made the change.

Suspending keeps the account and its history: the password is replaced with one
nobody knows and the roles are taken away (and remembered), so that "Reactivate"
can give them back with a new temporary password. OpenMRS has no REST call that
brings back a "retired" user, which is why the portal does not retire.
"""
import json
import os
import re
import secrets
import string
import time

import requests

USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{1,49}$")
# Accounts Bahmni itself signs in with. Changing one breaks lab, billing or sync.
PROTECTED = {x.strip().lower() for x in os.environ.get(
    "PROTECTED_USERS", "admin,daemon,scheduler,superman,reporting,emr-system").split(",") if x.strip()}
PROTECTED |= {os.environ.get(k, "").lower() for k in ("PORTAL_SERVICE_USER", "OPENMRS_ATOMFEED_USER")} - {""}
HIDDEN_ROLES = {"Anonymous", "Authenticated"}

SCHEMA = """CREATE TABLE IF NOT EXISTS suspended(uuid TEXT PRIMARY KEY, username TEXT,
  roles TEXT, by_user TEXT, ts REAL)"""


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class OpenMRS:
    def __init__(self, base, cookie):
        self.base, self.headers = f"{base}/ws/rest/v1/", {"Cookie": cookie}

    def call(self, method, path, **kw):
        try:
            r = requests.request(method, self.base + path, headers=self.headers, timeout=30, **kw)
        except requests.RequestException:
            raise Refused("Bahmni is not answering. Try again in a minute.", 503)
        if not r.ok:
            try:
                err = r.json()["error"]
                detail = "; ".join(x["message"] for x in (err.get("fieldErrors") or {}).get("roles", [])) \
                    or err.get("message") or ""
            except (ValueError, KeyError, TypeError, AttributeError):
                detail = ""
            raise Refused(f"Bahmni refused this: {detail[:300] or r.status_code}", 403 if r.status_code in (401, 403) else 400)
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else {}

    def all(self, path, **params):
        out, start = [], 0
        while True:
            page = self.call("GET", path, params={**params, "limit": 100, "startIndex": start})
            out += page.get("results", [])
            if not any(x.get("rel") == "next" for x in page.get("links", [])):
                return out
            start += 100


def temporary_password():
    pools = (string.ascii_uppercase.replace("O", "").replace("I", ""),
             string.ascii_lowercase.replace("l", "").replace("o", ""), "23456789")
    chars = [secrets.choice(p) for p in pools] + [secrets.choice("".join(pools)) for _ in range(9)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _name(u):
    return (u.get("username") or u.get("systemId") or "").lower()


def _suspended(u):
    return str((u.get("userProperties") or {}).get("shoneSuspended", "")).lower() == "true"


def _deleted(u):
    return str((u.get("userProperties") or {}).get("shoneDeleted", "")).lower() == "true"


def _attrs(provider, kind):
    for a in (provider or {}).get("attributes") or []:
        if not a.get("voided") and (a.get("attributeType") or {}).get("display") == kind:
            yield a


def _location_name(a):
    v = a.get("value")
    return v.get("display") or v.get("name") if isinstance(v, dict) else v


def _providers(om):
    out = {}
    for p in om.all("provider", v="full"):
        person = (p.get("person") or {}).get("uuid")
        if person and not p.get("retired"):
            out.setdefault(person, p)
    return out


def _row(u, provider, kept):
    person = u.get("person") or {}
    status = ("deleted" if _deleted(u) else "disabled" if u.get("retired")
              else "suspended" if _suspended(u) else "active")
    roles = kept if status in ("suspended", "deleted") and kept is not None else [r["display"] for r in u.get("roles") or []]
    return {"uuid": u["uuid"], "username": u.get("username") or u.get("systemId") or "",
            "name": (person.get("display") or "").strip(), "person": person.get("uuid"),
            "gender": person.get("gender") or "", "roles": sorted(r for r in roles if r not in HIDDEN_ROLES),
            "status": status, "protected": _name(u) in PROTECTED,
            "departments": sorted(filter(None, (_location_name(a) for a in _attrs(provider, "Login Locations")))),
            "phone": next((a.get("value") for a in _attrs(provider, "Phone Number")), "")}


def overview(om, conn):
    conn.execute(SCHEMA)
    kept = {r[0]: json.loads(r[1]) for r in conn.execute("SELECT uuid, roles FROM suspended")}
    providers = _providers(om)
    users = [_row(u, providers.get((u.get("person") or {}).get("uuid")), kept.get(u["uuid"]))
             for u in om.all("user", v="full", includeAll="true") if _name(u) != "daemon" and not _deleted(u)]
    roles = sorted((r.get("name") or r.get("display") for r in om.all("role", v="default")),
                   key=lambda n: (not n.startswith("Shone"), n))
    locations = om.all("location", v="default", tag="Login Location") or om.all("location", v="default")
    return {"users": sorted(users, key=lambda u: u["username"].lower()),
            "roles": [r for r in roles if r not in HIDDEN_ROLES],
            "departments": sorted(x.get("name") or x.get("display") for x in locations)}


def _get(om, uuid, actor_uuid, allow_self=False):
    u = om.call("GET", f"user/{uuid}", params={"v": "full"})
    if _name(u) in PROTECTED:
        raise Refused("This is a system account that Bahmni needs. It cannot be changed here.", 403)
    if not allow_self and u["uuid"] == actor_uuid:
        raise Refused("You cannot do this to your own account.")
    return u


def _role_uuids(om, names):
    known = {r.get("name") or r.get("display"): r["uuid"] for r in om.all("role", v="default")}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise Refused(f"Unknown role: {', '.join(unknown)}")
    return [known[n] for n in names]


def _set_password(om, u, password):
    om.call("POST", f"password/{u['uuid']}", json={"newPassword": password})


def _set_properties(om, u, **changes):
    om.call("POST", f"user/{u['uuid']}", json={"userProperties": {**(u.get("userProperties") or {}), **changes}})


def _clean(data):
    given, family = (data.get("given_name") or "").strip(), (data.get("family_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not given or not family:
        raise Refused("First name and father's name are both needed.")
    if phone and not re.match(r"^\+?[0-9 ]{9,15}$", phone):
        raise Refused("Phone number should be 9 to 15 digits.")
    roles = sorted({str(r) for r in data.get("roles") or [] if r not in HIDDEN_ROLES})
    if not roles:
        raise Refused("Pick at least one role.")
    gender = data.get("gender") if data.get("gender") in ("F", "M") else "U"
    return given, family, gender, phone, roles, sorted({str(d) for d in data.get("departments") or []})


def _set_staff_record(om, person_uuid, username, departments, phone):
    """The provider record holds the departments a person may sign in to, and the phone."""
    provider = _providers(om).get(person_uuid)
    if not provider:
        made = om.call("POST", "provider", json={"person": person_uuid, "identifier": username})
        provider = om.call("GET", f"provider/{made['uuid']}", params={"v": "full"})
    types = {t.get("display") or t.get("name"): t["uuid"] for t in om.all("providerattributetype", v="default")}
    locations = {x.get("name") or x.get("display"): x["uuid"] for x in om.all("location", v="default")}
    base = f"provider/{provider['uuid']}/attribute"
    if "Login Locations" in types:
        have = {_location_name(a): a["uuid"] for a in _attrs(provider, "Login Locations")}
        for name, uuid in have.items():
            if name not in departments:
                om.call("DELETE", f"{base}/{uuid}")
        for name in departments:
            if name not in have and name in locations:
                om.call("POST", base, json={"attributeType": types["Login Locations"], "value": locations[name]})
    if "Phone Number" in types:
        old = next(_attrs(provider, "Phone Number"), None)
        if phone and (not old or old.get("value") != phone):
            om.call("POST", f"{base}/{old['uuid']}" if old else base,
                    json={"attributeType": types["Phone Number"], "value": phone})
        elif old and not phone:
            om.call("DELETE", f"{base}/{old['uuid']}")


def names(om, uuid):
    """First and father's name as stored, so editing never reshuffles them."""
    u = om.call("GET", f"user/{uuid}", params={"v": "full"})
    n = om.call("GET", f"person/{u['person']['uuid']}", params={"v": "full"}).get("preferredName") or {}
    return {"given_name": n.get("givenName") or "", "family_name": n.get("familyName") or ""}


def create(om, data):
    username = (data.get("username") or "").strip()
    if not USERNAME_RE.match(username):
        raise Refused("User name: 2 to 50 letters, numbers, dots, dashes or underscores, no spaces.")
    given, family, gender, phone, roles, departments = _clean(data)
    if any(_name(u) == username.lower() for u in om.all("user", q=username, v="full", includeAll="true")):
        raise Refused("That user name is already taken.")
    role_ids = _role_uuids(om, roles)
    person = om.call("POST", "person", json={"names": [{"givenName": given, "familyName": family}], "gender": gender})
    password = temporary_password()
    try:
        om.call("POST", "user", json={"username": username, "password": password, "person": person["uuid"],
                                      "roles": role_ids, "userProperties": {"forcePassword": "true"}})
    except Refused:
        try:  # do not leave a person behind with no account
            om.call("DELETE", f"person/{person['uuid']}", params={"purge": "true"})
        except Refused:
            pass
        raise
    result = {"username": username, "password": password}
    try:
        _set_staff_record(om, person["uuid"], username, departments, phone)
    except Refused as exc:
        result["warning"] = f"The account was made, but departments and phone were not saved. {exc}"
    return result


def update(om, uuid, data, actor_uuid):
    u = _get(om, uuid, actor_uuid, allow_self=True)
    if u.get("retired") or _suspended(u):
        raise Refused("Reactivate the account before editing it.")
    given, family, gender, phone, roles, departments = _clean(data)
    before = sorted(r["display"] for r in u.get("roles") or [] if r["display"] not in HIDDEN_ROLES)
    if roles != before:
        if u["uuid"] == actor_uuid:
            raise Refused("You cannot change your own roles. Ask another administrator.")
        om.call("POST", f"user/{uuid}", json={"roles": _role_uuids(om, roles)})
    person = om.call("GET", f"person/{u['person']['uuid']}", params={"v": "full"})
    name = person.get("preferredName") or {}
    if (name.get("givenName"), name.get("familyName")) != (given, family):
        om.call("POST", f"person/{person['uuid']}/name/{name['uuid']}", json={"givenName": given, "familyName": family})
    if person.get("gender") != gender:
        om.call("POST", f"person/{person['uuid']}", json={"gender": gender})
    _set_staff_record(om, person["uuid"], u.get("username"), departments, phone)
    return u.get("username"), before, roles


def reset_password(om, uuid, actor_uuid):
    u = _get(om, uuid, actor_uuid)
    if u.get("retired") or _suspended(u):
        raise Refused("Reactivate the account first; that gives a new password.")
    password = temporary_password()
    _set_password(om, u, password)
    _set_properties(om, u, forcePassword="true", lockoutTimestamp="", loginAttempts="0")
    return {"username": u.get("username"), "password": password}


def suspend(om, conn, uuid, actor_uuid, actor):
    u = _get(om, uuid, actor_uuid)
    if u.get("retired") or _suspended(u):
        raise Refused("This account is already stopped.")
    roles = [r["display"] for r in u.get("roles") or [] if r["display"] not in HIDDEN_ROLES]
    conn.execute(SCHEMA)
    conn.execute("INSERT OR REPLACE INTO suspended VALUES(?,?,?,?,?)",
                 (uuid, u.get("username"), json.dumps(roles), actor, time.time()))
    conn.commit()  # remember the roles before anything is taken away
    _set_password(om, u, temporary_password())  # never shown to anyone
    _set_properties(om, u, shoneSuspended="true")
    om.call("POST", f"user/{uuid}", json={"roles": []})
    return u.get("username"), roles


def reactivate(om, conn, uuid, actor_uuid):
    u = _get(om, uuid, actor_uuid)
    if u.get("retired"):
        raise Refused("This account was disabled inside OpenMRS. It has to be restored there.")
    if not _suspended(u):
        raise Refused("This account is not suspended.")
    conn.execute(SCHEMA)
    row = conn.execute("SELECT roles FROM suspended WHERE uuid=?", (uuid,)).fetchone()
    roles = json.loads(row[0]) if row else []
    if roles:
        om.call("POST", f"user/{uuid}", json={"roles": _role_uuids(om, roles)})
    password = temporary_password()
    _set_password(om, u, password)
    _set_properties(om, u, shoneSuspended="false", shoneDeleted="false", forcePassword="true", lockoutTimestamp="", loginAttempts="0")
    conn.execute("DELETE FROM suspended WHERE uuid=?", (uuid,))
    out = {"username": u.get("username"), "password": password}
    if not roles:
        out["warning"] = "Their earlier roles were not found. Edit the account and pick roles."
    return out


def delete(om, conn, uuid, actor_uuid, actor):
    """Soft delete: the account stops working and moves to the recycle bin."""
    u = _get(om, uuid, actor_uuid)
    if u.get("retired"):
        raise Refused("This account is disabled inside OpenMRS already.")
    if _deleted(u):
        raise Refused("This account is already in the recycle bin.")
    if not _suspended(u):
        suspend(om, conn, uuid, actor_uuid, actor)
        u = _get(om, uuid, actor_uuid)
    _set_properties(om, u, shoneDeleted="true")
    return u.get("username")


def erase(om, conn, uuid, actor_uuid):
    """Remove for good. Only an account that is already in the recycle bin."""
    u = _get(om, uuid, actor_uuid)
    if not _deleted(u):
        raise Refused("Only an account that is in the recycle bin can be erased.", 409)
    provider = _providers(om).get((u.get("person") or {}).get("uuid"))
    try:
        om.call("DELETE", f"user/{uuid}", params={"purge": "true"})
    except Refused as exc:
        if exc.status != 400:
            raise
        raise Refused("This person has recorded work in Bahmni, so the account cannot be erased without "
                      "damaging patient records. It stays in the recycle bin, unable to sign in.", 409)
    if provider:
        try:
            om.call("DELETE", f"provider/{provider['uuid']}", params={"reason": "account erased"})
        except Refused:
            pass
    conn.execute(SCHEMA)
    conn.execute("DELETE FROM suspended WHERE uuid=?", (uuid,))
    return u.get("username")
