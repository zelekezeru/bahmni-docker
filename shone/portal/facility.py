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
EDITABLE = ("system_name", "name", "name_am", "short_name", "address", "city", "region", "phone", "email")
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


def system_name():
    """What staff see wherever the software used to name itself. Falls back to the facility name."""
    return load().get("system_name") or name()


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


def set_desk_defaults(language, paper, width, user):
    """The language and paper the queue slip uses unless a computer chooses its own."""
    data = dict(load())
    data.update(slip_language=language, slip_paper=paper, slip_width=width,
                updated_by=user, updated_at=time.strftime("%Y-%m-%d %H:%M"))
    _write(data)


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
    wl.pop("helpLink", None)  # the footer link to the software maker's website
    home["header_text"] = f"<b>{data.get('system_name') or data.get('name', '')}</b>" + (f"<br />{data['name_am']}" if data.get("name_am") else "")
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


# ------------------------------------------------------------ appearance
import re as _re

THEME_DEFAULT = {
    "primary": "#1C2340", "accent": "#E9A800", "background": "#F7F8FC", "surface": "#FFFFFF", "text": "#1C2340",
    "success": "#2F7D5C", "danger": "#B8432F",
    "dark_background": "#11152A", "dark_surface": "#1A2038", "dark_text": "#E8EAF3", "dark_primary": "#8FA2FF",
    "button_shape": "rounded", "button_style": "filled", "radius": 9, "heading_scale": 1.0, "heading_weight": 700,
    "text_size": 15, "default_mode": "light",
}
THEME_PRESETS = {
    "ink-daisy": {"primary": "#1C2340", "accent": "#E9A800", "background": "#F7F8FC", "surface": "#FFFFFF", "text": "#1C2340"},
    "forest": {"primary": "#1F4D3A", "accent": "#C9A227", "background": "#F5F7F4", "surface": "#FFFFFF", "text": "#1B2A22"},
    "highland-sky": {"primary": "#1F5F9E", "accent": "#F28C28", "background": "#F4F8FC", "surface": "#FFFFFF", "text": "#16263A"},
    "coffee": {"primary": "#4A2E22", "accent": "#D9A441", "background": "#FAF6F1", "surface": "#FFFFFF", "text": "#2B1D16"},
}
_HEX = _re.compile(r"^#[0-9A-Fa-f]{6}$")
_CHOICES = {"button_shape": ("rounded", "square", "pill"), "button_style": ("filled", "outline", "soft"),
            "default_mode": ("light", "dark", "auto")}
_NUMBERS = {"radius": (0, 24), "heading_scale": (0.8, 1.5), "heading_weight": (400, 800), "text_size": (13, 19)}


def theme():
    return {**THEME_DEFAULT, **(load().get("theme") or {})}


def _mix(hex1, hex2, t):
    a = [int(hex1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def _readable_on(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#FFFFFF" if lum < 0.6 else "#11152A"


def save_theme(values, user):
    t = theme()
    for k, v in (values or {}).items():
        if k not in THEME_DEFAULT:
            continue
        if isinstance(THEME_DEFAULT[k], str) and THEME_DEFAULT[k].startswith("#"):
            if not isinstance(v, str) or not _HEX.match(v):
                raise ValueError(f"{k}: use a colour like #1C2340")
            t[k] = v.upper()
        elif k in _CHOICES:
            if v not in _CHOICES[k]:
                raise ValueError(f"{k}: choose one of {', '.join(_CHOICES[k])}")
            t[k] = v
        elif k in _NUMBERS:
            lo, hi = _NUMBERS[k]
            try:
                n = float(v)
            except (TypeError, ValueError):
                raise ValueError(f"{k}: must be a number")
            t[k] = max(lo, min(hi, n)) if k == "heading_scale" else int(max(lo, min(hi, n)))
    data = dict(load())
    data["theme"] = t
    data["theme_updated_by"], data["theme_updated_at"] = user, time.strftime("%Y-%m-%d %H:%M")
    _write(data)
    write_theme_css(t)
    return t


def theme_css(t):
    radius = {"square": 2, "pill": 999}.get(t["button_shape"], t["radius"])
    on_primary = _readable_on(t["primary"])
    btn = {"filled": (t["primary"], on_primary, t["primary"]),
           "outline": ("transparent", t["primary"], t["primary"]),
           "soft": (_mix(t["primary"], "#FFFFFF", .86), t["primary"], "transparent")}[t["button_style"]]
    dbtn = {"filled": (t["dark_primary"], _readable_on(t["dark_primary"]), t["dark_primary"]),
            "outline": ("transparent", t["dark_primary"], t["dark_primary"]),
            "soft": (_mix(t["dark_primary"], t["dark_surface"], .8), t["dark_primary"], "transparent")}[t["button_style"]]

    def block(ink, accent, bg, surface, text, b):
        muted = _mix(text, bg, .38)
        line = _mix(text, bg, .86)
        return (f"--t-ink:{ink};--t-accent:{accent};--t-accent-tint:{_mix(accent, surface, .84)};--t-bg:{bg};--t-surface:{surface};"
                f"--t-text:{text};--t-muted:{muted};--t-line:{line};--t-good:{t['success']};--t-alert:{t['danger']};"
                f"--t-btn-bg:{b[0]};--t-btn-fg:{b[1]};--t-btn-border:{b[2]};--t-btn-radius:{radius}px;--t-radius:{t['radius']}px;"
                f"--t-head-scale:{t['heading_scale']};--t-head-weight:{int(t['heading_weight'])};--t-text-size:{int(t['text_size'])}px;"
                f"--shone-primary:{ink};--shone-primary-dark:{_mix(ink, '#000000', .25)};--shone-primary-soft:{_mix(accent, surface, .84)};"
                f"--shone-accent:{t['success']};--shone-danger:{t['danger']};--shone-bg:{bg};--shone-card:{surface};"
                f"--shone-border:{line};--shone-text:{text};--shone-muted:{muted};--shone-radius:{t['radius']}px;")
    light = block(t["primary"], t["accent"], t["background"], t["surface"], t["text"], btn)
    dark = block(t["dark_primary"], t["accent"], t["dark_background"], t["dark_surface"], t["dark_text"], dbtn)
    auto = "" if t["default_mode"] != "auto" else \
        f"@media (prefers-color-scheme:dark){{html:not([data-shg-mode=light]){{{dark}color-scheme:dark}}}}\n"
    default_dark = f"html:not([data-shg-mode=light]){{{dark}color-scheme:dark}}\n" if t["default_mode"] == "dark" else ""
    return (f"/* Made by the EMR Portal (Settings > Appearance). Do not edit by hand. */\n"
            f":root{{{light}}}\n{default_dark}{auto}html[data-shg-mode=dark]{{{dark}color-scheme:dark}}\n")


def write_theme_css(t=None):
    os.makedirs(DIR, exist_ok=True)
    out = os.path.join(DIR, "theme-vars.css")
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(theme_css(t or theme()))
    os.chmod(out + ".tmp", 0o644)
    os.replace(out + ".tmp", out)
    return out
