"""The Mod Loader's conflict view: which game mods that are on touch the same things, pair by pair, and, where the
loader already decides it, who wins. Informational only: it never blocks Start or Install and never touches online
play (the loader's own checks, which do refuse some pairs, are named as such: "refused").

Everything comes from what the loader already reads and builds; nothing is guessed:

  game files    hodmod.Stack.by: every file a mod that is on makes, with the mods that change it in load order. The
                file is made top first, each mod's step building on what the ones above it left (Stack.layered: every
                step composes), so the game reads the file as the lowest of them leaves it (a carried whole file below
                another mod's change is refused by the check itself: "put it above")
  memory        guest-module writes of the mods that are on (their plans: this family and their options), to
                overlapping bytes of one module: the session
                applies the mods in load order and every write checks the bytes it expects first, so the upper one goes
                in and the lower one's guard finds them changed (unless it expects the very value written)
  touches       manifest "touches", "conflicts_with" (and legacy "conflicts"): hodmod.conflicts refuses such a pair
  item tables   itemslots.declared_tables: one item index made by two mods (table_clashes: the upper keeps it, the
                lower can't be on)
                one item or character in two mods, one of them of format 2 (mod2check: the upper keeps it, the lower
                can't be on)
  skill rows, enemy slots, motions
                a behaviour mod's rows, enemy / shot clone slots and base-module motions (behaviourmod.row_clashes,
                enemy_clashes, motion_clashes: the upper keeps it, Start refuses the pair)
  enemy kits    cotmkit kit claims: one enemy module name or clone slot in two kits (the upper keeps it, the lower can't
                be on)
  proxy features
                one HoD proxy feature with settings or data from two mods (Mods.hub_settings / hub_data: shared
                features are merged, identical settings are one file, different ones make Start refuse the pair)
  engine kinds  collision shapes' legacy codes, warp-mirror tags, menu icons and labels (kinds.merge: identical rows
                kept once, different ones make Start refuse the pair)
  characters    two mods preferring one character id 12-15 (charseats: the seats this start gives them)
  character hosts
                two mods putting a character on the same built-in host template (each gets its own build per seat)
  music packs   installed music packs that carry a track with the same cue name (the loader does not choose between
                them: which one the game plays is not known to it)

Chapters (.hodchapter) never share a chapter or package number (the loader gives each its own), and a chapter's music
zones belong to its own stages, so chapters have no pairs here.
"""
import json

from hodlib import behaviourmod, cotmkit, hodmod, identity, itemslots, kinds, mod2check

KINDS = ("files", "memory", "touches", "items", "rows", "enemies", "motions", "kits", "features", "engine-kinds",
         "characters", "hosts", "music")
LABEL = {"files": "game file", "memory": "memory", "touches": "declared", "items": "item table",
         "rows": "skill row", "enemies": "enemy slot", "motions": "motion", "kits": "enemy kit",
         "features": "HoD proxy feature", "engine-kinds": "engine kind", "characters": "character id",
         "hosts": "character host", "music": "music track"}


def _plan(m):
    return (m.get("check") or {}).get("plan") or {}


def _active(mods):
    """The mods Start applies (hodmods.Mods.active): on, fitting, with a plan."""
    return [m for m in mods if m.get("enabled") and not m.get("broken") and m.get("status") in ("compatible", "potential")
            and _plan(m)]


def _enabled(mods):
    return [m for m in mods if m.get("enabled") and not m.get("broken") and m.get("patch") is not None]


class _Pairs:
    """Pairs keyed by (upper id, lower id) in load order, each with its overlaps."""

    def __init__(self, mods):
        self.rank = {m["id"]: i for i, m in enumerate(mods)}
        self.title = {m["id"]: m.get("title") or m["id"] for m in mods}
        self.out = {}

    def add(self, a, b, kind, what, winner=None, refused=False):
        if a == b or a not in self.rank or b not in self.rank:
            return
        if self.rank[a] > self.rank[b]:
            a, b = b, a
        p = self.out.setdefault((a, b), {"a": a, "b": b, "titles": [self.title[a], self.title[b]], "items": []})
        item = {"kind": kind, "label": LABEL[kind], "what": what, "winner": winner, "refused": bool(refused)}
        if item not in p["items"]:
            p["items"].append(item)

    def result(self):
        pairs = sorted(self.out.values(), key=lambda p: (self.rank[p["a"]], self.rank[p["b"]]))
        for p in pairs:
            p["items"].sort(key=lambda i: (KINDS.index(i["kind"]), i["what"]))
            p["refused"] = any(i["refused"] for i in p["items"])
        return pairs


