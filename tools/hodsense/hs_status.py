"""hodsense part 8: player status and drops on the floor. Reads only (pickup drives the pad like walk).

  hodsense.py status [--watch S]       per player: HP/max, MP, state, hurt kind, hit lock, invulnerability bits,
                                       local/remote, dead; gold; stage clock. --watch prints changes and
                                       died/respawned/hit-lock events
  hodsense.py drops                    field items lying in the stage: tag, item (name), type, x/y, armed
  hodsense.py pickup [SEL]             walk to drop SEL (D<handle index>, a name part, or nearest): PASS when it is gone
  hodsense.py status --selftest

Facts:
- HP body+4, MP body+8 [proxy]; max HP = body+0x10 + body+0x1C [proxy/Dana FIELD_CATALOGUE §3]; max MP not found
- HoD has no hearts and no levels: heart pickups give MP [docs ITEM_EVENTS_RE §2]
- hit lock u8 entity+0x9A0: set by a reaction hit, refuses damage while set [code 8244BF10 lbz/stb 2464]
- invulnerability bits u32 entity+0xB38 (OR'd into the hurt record's flags) [code spec 8244A450, BEHAVIOUR_API_SPEC]
- hurt kind ctrl+692 [batch bh_mod.h]; local u32 entity+0x930 (1 local, 2 a remote copy) [proxy; code 8244BF10]
- field item object (drops, setItem): vtable 0x821E57A0 [code ctor 82373940], +64 item id, +68 item type, +129 armed,
  +130 done, x/y +0x58/+0x5C [code 82374ED0]; only this machine's first local player picks it up [code]
- stage clock: manager *(0x8291D9C8) +0x50 elapsed, +0x64 limit [game TIME_LIMIT]
"""
import time

import hodsense as hs
import hs_save

FIELD_ITEM_VT = 0x821E57A0
ITEM_TYPES = {1: "money", 2: "heart", 3: "weapon", 4: "armor", 5: "subweapon", 6: "soul", 7: "dark magic",
              8: "spell", 9: "glyph", 10: "spirit", 11: "beast", 12: "martial art", 13: "consumable",
              14: "special"}   # [docs hodlib/items.TYPES; 2 = hearts ITEM_EVENTS_RE]


def players(sn):
    if hasattr(sn, "api"):
        return _players_api(sn)
    mem = sn.mem
    out = []
    for slot, (e, ctrl, body) in sorted(hs.cm.players(sn.m).items()):
        p = dict(tag="P%d" % slot, slot=slot, obj=e, hp=mem.f32(body + 4), mp=mem.f32(body + 8),
                 hpmax=mem.f32(body + 0x10) + mem.f32(body + 0x1C), state=mem.s32(ctrl + 572),
                 hurt_kind=mem.s32(ctrl + 692), hit_lock=mem.u8(e + 0x9A0), invuln=mem.u32(e + 0xB38),
                 local=mem.s32(e + 0x930), x=mem.f32(e + 0x8D4), y=hs.player_feet(mem, e),
                 char=mem.s32(e + 0x918))   # (the player object's character id, hs_act.E_CHAR: every player, remote too)
        p["dead"] = hs.fin(p["hp"]) and p["hp"] <= 0
        out.append(p)
    return out


def _players_api(sn):
    """players() through stage.players (game API 19); obj None, local 0 when unreadable."""
    import hs_api
    sn.need_play("player status")
    out, n = [], hs_api._num
    for q in sn._one("stage.players", None) or []:
        slot = hs_api.slot_of(q.get("number"))
        if not slot:
            continue
        p = dict(tag="P%d" % slot, slot=slot, obj=None, hp=n(q.get("hp")), mp=n(q.get("mp")), hpmax=n(q.get("hp_max")),
                 state=-1 if q.get("state") is None else int(q["state"]), hurt_kind=int(q.get("hurt_kind") or 0),
                 hit_lock=int(q.get("hit_lock") or 0), invuln=int(q.get("invulnerable") or 0),
                 local={True: 1, False: 2}.get(q.get("local"), 0), x=n(q.get("x")), y=hs_api.feet(q),
                 char=q.get("character"))
        p["dead"] = hs.fin(p["hp"]) and p["hp"] <= 0
        out.append(p)
    return sorted(out, key=lambda p: p["slot"])


def fmt_player(p):
    return ("%s hp=%.0f/%.0f mp=%.0f st=%d hurt=%d lock=%d inv=%X %s%s x=%.1f y=%.1f" % (
        p["tag"], p["hp"], p["hpmax"], p["mp"], p["state"], p["hurt_kind"], p["hit_lock"], p["invuln"],
        {1: "local", 2: "remote"}.get(p["local"], "local?%d" % p["local"]), " DEAD" if p["dead"] else "",
        p["x"], p["y"]))


