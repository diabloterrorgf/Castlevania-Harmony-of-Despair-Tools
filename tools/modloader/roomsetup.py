"""What the players of a room are told about each other's setups (their chapters and game mods), in words, and how it is sent:
forkroom.py on the PC, phone_room.py on Android. It was part of steamtunnel.py, the rooms for HarmonyRecomp v0.6.0, which are gone."""
import hashlib
import json
import re
import sys

# Information only, never a block (the user's rule: HoD's networking doesn't need the same mods). Each player's Mod
# Loader sends their set code and a short summary to the others (forkroom.py); the Online window says how they differ.
SETUP_MAX = 6000   # bytes of summary JSON
SETUP_EVERY = 120.0        # s between looks at this player's own setup while in a room (installs can change it)
LIST_CHECK_EVERY = 10.0    # s: a host list arriving more often than this waits (each check reads the setup)
ASK_COOLDOWN = 30.0        # s between a player's asks for the files that the host acts on
CHARS_MOST, CHAR_IDS = 4, (12, 15)   # (the character seats, hodlib/charseats.py)
UUID32 = re.compile(r"^[0-9a-f]{32}\Z")
TITLE_CUT = 32


def _short(s):
    return str(s or "")[:12]


def setup_summary(chapters, game_mods):
    """{"c": [[chapter, hash, title]], "m": [[id, hash, title]]}: the chapters and the same-set game mods (those that
    change online play), with short hashes (a game mod's covers its chosen options too)."""
    cs = sorted([int(c["chapter"]), _short(c.get("level_sha256") or c.get("content_sha256") or c.get("game_sha256")), str(c.get("title") or "")[:TITLE_CUT]]
                for c in chapters)
    ms = []
    for g in game_mods:
        if g.get("online", "same-set") != "same-set":
            continue
        opts = json.dumps(sorted([str(k), str(v)] for k, v in (g.get("options") or {}).items()))
        h = hashlib.sha256((str(g.get("sha256") or "") + opts).encode()).hexdigest()
        ms.append([str(g.get("id") or "")[:64], _short(h), str(g.get("title") or "")[:TITLE_CUT]])
    ch = sorted([str(u).replace("-", "").lower(), int(seat), str(n or "")[:TITLE_CUT]]
                for g in game_mods for u, seat, n in g.get("_chars") or [])[:CHARS_MOST]
    out = {"c": cs, "m": sorted(ms), "ch": ch}   # (ch: the seated characters [[uuid32, id, name]]; an older Mod
    # Loader sends none, and its players get no character mark)
    plain = sorted([int(c["chapter"]), _short(c.get("_level_plain") or c["_plain"])] for c in chapters if c.get("_plain"))
    if plain:   # (p: the chapters with settings, levelsettings.py, [[chapter, its hash without them]]: what differs can
        out["p"] = plain[:200]   # then be said; an older Mod Loader drops it and says "different levels")
    while len(json.dumps(out, separators=(",", ":"))) > SETUP_MAX and (out["c"] or out["m"]):
        (out["c"] if len(out["c"]) >= len(out["m"]) else out["m"]).pop()   # (huge setups: the rest goes unsaid)
    # (id: which level each chapter is, [[chapter, start of its uuid]]: the set code leaves uuids out, identity_lines. An
    # older Mod Loader drops it; left out where it doesn't fit)
    ids = sorted([int(c["chapter"]), str(c["_uuid"]).replace("-", "").lower()[:12]] for c in chapters if c.get("_uuid"))[:200]
    if ids and len(json.dumps(dict(out, id=ids), separators=(",", ":"))) <= SETUP_MAX:
        out["id"] = ids
    return out


def read_summary(text):
    """A player's summary from a room, or None when missing or malformed (their bytes are not trusted)."""
    try:
        v = json.loads(text) if text and len(text) <= 2 * SETUP_MAX else None
        cs = [[int(c), str(h)[:12], str(t)[:TITLE_CUT]] for c, h, t in v["c"][:200]]
        ms = [[str(i)[:64], str(h)[:12], str(t)[:TITLE_CUT]] for i, h, t in v["m"][:200]]
        if not all(1 <= c[0] <= 999 for c in cs):
            return None
        ch = None
        try:   # (bad character data drops only the character marks, not the setup differences)
            if isinstance(v.get("ch"), list):
                ch = [[u, seat, str(n)[:TITLE_CUT]] for u, seat, n in v["ch"][:CHARS_MOST]]
                if not all(isinstance(c[0], str) and UUID32.match(c[0]) and type(c[1]) is int and
                           CHAR_IDS[0] <= c[1] <= CHAR_IDS[1] for c in ch):
                    ch = None
        except Exception:  # noqa: BLE001
            ch = None
        out = {"c": cs, "m": ms, "ch": ch}
        try:
            if v.get("p"):
                out["p"] = [[int(c), str(h)[:12]] for c, h in v["p"][:200]]
        except Exception:  # noqa: BLE001  (as bad character data)
            pass
        try:
            if v.get("id"):
                out["id"] = [[int(c), str(u)[:12]] for c, u in v["id"][:200]]
        except Exception:  # noqa: BLE001
            pass
        return out
    except Exception:  # noqa: BLE001  (anything malformed: inf, deep nesting, wrong shapes)
        return None