# ---------------------------------------------------------------- each kind
def _files(P, act, stack):
    by = getattr(stack, "by", None) or {}
    active = {m["id"]: m for m in act}
    for target in sorted(by):
        ids = [i for i in by[target] if i in active]
        if len(ids) < 2:
            continue
        layered = bool(getattr(stack, "layered", lambda t: False)(target))
        what = target
        try:
            table = behaviourmod._table_kind(target)
            if table:
                what = "%s (%s table)" % (target, getattr(table, "name", None) or str(table))
        except Exception:  # noqa: BLE001  (a path the item tables don't know: a plain game file)
            pass
        last = ids[-1]
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                a, b = ids[x], ids[y]
                if layered:
                    win = "both: made in load order, %s's step builds on %s's version" % (P.title[b], P.title[a])
                else:   # (a carried whole file below another mod's change is refused by the check: "put it above")
                    win = "made in load order, top first, each mod building on the file the ones above it left: the " \
                          "game reads the version %s (the lowest of the %d) leaves" % (P.title[last], len(ids))
                P.add(a, b, "files", what, win)


def _guest_ranges(m):
    """The guest-module writes the session applies for this mod (its plan: this game's family and its options only)
    -> [(module, address, length)]."""
    out = []
    for mod, groups in (_plan(m).get("modules") or {}).items():
        for g in groups or []:
            for _wid, addr, expect, _value in g.get("writes") or []:
                out.append((str(mod).lower(), str(mod), int(addr), max(1, len(expect or b""))))
    return out


def _memory(P, act):
    rs = [(m, _guest_ranges(m)) for m in act]
    for x in range(len(rs)):
        for y in range(x + 1, len(rs)):
            (ma, ra), (mb, rb) = rs[x], rs[y]
            hits = sorted({(name, max(r1, r2)) for k1, name, r1, n1 in ra for k2, _n, r2, n2 in rb
                           if k1 == k2 and r1 < r2 + n2 and r2 < r1 + n1})
            for name, at in hits:
                P.add(ma["id"], mb["id"], "memory", "%s at 0x%08X" % (name, at),
                      "%s goes in first (load order); %s's write checks those bytes first and is left out when they "
                      "changed" % (P.title[ma["id"]], P.title[mb["id"]]))


def _touches(P, on):
    by_uuid = {m["patch"].uuid: m for m in on}
    ids = {m["id"] for m in on}
    for x in range(len(on)):
        for y in range(x + 1, len(on)):
            a, b = on[x], on[y]
            for t in sorted(set(a["patch"].m.get("touches") or []) & set(b["patch"].m.get("touches") or [])):
                P.add(a["id"], b["id"], "touches", "both say they change %s" % t,
                      "the loader doesn't let both be on (Install and Start refuse)", True)
    for m in on:
        cw = m["patch"].m.get("conflicts_with")
        if cw is not None:
            for c in cw:
                o = by_uuid.get(c.get("uuid"))
                if o is not None:
                    P.add(m["id"], o["id"], "touches", "%s says it can't be on together with %s" % (
                        P.title[m["id"]], P.title[o["id"]]), "the loader doesn't let both be on (Install and Start "
                                                              "refuse)", True)
        elif identity.legacy_allowed():
            for c in m["patch"].m.get("conflicts") or []:
                if c in ids:
                    P.add(m["id"], c, "touches", "%s says it can't be on together with %s" % (P.title[m["id"]], P.title[c]),
                          "the loader doesn't let both be on (Install and Start refuse)", True)


