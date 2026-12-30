"""The network conditions of a kit's tunnel launch (hs_mi.py, instances.tunnel): the profile's format and its check. The tunnel itself
was the Mod Loader's (steamtunnel.py, netem.py) for HarmonyRecomp v0.6.0 and left it on 2026-12-26: only a kit copy with an older
Mod Loader still has it.

The profile file (JSON), reread whenever it changes (a test switches conditions without restarting anything):

  {"seed": 1,
   "default": {"delay_ms": 50, "jitter_ms": 30, "loss": 0.05, "dup": 0.0, "reorder": 0.0, "reorder_ms": 40,
               "resend_ms": 0, "outage_at_s": 10, "outage_s": 2, "gentle_hold_ms": 2000},
   "links": {"1>2": {...}, "2>1": {...}}}

delay_ms is one way (a round trip is twice it). resend_ms 0 means 2 x delay_ms + 20. outage_at_s counts from when the
file was (re)read; outage_s 0 means none. A link's own entry replaces the default for that link, key by key. A bad
file is ignored (conditions off) and logged once per change.
"""
KEYS = {"delay_ms": (0, 5000), "jitter_ms": (0, 5000), "loss": (0.0, 1.0), "dup": (0.0, 1.0), "reorder": (0.0, 1.0),
        "reorder_ms": (0, 5000), "resend_ms": (0, 10000), "outage_at_s": (0, 86400), "outage_s": (0, 3600),
        "gentle_hold_ms": (0, 60000)}
DEFAULTS = {"delay_ms": 0, "jitter_ms": 0, "loss": 0.0, "dup": 0.0, "reorder": 0.0, "reorder_ms": 40, "resend_ms": 0,
            "outage_at_s": 0, "outage_s": 0, "gentle_hold_ms": 2000}


class ProfileError(ValueError):
    pass


def parse_profile(obj):
    """A profile's JSON value -> {"seed": int, "default": {key: value}, "links": {(s, t): {key: value}}}."""
    if not isinstance(obj, dict):
        raise ProfileError("the profile is not a JSON object")

    def cond(v, what, base):
        if not isinstance(v, dict):
            raise ProfileError("%s is not an object" % what)
        out = dict(base)
        for k, x in v.items():
            if k not in KEYS:
                raise ProfileError("%s: unknown key %r" % (what, k))
            lo, hi = KEYS[k]
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
                raise ProfileError("%s: %s must be a number from %s to %s" % (what, k, lo, hi))
            out[k] = x
        return out

    seed = obj.get("seed", 1)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ProfileError("seed must be a whole number")
    default = cond(obj.get("default", {}), "default", DEFAULTS)
    links = {}
    for key, v in (obj.get("links") or {}).items():
        try:
            s, t = (int(x) for x in str(key).split(">"))
        except ValueError:
            raise ProfileError("link %r is not \"source>target\" (slots)" % key) from None
        links[(s, t)] = cond(v, "link %s" % key, default)
    return {"seed": seed, "default": default, "links": links}