def drops(sn):
    if hasattr(sn, "api"):   # (OpenHoD: items.field_items)
        return sn.drops()
    mem = sn.mem
    out = []
    for h, o in sn.table():
        if mem.u32(o) != FIELD_ITEM_VT:
            continue
        gid, typ = mem.u32(o + 64), mem.u32(o + 68)
        out.append(dict(tag="D%d" % (h & 0xFFFF), handle=h, obj=o, id=gid, type=typ,
                        kind=ITEM_TYPES.get(typ, "type %d" % typ),
                        name=hs_save.item_name(gid) if typ in hs_save.BASES else ITEM_TYPES.get(typ, "?"),
                        armed=mem.u8(o + 129), done=mem.u8(o + 130), x=mem.f32(o + 0x58), y=mem.f32(o + 0x5C)))
    return out


def fmt_drop(d):
    return "%-6s %-28s %-10s x=%7.1f y=%7.1f%s%s" % (d["tag"], d["name"][:28], d["kind"], d["x"], d["y"],
                                                    "" if d["armed"] else " (not armed)", " done" if d["done"] else "")


def pick(ds, sel, me=None):
    live = [d for d in ds if not d["done"] and hs.fin(d["x"], d["y"])]
    if not live:
        return None
    if sel in (None, "", "nearest"):
        return min(live, key=lambda d: abs(d["x"] - me["x"]) + abs(d["y"] - me["y"])) if me else live[0]
    for d in live:
        if str(sel).lower() in (d["tag"].lower(), str(d.get("uuid") or "").lower()):
            return d
    m = [d for d in live if str(sel).lower() in d["name"].lower() or str(sel).lower() == d["kind"]]
    return m[0] if m else None


def summary(sn):
    if hasattr(sn, "api"):
        gold, mg = sn.batch([("save.gold", None), ("stage.manager", None)])
        el, lim = (mg or {}).get("elapsed"), (mg or {}).get("limit")
        return "gold %d" % (gold or 0) + ("" if el is None or lim is None else
                                          "  clock %.2f s of %.0f (left %.2f)" % (el, lim, lim - el))
    mem = sn.mem
    mg = mem.u32(0x8291D9C8)
    s = "gold %d" % mem.u32(hs_save.GOLD)
    if hs.is_ptr(mg):
        el, lim = mem.f32(mg + 0x50), mem.f32(mg + 0x64)
        if hs.fin(el, lim):
            s += "  clock %.2f s of %.0f (left %.2f)" % (el, lim, lim - el)
    return s


class StatusWatch:
    def __init__(self):
        self.last = {}

    def events(self, ps):
        ev = []
        for p in ps:
            o = self.last.get(p["tag"])
            if o:
                if not o["dead"] and p["dead"]:
                    ev.append("%s died" % p["tag"])
                if o["dead"] and not p["dead"]:
                    ev.append("%s respawned hp=%.0f" % (p["tag"], p["hp"]))
                if not o["hit_lock"] and p["hit_lock"]:
                    ev.append("%s hit lock on (i-frames)" % p["tag"])
                if o["hit_lock"] and not p["hit_lock"]:
                    ev.append("%s hit lock off" % p["tag"])
            self.last[p["tag"]] = p
        return ev


def cmd_status(args, sn):
    w, end, last = StatusWatch(), time.monotonic() + args.watch, None
    while True:
        ps = players(sn)
        for e in w.events(ps):
            print("EVENT " + e, flush=True)
        line = "\n".join([summary(sn)] + [fmt_player(p) for p in ps]) if ps else summary(sn) + " (no players)"
        if line != last:
            print(line, flush=True)
            last = line
        if time.monotonic() >= end:
            return 0
        time.sleep(1 / 30.0)


def cmd_drops(args, sn):
    ds = drops(sn)
    print("\n".join(fmt_drop(d) for d in ds) or "no drops on the floor")
    return 0


def api_pickup(act, sn, sel, timeout=15.0):
    """pickup on OpenHoD: the drop is let come to rest, walked to (with nav when it lies higher, lower or behind a
    wall) and PASS only when the game says this player was given that very item (items.gives); a drop that merely
    disappears is a FAIL."""
    me = act.me()
    if not me:
        return False, "player %d not found" % act.player
    seq = sn.gives()[0]
    ds = sn.drops()
    d = pick(ds, sel, me)
    if not d:
        return False, "no drop %r (drops: %s)" % (sel, [x["tag"] + " " + x["name"] for x in ds])
    t0, still = act.now(), 0
    while still < 3 and act.now() - t0 < 3.0:   # (a fresh drop flies and falls first)
        act.sleep(0.1)
        n = next((x for x in sn.drops() if x["handle"] == d["handle"]), None)
        if n is None:
            break
        still = still + 1 if hs.fin(n["x"], n["y"]) and n["armed"] and abs(n["x"] - d["x"]) + abs(n["y"] - d["y"]) < 1.0 else 0
        d = n if hs.fin(n["x"], n["y"]) else d
    what = "%s %s" % (d["tag"], d["name"])
    g, why = sn.give_from(act, d["h"], seq, 0.0), "touched where the player stood"
    if not g:
        me = act.me() or me
        ok = False
        if abs(d["y"] - me["y"]) <= 24:
            ok, why = act.walk(lambda f: d["x"], tol=4.0, timeout=timeout)
        g = sn.give_from(act, d["h"], seq, 0.3)
        if not g and not ok:
            if act.grid is None:
                return False, "%s not reached: no collision grid" % what
            import types
            import hs_act
            ok, why = hs_act.go_near(act, sn, act.grid, types.SimpleNamespace(no_react=False), d["x"], d["y"], 4.0, what,
                                     timeout)
        g = g or sn.give_from(act, d["h"], seq, 1.0)
    if g:
        return True, "%s picked up, the game gave item %s%s (%s)" % (what, g["item"], " at once" if g["instant"] else "", why)
    left = any(x["handle"] == d["handle"] and not x["done"] for x in sn.drops())
    return False, "%s %s (%s)" % (what, "is still there after the walk" if left else
                                  "is gone, but the game gave this player nothing from it", why)