def _items(P, on):
    tabs = []
    for m in on:
        try:
            tabs.append((m, itemslots.declared_tables(m["patch"].m, None)))
        except Exception:  # noqa: BLE001  (a manifest the item tables can't read: its own status says why)
            tabs.append((m, []))
    for x in range(len(tabs)):
        for y in range(x + 1, len(tabs)):
            (ma, ta), (mb, tb) = tabs[x], tabs[y]
            for k1, f1, c1, _t1 in ta:
                for k2, f2, c2, _t2 in tb:
                    lo, hi = max(f1, f2), min(f1 + c1, f2 + c2)
                    if k1 == k2 and lo < hi:
                        P.add(ma["id"], mb["id"], "items", "%s index %s" % (k1, lo if hi - lo == 1 else "%d-%d" % (
                            lo, hi - 1)), "%s keeps it (upper in the list); %s can't be on" % (
                            P.title[ma["id"]], P.title[mb["id"]]), True)


def _format2(P, on, act):
    """Pairs with a format 2 mod: one item or character in both, and two drawings for one slot of a game character."""
    ids = {m["id"] for m in act}
    for x in range(len(on)):
        a = on[x]["patch"].m
        for y in range(x + 1, len(on)):
            b = on[y]["patch"].m
            if not (a.get("mod2") or b.get("mod2")) or on[x]["id"] not in ids:   # (a mod that can't be on keeps nothing)
                continue
            mine, other = mod2check.claimed(a), mod2check.claimed(b)
            for u in sorted(set(mine) & set(other)):
                P.add(on[x]["id"], on[y]["id"], "characters" if mine[u].startswith("character ") else "items",
                      "%s (one uuid)" % mine[u], "%s keeps it (upper in the list); %s can't be on" % (
                          P.title[on[x]["id"]], P.title[on[y]["id"]]), True)
            if a.get("mod2") and b.get("mod2") and on[y]["id"] in ids:
                icons = {(c.character, s) for c in a["mod2"].character_changes for s in c.slot_icons}
                for c in b["mod2"].character_changes:
                    for s in c.slot_icons:
                        if (c.character, s) in icons:
                            P.add(on[x]["id"], on[y]["id"], "engine-kinds", "menu icon %s for %s" % (s, c.character),
                                  "%s's is shown (lower in the list)" % P.title[on[y]["id"]])
                heads = {(c.character, s): t.langs for c in a["mod2"].character_changes for s, t in c.slot_names.items()}
                for c in b["mod2"].character_changes:
                    for s, t in c.slot_names.items():
                        if heads.get((c.character, s), t.langs) != t.langs:
                            P.add(on[x]["id"], on[y]["id"], "engine-kinds", "equipment list header %s for %s" % (s, c.character),
                                  "%s's is shown (lower in the list)" % P.title[on[y]["id"]])


def _behaviour(P, act):
    bh = [m for m in act if m["patch"].m.get("behaviour") and "behaviour" in (_plan(m).get("features") or [])]
    for x in range(len(bh)):
        for y in range(x + 1, len(bh)):
            a, b = bh[x], bh[y]
            pa, pb = _plan(a).get("behaviour") or {}, _plan(b).get("behaviour") or {}
            keep = "%s keeps it (upper in the list); Start refuses the pair" % P.title[a["id"]]
            ra = {(k, i) for k, i, _n in pa.get("rows") or []}
            for k, i in sorted(ra & {(k, i) for k, i, _n in pb.get("rows") or []}):
                P.add(a["id"], b["id"], "rows", "%s %d" % (behaviourmod.KIND_NAMES.get(k, "kind %d" % k), i), keep, True)
            ea = {e["slot"]: e for e in a["patch"].m["behaviour"].get("enemies") or [] if "slot" in e}
            for e in b["patch"].m["behaviour"].get("enemies") or []:
                if e.get("slot") in ea:
                    P.add(a["id"], b["id"], "enemies", "clone slot %08X (%s, %s)" % (
                        e["slot"], ea[e["slot"]].get("id"), e.get("id")), keep, True)
            ma = {(t, ac) for t, ac, _n in pa.get("motions") or []}
            for t, ac in sorted(ma & {(t, ac) for t, ac, _n in pb.get("motions") or []}):
                P.add(a["id"], b["id"], "motions", "%s motion %d" % (t, ac), keep, True)