def _list(items, more_after=3):
    items = list(items)
    return ", ".join(items[:more_after]) + (" and %d more" % (len(items) - more_after) if len(items) > more_after else "")


def char_lines(mine, theirs):
    """The room's "a character you don't have" mark: the other player's new characters that this player's game hasn't got, in
    words ([] when none, or when either side's summary has no character data: an older Mod Loader). OpenHoD goes by UUID, so a
    character both have is itself at any id, and a missing one is Axe Armor (docs/research/F7_ONLINE.md 5.3)."""
    a, b = (mine or {}).get("ch"), (theirs or {}).get("ch")
    if a is None or b is None:
        return []
    here = {c[0] for c in a}
    return ["has a character you don't have: %s; you see Axe Armor in its place" % (name or u[:8]) for u, _seat, name in b if u not in here]


OTHER_COPY = "the same files, but as another copy of the level (it was given an identity of its own): script messages and " \
             "enemies named by UUID don't match"


def identity_lines(mine, theirs):
    """The chapters whose files are the same on both sides but whose level UUID isn't, in words ([] for none): a copy that was
    given an identity of its own. The set code leaves UUIDs out, but OpenHoD's level scripts go by them."""
    ca, cb = {c[0]: c for c in mine["c"]}, {c[0]: c for c in theirs["c"]}
    ia, ib = dict(mine.get("id") or []), dict(theirs.get("id") or [])
    ns = ["chapter %d (%s)" % (n, ca[n][2] or "?") for n in sorted(ca)
          if n in cb and ca[n][1] == cb[n][1] and n in ia and n in ib and ia[n] != ib[n]]
    return ["%s: %s" % (_list(ns), OTHER_COPY)] if ns else []


def setup_diff(mine, theirs):
    """What differs, in words, from this player's side ([] when the same)."""
    out = []
    a, b = {m[0]: m for m in mine["m"]}, {m[0]: m for m in theirs["m"]}
    only_them = [b[i][2] or i for i in sorted(b) if i not in a]
    only_me = [a[i][2] or i for i in sorted(a) if i not in b]
    other = [a[i][2] or i for i in sorted(a) if i in b and a[i][1] != b[i][1]]
    if only_them:
        out.append("you don't have " + _list(only_them))
    if only_me:
        out.append("they don't have " + _list(only_me))
    if other:
        out.append("a different version or settings of " + _list(other))
    ca, cb = {c[0]: c for c in mine["c"]}, {c[0]: c for c in theirs["c"]}
    pa, pb = dict(mine.get("p") or []), dict(theirs.get("p") or [])   # (the same files, but other settings)
    same = [n for n in sorted(ca) if n in cb and ca[n][1] != cb[n][1] and pa.get(n, ca[n][1]) == pb.get(n, cb[n][1])]
    diff = ["chapter %d (theirs: %s)" % (n, cb[n][2] or "?") for n in sorted(ca)
            if n in cb and ca[n][1] != cb[n][1] and n not in same]
    named = lambda c: "chapter %d" % c[0] + (" (%s)" % c[2] if c[2] else "")   # noqa: E731
    gone = [named(cb[n]) for n in sorted(cb) if n not in ca]
    extra = [named(ca[n]) for n in sorted(ca) if n not in cb]
    if diff:
        out.append("different levels at " + _list(diff))
    if same:   # (an older Mod Loader counts no settings: its hash is then the plain one, whatever the level's are)
        out.append("the same level with other settings (time limit, boss rules and so on), or older tools on one side, at " +
                   _list(["chapter %d (theirs: %s)" % (n, cb[n][2] or "?") for n in same]))
    if gone:
        out.append("you don't have " + _list(gone))
    if extra:
        out.append("they don't have " + _list(extra))
    return out


def print_log(m):
    """The default log: print, never raising on a console that can't show a name (a CJK Steam name in cp1252)."""
    line = "[online] %s" % m
    try:
        print(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(enc, "replace").decode(enc, "replace"))
    except (OSError, ValueError, AttributeError):   # (no console)
        pass