def pickup(act, sn, sel, timeout=15.0):
    if hasattr(sn, "api"):
        return api_pickup(act, sn, sel, timeout)
    fr = sn.frame(tries=1)
    me = act.me(fr)
    if not me:
        return False, "player %d not found" % act.player
    d = pick(drops(sn), sel, me)
    if not d:
        return False, "no drop %r (drops: %s)" % (sel, [x["tag"] + " " + x["name"] for x in drops(sn)])
    if abs(d["y"] - me["y"]) > 24:
        return False, "%s %s is %d px above/below the feet: walk only goes sideways" % (d["tag"], d["name"],
                                                                                       d["y"] - me["y"])
    ok, why = act.walk(lambda f: d["x"], tol=4.0, timeout=timeout)
    if not ok:
        return False, "walk to %s %s failed: %s" % (d["tag"], d["name"], why)
    t0 = act.now()
    while act.now() - t0 < 1.0:
        table = sn.table()
        me = act.me()
        left = [x for x in drops(sn) if x["handle"] == d["handle"] and not x["done"]]
        if table and me and abs(me["x"] - d["x"]) <= 12 and not left:   # (an empty read is not a pickup)
            return True, "%s %s picked up (walk: %s)" % (d["tag"], d["name"], why)
        act.sleep(0.05)
    return False, "%s %s still there after the walk (%s)" % (d["tag"], d["name"], why)


def selftest():
    m, a = hs.synth()
    m.blocks[hs.GAME_STATE] = bytes(14000)
    sn = hs.Sense(m)
    m.put(a["PB"] + 0x10, ">f", 300.0)
    m.put(a["PB"] + 0x1C, ">f", 20.0)
    ps = players(sn)
    assert len(ps) == 1 and ps[0]["hpmax"] == 320.0 and not ps[0]["dead"], ps
    w = StatusWatch()
    w.events(ps)
    m.put(a["P"] + 0x9A0, ">B", 1)
    assert w.events(players(sn)) == ["P1 hit lock on (i-frames)"]
    m.put(a["PB"] + 4, ">f", 0.0)
    assert w.events(players(sn)) == ["P1 died"]
    m.put(a["PB"] + 4, ">f", 160.0)
    m.put(a["P"] + 0x9A0, ">B", 0)
    assert w.events(players(sn)) == ["P1 respawned hp=160", "P1 hit lock off"]
    # a drop (potion) on the floor at x 420 in entity slot 11
    D = 0x41004000
    m.blocks[D] = bytes(0x200)
    m.put(D, ">I", FIELD_ITEM_VT)
    m.put(D + 64, ">II", 0x912, 13)
    m.put(D + 0x58, ">ff", 420.0, 736.0)
    m.put(D + 129, ">B", 1)
    m.put(0x40100000 + 11 * 16, ">II", 0x0001000B, D)
    keep = hs_save._names
    hs_save._names = {0x912: "Potion"}
    try:
        ds = drops(sn)
        assert [(d["tag"], d["name"], d["kind"]) for d in ds] == [("D11", "Potion (consumable#1)", "consumable")], ds
        assert pick(ds, "potion")["tag"] == "D11" and pick(ds, "nearest", {"x": 300, "y": 736})["tag"] == "D11"
        g = hs.Grid.from_memory(sn.mem)
        sim = hs.SimPad(m, a, g)
        orig = sim.step

        def step(dt):
            orig(dt)
            if abs(hs.Mem(m).f32(a["P"] + 0x8D4) - 420.0) < 8:
                m.put(D + 130, ">B", 1)      # touched: the item removes itself
        sim.step = step
        act = hs.Actor(sn, sim, g, 1, sleep=sim.sleep, now=sim.now, log=lambda *x: None)
        ok, why = pickup(act, sn, "potion")
        assert ok, why
    finally:
        hs_save._names = keep
    print("status: ok (max HP, hit lock, died/respawned, drop by name, pickup)")
    return 0