def _kits(P, on):
    specs = []
    for m in on:
        try:
            s = cotmkit.spec_of(m["patch"].m, m.get("builtin"))
        except Exception:  # noqa: BLE001
            s = None
        if s is not None:
            specs.append((m, s))
    for x in range(len(specs)):
        for y in range(x + 1, len(specs)):
            (ma, sa), (mb, sb) = specs[x], specs[y]
            na = {n.lower(): (n, s) for n, s in sa.slots.items()}
            sl = {s: n for n, s in sa.slots.items()}
            for n, s in sorted(sb.slots.items()):
                if n.lower() in na or s in sl:
                    P.add(ma["id"], mb["id"], "kits", "enemy module %s (0x%08X)" % (n, s),
                          "%s keeps it (upper in the list); %s can't be on" % (P.title[ma["id"]], P.title[mb["id"]]),
                          True)


def _features(P, act):
    use = {}
    for m in act:
        plan, mine = _plan(m), set(_plan(m).get("features") or [])
        for f in m["patch"].m.get("features") or []:
            if f["id"] not in mine:
                continue
            st = (plan.get("settings") or {}).get(f["id"]) or f.get("settings") or {}
            data = (plan.get("feature_data") or {}).get(f["id"])
            if st or data:
                use.setdefault(f["id"], []).append((m["id"], st, data))
    for fid, rows in sorted(use.items()):
        for x in range(len(rows)):
            for y in range(x + 1, len(rows)):
                (a, sa, da), (b, sb, db) = rows[x], rows[y]
                if fid in hodmod.SHARED_FEATURES:
                    P.add(a, b, "features", fid, "merged: the proxy reads both mods' settings together")
                elif sa == sb and (da is None or db is None or da == db):
                    P.add(a, b, "features", fid, "the same settings: one copy")
                else:
                    P.add(a, b, "features", fid, "other settings or data: Start refuses the pair", True)


def _kind_keys(k):
    keys = {}
    for s in k.get("collision_shapes") or []:
        if s.get("default_code") is not None:
            keys[("code", s["default_code"])] = "legacy collision code 0x%02X" % s["default_code"]
    for t in k.get("gimmick_tags") or []:
        keys[("tag", t.get("gimmick"), t.get("tag"))] = "warp mirror tag %s %s" % (t.get("gimmick"), t.get("tag"))
    for ic in k.get("menu_icons") or []:
        for c in ic.get("characters") or []:
            c = json.dumps(c, sort_keys=True)
            keys[("icon", ic.get("slot"), c)] = "menu icon %s for character %s" % (ic.get("slot"), c)
    for lb in k.get("menu_labels") or []:
        for c in lb.get("characters") or []:
            c = json.dumps(c, sort_keys=True)
            keys[("label", lb.get("slot"), c)] = "equipment list header %s for character %s" % (lb.get("slot"), c)
    return keys


def _engine_kinds(P, act):
    ks = []
    for m in act:
        k = (m["patch"].m.get("behaviour") or {}).get("kinds")
        if not isinstance(k, dict) or not {"kinds", "behaviour"} & set(_plan(m).get("features") or []):
            continue
        icons = (_plan(m).get("behaviour") or {}).get("menu_icons")   # (characters resolved for this start)
        ks.append((m, dict(k, menu_icons=icons) if icons is not None else k))
    for x in range(len(ks)):
        for y in range(x + 1, len(ks)):
            (ma, ka), (mb, kb) = ks[x], ks[y]
            a_keys, b_keys = _kind_keys(ka), _kind_keys(kb)
            both = sorted(set(a_keys) & set(b_keys), key=str)
            if not both:
                continue
            try:
                kinds.merge([(ma["id"], ma["patch"].uuid, P.title[ma["id"]], ka),
                             (mb["id"], mb["patch"].uuid, P.title[mb["id"]], kb)])
                win, refused = "the same rows: kept once", False
            except kinds.KindsError:
                win, refused = "different rows: Start refuses the pair", True
            except Exception:  # noqa: BLE001  (rows not resolved yet: the start's own merge decides)
                win, refused = None, False
            for key in both:
                P.add(ma["id"], mb["id"], "engine-kinds", a_keys[key], win, refused)


