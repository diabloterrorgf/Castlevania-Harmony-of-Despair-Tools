"""The Overlay text setting (Settings > Overlay text): the font and size of the HoD proxy's three overlay texts.

The loader keeps the choice in config.json as "overlay_style": {"panel": {"font": "5x7", "pct": 100}, "collision": ...,
"ai": ...} and starts the game with HOD_OVERLAY_STYLE = "panel=<font>@<pct>;collision=<font>@<pct>;ai=<font>@<pct>",
holding only the parts that differ from the proxy's own defaults (the variable is left out when none does).
  panel     the script debug panel
  collision the Hitbox overlay's legend and collision labels
  ai        the Hitbox overlay's AI labels
"""

import math

VAR = "HOD_OVERLAY_STYLE"
STYLES = ("panel", "collision", "ai")
DEFAULTS = {"panel": ("Consolas", 125), "collision": ("Segoe UI", 150), "ai": ("Consolas", 125)}   # (the proxy's own, ovl_font.h)
# (value, label): the first three are the proxy's built-in pixel fonts, the rest Windows faces
FONTS = [("5x7", "Pixel 5x7"), ("5x7bold", "Pixel 5x7 bold"), ("outlined", "Outlined"), ("Consolas", "Consolas"),
         ("Lucida Console", "Lucida Console"), ("Segoe UI", "Segoe UI"), ("Segoe UI Bold", "Segoe UI Bold"), ("Arial", "Arial"),
         ("Courier New", "Courier New"), ("Tahoma", "Tahoma"), ("Verdana", "Verdana")]
FONT_NAMES = [f for f, _ in FONTS]
PCT_MIN, PCT_MAX = 50, 400


def default_style():
    return {k: {"font": f, "pct": p} for k, (f, p) in DEFAULTS.items()}


def _entry(key, v, strict):
    """One style's {"font", "pct"} checked: strict raises ValueError on a bad value, else a bad part is reset."""
    f0, p0 = DEFAULTS[key]
    if v is None:   # (a style left out: its default)
        return {"font": f0, "pct": p0}
    if not isinstance(v, dict):
        if strict:
            raise ValueError("the %s style must be {font, pct}" % key)
        return {"font": f0, "pct": p0}
    font, pct = v.get("font", f0), v.get("pct", p0)
    if font not in FONT_NAMES:
        if strict:
            raise ValueError("unknown font for %s: %r" % (key, font))
        font = f0
    whole = isinstance(pct, (int, float)) and not isinstance(pct, bool) and math.isfinite(pct) and pct == int(pct)
    if not whole:
        if strict:
            raise ValueError("the %s size must be a whole number of percent" % key)
        pct = p0
    pct = int(pct)
    if not PCT_MIN <= pct <= PCT_MAX:
        if strict:
            raise ValueError("the %s size must be %d to %d percent" % (key, PCT_MIN, PCT_MAX))
        pct = min(PCT_MAX, max(PCT_MIN, pct))
    return {"font": font, "pct": pct}


def validate(style):
    """A style from the page (all three keys, strict): -> the clean dict, or ValueError."""
    if not isinstance(style, dict):
        raise ValueError("the overlay text setting must be an object")
    return {k: _entry(k, style.get(k), True) for k in STYLES}


def clean(style):
    """A style read from config.json (never raises): unknown fonts reset to the default, sizes clamped."""
    style = style if isinstance(style, dict) else {}
    return {k: _entry(k, style.get(k), False) for k in STYLES}


def overlay_style_env(cfg):
    """HOD_OVERLAY_STYLE's value from a config dict (its "overlay_style"), or None when every style is the default."""
    style = clean((cfg or {}).get("overlay_style"))
    parts = []
    for k in STYLES:
        e = style[k]
        if (e["font"], e["pct"]) != DEFAULTS[k]:
            parts.append("%s=%s@%d" % (k, e["font"], e["pct"]))
    return ";".join(parts) or None
