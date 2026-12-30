"""The facility this installation serves: name, logo, plan.

Kept in the Bahmni configuration folder (openmrs/apps/facility/facility.json) so every page can
fetch it: Bahmni's login and home pages, the help guide, the training hub, this portal and every PDF.
One installation = one hospital or clinic; a new site only fills in its own facility file.
"""
import json
import os
import shutil
import time

CONFIG = os.environ.get("CONFIG_DIR", "/config")
DIR = os.path.join(CONFIG, "openmrs", "apps", "facility")
PATH = os.path.join(DIR, "facility.json")
PLANS = os.environ.get("PLANS_FILE", "/product/plans.json")
WHITE_LABEL = os.path.join(CONFIG, "openmrs", "apps", "home", "whiteLabel.json")
EDITABLE = ("name", "name_am", "short_name", "address", "city", "region", "phone", "email")
ALL_FEATURES = {"guide", "languages", "patient_details", "record_pdf", "staff_profile", "backups", "billing", "prices",
                "finance", "sales", "stock", "staff_reports", "cbhi", "dictionary", "pacs"}
_cache = {"t": 0, "data": None}


def load():
    if time.time() - _cache["t"] < 30 and _cache["data"] is not None:
        return _cache["data"]
    try:
        with open(PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    _cache.update(t=time.time(), data=data)
    return data


def name(lang="en"):
    f = load()
    return (lang in ("am", "ti") and f.get("name_am")) or f.get("name") or "Hospital"


def features():
    """Features of the facility's plan. With no plan file or no plan set, everything is on."""
    plan = load().get("plan")
    try:
        with open(PLANS, encoding="utf-8") as fh:
            plans = json.load(fh)["plans"]
    except (OSError, ValueError, KeyError):
        return set(ALL_FEATURES)
    if not plan or plan not in plans:
        return set(ALL_FEATURES)
    return set(plans[plan]["features"])


def plan_label():
    plan = load().get("plan")
    try:
        with open(PLANS, encoding="utf-8") as fh:
            return json.load(fh)["plans"][plan]["label"]
    except (OSError, ValueError, KeyError, TypeError):
        return plan or ""


def save(values, user):
    data = dict(load())
    before = {k: data.get(k) for k in EDITABLE}
    for k in EDITABLE:
        if k in values:
            v = (values.get(k) or "").strip()
            if k == "name" and not v:
                raise ValueError("The facility name cannot be empty.")
            data[k] = v[:200]
    data["updated_by"], data["updated_at"] = user, time.strftime("%Y-%m-%d %H:%M")
    _write(data)
    update_white_label(data)
    return before, data


def _write(data):
    os.makedirs(DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o644)
    os.replace(tmp, PATH)
    _cache.update(t=0, data=None)


def save_logo(raw):
    """Store the logo as PNG (max 600 px wide) and point Bahmni's login and home pages at it."""
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(raw))
    img.load()
    if img.width > 600:
        img = img.resize((600, max(1, int(img.height * 600 / img.width))))
    os.makedirs(DIR, exist_ok=True)
    out = os.path.join(DIR, "logo.png")
    img.convert("RGBA").save(out + ".tmp", "PNG")
    os.chmod(out + ".tmp", 0o644)
    os.replace(out + ".tmp", out)
    data = dict(load())
    data["logo"] = f"/bahmni_config/openmrs/apps/facility/logo.png?v={int(time.time())}"
    _write(data)
    update_white_label(data)
    return data["logo"]


def logo_path():
    p = os.path.join(DIR, "logo.png")
    return p if os.path.exists(p) else None


def update_white_label(data):
    """Bahmni's login and home pages read their name and logo from whiteLabel.json."""
    try:
        with open(WHITE_LABEL, encoding="utf-8") as fh:
            wl = json.load(fh)
    except (OSError, ValueError):
        return
    if not os.path.exists(WHITE_LABEL + ".before-facility"):
        shutil.copy2(WHITE_LABEL, WHITE_LABEL + ".before-facility")
    home = wl.setdefault("homePage", {})
    home["header_text"] = f"<b>{data.get('name', '')}</b>" + (f"<br />{data['name_am']}" if data.get("name_am") else "")
    if data.get("logo"):
        home["logo"] = data["logo"]
        wl.setdefault("loginPage", {})["logo"] = data["logo"]
    tmp = WHITE_LABEL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(wl, fh, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o644)
    os.replace(tmp, WHITE_LABEL)


# ------------------------------------------------------------ staff photos
PHOTOS = os.path.join(os.path.dirname(os.environ.get("DB_PATH", "/data/shone_portal.db")), "photos")


def save_photo(user_uuid, raw):
    from PIL import Image, ImageOps
    import io
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    img.thumbnail((400, 400))
    os.makedirs(PHOTOS, exist_ok=True)
    out = os.path.join(PHOTOS, f"{user_uuid}.jpg")
    img.convert("RGB").save(out + ".tmp", "JPEG", quality=85)
    os.replace(out + ".tmp", out)
    return out


def photo_file(user_uuid):
    p = os.path.join(PHOTOS, f"{user_uuid}.jpg")
    return p if os.path.exists(p) else None