def _characters(P, on, stack):
    seats = getattr(stack, "seats", None)
    at = getattr(seats, "at", None) or {}
    bench = getattr(seats, "bench", None) or {}
    want = []
    for m in on:
        for c in m["patch"].m.get("characters") or []:
            if c.get("seat") is not None:
                want.append((m, c))

    def where(c):
        u = c["uuid"]
        if u in at:
            return "id %d" % at[u]
        if u in bench:
            return "the bench"
        return "no id"

    for x in range(len(want)):
        for y in range(x + 1, len(want)):
            (ma, ca), (mb, cb) = want[x], want[y]
            if ma["id"] == mb["id"] or ca["seat"] != cb["seat"]:
                continue
            na, nb = ca.get("name") or ma["title"], cb.get("name") or mb["title"]
            win = None
            if at or bench:
                win = "this start: %s on %s, %s on %s" % (na, where(ca), nb, where(cb))
            P.add(ma["id"], mb["id"], "characters", "%s and %s both prefer character id %d" % (na, nb, ca["seat"]),
                  win)


def _hosts(P, on):
    hs = []
    for m in on:
        try:
            hs.append((m, [] if m["patch"].m.get("mod2") else hodmod.host_characters(m["patch"].m)))   # (format 2
            #                                                          characters share one image: nothing to tell)
        except Exception:  # noqa: BLE001
            hs.append((m, []))
    for x in range(len(hs)):
        for y in range(x + 1, len(hs)):
            (ma, ha), (mb, hb) = hs[x], hs[y]
            for t in sorted({str(h["host"]) for h in ha} & {str(h["host"]) for h in hb}):
                P.add(ma["id"], mb["id"], "hosts", "both put a character on the host %s" % t,
                      "both: each character gets its own host build for its seat")


def music_pairs(packs):
    """Installed music packs (modloader.music_state's entries) sharing a cue -> [pair] in the list's order."""
    inst = [p for p in packs if p.get("installed") and p.get("id")]
    out = []
    for x in range(len(inst)):
        for y in range(x + 1, len(inst)):
            a, b = inst[x], inst[y]
            ca = {str(t.get("cue", "")).lower(): t.get("cue") for t in a.get("tracks") or []}
            both = sorted(ca[str(t.get("cue", "")).lower()] for t in b.get("tracks") or []
                          if str(t.get("cue", "")).lower() in ca)
            if both:
                out.append({"a": "music:" + a["id"], "b": "music:" + b["id"], "titles": [a["title"], b["title"]],
                            "refused": False,
                            "items": [{"kind": "music", "label": LABEL["music"], "what": c, "refused": False,
                                       "winner": "the loader doesn't choose: which pack's track the game plays is "
                                                 "not known to it"} for c in both]})
    return out


def overlaps(mods, stack=None, music=None):
    """mods: hodmods.Mods.scan's list (load order, with "patch" and "check"); stack: its Stack; music: the page's
    music packs (modloader.music_state). -> {"pairs": [{"a", "b", "titles", "refused", "items": [{"kind", "label",
    "what", "winner" (text or None: not decided by the loader), "refused"}]}], "count", "refused"}. Never raises:
    a kind that can't be read is left out (said in "notes")."""
    on, act = _enabled(mods), _active(mods)   # (touches: the active ones, as hodmod.conflicts at Start)
    P = _Pairs([m for m in mods if not m.get("broken")])
    notes = []
    for name, fn in (("game files", lambda: _files(P, act, stack)), ("memory", lambda: _memory(P, act)),
                     ("touches", lambda: _touches(P, act)), ("item tables", lambda: _items(P, on)),
                     ("format 2", lambda: _format2(P, on, act)),
                     ("behaviour", lambda: _behaviour(P, act)), ("enemy kits", lambda: _kits(P, on)),
                     ("features", lambda: _features(P, act)), ("engine kinds", lambda: _engine_kinds(P, act)),
                     ("characters", lambda: _characters(P, on, stack)), ("character hosts", lambda: _hosts(P, on))):
        try:
            fn()
        except Exception as e:  # noqa: BLE001  (the view informs: one kind that fails never stops the page)
            notes.append("%s could not be compared (%s)" % (name, e))
    pairs = P.result()
    try:
        pairs += music_pairs(music or [])
    except Exception as e:  # noqa: BLE001
        notes.append("music packs could not be compared (%s)" % e)
    return {"pairs": pairs, "count": len(pairs), "refused": sum(1 for p in pairs if p["refused"]), "notes": notes}
