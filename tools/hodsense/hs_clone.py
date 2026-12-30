"""Reads of an Enemy Maker DLC clone's own parts and its shots (kit `read dlc` / `read shots`).

Offsets (Opus medium research 2026-12-07, ENEMY_AI.md 626-639 / 936 / 943-947 / 1094, ENEMY_DLLS.md 527 / 545,
enemyclone.py 157-159, selftest_m3.py 360):
- the clone's stand-in object `o` (vtable *(o) == 0x821E1960) holds its module object d = u32(o + 0xF3D8);
- first part list: pb = u32(d + 696), pe = u32(d + 700), 0x84 bytes a part: +0 animation u32, +40 finished u8, +41 visible
  u8, +48 flip u32 (0 / 2), +104 u16 (0xFFFF = -1 = none); second list u32(d + 712) (Ryukibi only);
- side floats: f32(d + 17608) (Warg and most), f32(d + 17612) (Kyokotsu);
- a shot is a table object with u32(obj + 16) == 0x30000 and u32(obj + 0xA4) == the owner's handle.
"""
import json
import math
import os
import time

STAND_VTABLE = 0x821E1960
PART = 0x84


def _s16(mem, a):
    d = mem.raw(a, 2)
    if not d:
        return None
    v = (d[0] << 8) | d[1]
    return v - 0x10000 if v >= 0x8000 else v


def _word(mem, typ, a):
    """u8 / u16 (big-endian, e.g. a base-game sprite's animation at +8) / u32 / s32 / f32 at a."""
    if typ == "u16":
        d = mem.raw(a, 2)
        return ((d[0] << 8) | d[1]) if d else None
    return {"u8": mem.u8, "u32": mem.u32, "s32": mem.s32, "f32": mem.f32}[typ](a)


def _sprite_word(mem, o, off, typ):
    """A word of sprite i of the list at o + L ("sL.i+K": begin u32(o + L + 4), end u32(o + L + 8), 4 bytes an entry, as
    hodai_exe.h sprite_at reads +260 / +244), at that sprite + K; None when the list or the sprite is not there."""
    try:
        lst, rest = off[1:].split(".", 1)
        idx, k = rest.split("+", 1)
        lst, idx, k = int(lst, 0), int(idx, 0), int(k, 0)
    except ValueError:
        raise ValueError("read dlc field %r: sLIST.INDEX+OFFSET" % off)
    b, en = mem.u32(o + lst + 4), mem.u32(o + lst + 8)
    if not (b and en and 0x10000 <= b < 0xFFFF0000) or en < b + 4 * (idx + 1) or (en - b) % 4 or (en - b) // 4 > 64:
        return None
    p = mem.u32(b + 4 * idx)
    if not (p and 0x10000 <= p < 0xFFFF0000):
        return None
    return _word(mem, typ, p + k)


def _ptr_word(mem, o, off, typ):
    """A word of the object a pointer of the enemy's points at ("*P+K": the u32 at o + P, then that object + K, e.g.
    "*0xF3A8+20:u8" a demon's part object's visible byte); None when the pointer is null or not a heap address.
    More "*" steps follow pointers further ("*P+*Q+*R+K": the u32 at o + P, then the u32 at that + Q, then at that + R,
    then + K; e.g. "*0xF3A8+*0xCC+*0+31:u8" a demon part's first joint's alpha byte)."""
    try:
        steps = off[1:].split("+")
        ptrs, k = [int(steps[0], 0)] + [int(x[1:], 0) for x in steps[1:-1]], int(steps[-1], 0)
        if len(steps) < 2 or not all(x.startswith("*") for x in steps[1:-1]):
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError("read dlc field %r: *POINTER+[*POINTER+...]OFFSET" % off)
    p = o
    for ptr in ptrs:
        p = mem.u32(p + ptr)
        if not (p and 0x10000 <= p < 0xFFFF0000):
            return None
    return _word(mem, typ, p + k)


# {custom enemy id: game name} of the level the run installed (hs_setup.enemy_names_in; hs_run sets it after setup.level)
NAMES = {}
NAMES_ENV = "HODSENSE_ENEMY_NAMES"   # (the same map as JSON for a hodsense process of another instance: hs_mi's hs() sets it)


def names_env(env=None):
    """The environment for a hodsense subprocess (another instance's `inst_hs`): this process's environment plus NAMES as
    JSON in NAMES_ENV, so "@id" resolves there too (T-sense-inst-hs-at-id)."""
    out = dict(os.environ if env is None else env)
    if NAMES:
        out[NAMES_ENV] = json.dumps(NAMES)
    return out


def _names():
    """NAMES, or (a subprocess started by names_env) the map in NAMES_ENV."""
    if NAMES:
        return NAMES
    try:
        got = json.loads(os.environ.get(NAMES_ENV) or "{}")
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def _by_name(es, name):
    """The entities `name` picks: "@id" (a custom enemy's editor id, as the level places it) is the one whose game name
    NAMES gives for that id (exact, case-insensitive; a base-game copy is "zombi.200", never its id); without a map
    entry it falls back to the id as a substring. A plain name is a substring of the game name (case-insensitive); when
    none matches and it is an id in NAMES, that id's game name (kits written before "@id")."""
    if name.startswith("@"):
        gn = _names().get(name[1:])
        if gn:
            return [e for e in es if e["name"].lower() == gn.lower()]
        name = name[1:]
    n = name.lower()
    got = [e for e in es if n in e["name"].lower()]
    if not got and _names().get(name):
        gn = _names()[name].lower()
        got = [e for e in es if e["name"].lower() == gn]
    return got


def find(sn, st):
    """The enemy entity a step names: `tag` ("E123") or `name` (_by_name: "@id" or a substring of its game name); with
    `near` (game x px) the one of those nearest that x (a copy and a control of the same enemy in their own pens)."""
    es = [e for e in sn.entities() if e["kind"] == "E"]
    if st.get("tag"):
        es = [e for e in es if e["tag"] == st["tag"]]
    if st.get("name"):
        es = _by_name(es, st["name"])
    if st.get("near") is not None and es:
        es = sorted(es, key=lambda e: abs(e["x"] - float(st["near"])))
    return es[0] if es else None


def dlc_api(sn, st, kept=None):
    """dlc() on OpenHoD (hs_api.ApiSense, game API 24), any enemy: {tag, name, x, y, face, vx, stand_ok, parts, nparts} as
    there (stand_ok: it has a DLC module; a part's `done`, no u104) + sprites: [{anim, flip, vis, playing}] (a base-game
    enemy's) + words (its state words by name, or None). No raw offsets: `fields` and `side` are an ApiGap. `kept` (a
    dict) holds the enemy between a series' samples, so each takes one drain point."""
    from hs_api import ApiGap, handle_text
    if st.get("fields") or st.get("side"):
        raise ApiGap("read dlc with fields / side: raw offsets; an OpenHoD run takes words, sprites and parts by name")
    sn.need(24, "read dlc")
    kept = {} if kept is None else kept
    row = an = None
    if kept.get("h"):
        row, an, kept["page"] = sn.enemy_shown(kept["h"], kept.get("page"))
    if not row:
        e = find(sn, st)
        if not e or e["handle"] is None:
            return None
        kept.update(h=handle_text(e["handle"]), tag=e["tag"], page=None)
        row, an, kept["page"] = sn.enemy_shown(kept["h"])
        if not row:
            return None
    f = row.get("facing")
    num = {k: float("nan") if row.get(k) is None else float(row[k]) for k in ("x", "y", "vx")}
    parts = an.get("parts")
    return {"tag": kept["tag"], "name": row.get("kind_name") or "?", "x": num["x"], "y": num["y"],
            "face": 1 if f is not None and f > 0 else -1, "vx": num["vx"], "stand_ok": parts is not None,
            "nparts": len(parts or []), "words": row.get("words"),
            "parts": [{"anim": p.get("anim"), "flip": p.get("flip"), "vis": p.get("visible"), "done": p.get("done")}
                      for p in (parts or [])[:int(st.get("parts", 3))]],
            "sprites": [{"anim": p.get("anim"), "flip": p.get("flip"), "vis": p.get("visible"), "playing": p.get("playing")}
                        for p in an.get("sprites") or []]}


def dlc(sn, st, kept=None):
    """One sample of a clone's parts: {tag, name, x, y, face, stand_ok, d, side17608, side17612, nparts,
    parts: [{anim, flip, vis, done, u104}]} (None when no such enemy). OpenHoD: dlc_api."""
    if hasattr(sn, "api"):
        return dlc_api(sn, st, kept)
    e = find(sn, st)
    if not e:
        return None
    mem, o = sn.mem, e["obj"]
    d = mem.u32(o + 0xF3D8)
    out = {"tag": e["tag"], "name": e["name"], "x": e["x"], "y": e["y"], "face": e["face"], "vx": e["vx"],
           "stand_ok": mem.u32(o) == STAND_VTABLE, "d": d, "parts": [], "nparts": 0}
    d_ok = bool(d and 0x10000 <= d < 0xFFFF0000)   # (heap objects sit at 0x4xxxxxxx; as hodsense.is_ptr)
    if st.get("fields"):   # (["name:0xF467:u8", ...]: any enemy's own words, e.g. a base-game enemy's think state;
        out["mem"] = {}    # "name:d+545:u8": a word of its DLC object, +0xF3D8; "name:p0+64:f32": of that object's
        p0 = mem.u32(d + 696) if d_ok else 0   # part 0 (the part list +696); None without one)
        q0 = mem.u32(d + 712) if d_ok else 0   # ("name:q0+41:u8": part 0 of its second part list +712, e.g. R. Medusa's
        for f in st["fields"]:                 # waiting picture, shown by her activation 0x88B11920; None without one)
            key, off, typ = f.split(":")
            if off.startswith("s"):   # ("name:s260.1+12:u8": sprite 1 of a base-game enemy's sprite list at +260
                out["mem"][key] = _sprite_word(mem, o, off, typ)   # (or +244), its +12; None when not there)
                continue
            if off.startswith("*"):   # ("name:*0xF3A8+20:u8": the object the enemy's +0xF3A8 points at, its +20)
                out["mem"][key] = _ptr_word(mem, o, off, typ)
                continue
            lst = p0 if off.startswith("p0+") else q0 if off.startswith("q0+") else None
            at = d if off.startswith("d+") else lst if lst is not None else o
            if (off.startswith("d+") and not d_ok) or (lst is not None and not (lst and 0x10000 <= lst < 0xFFFF0000)):
                out["mem"][key] = None
                continue
            out["mem"][key] = _word(mem, typ, at + int(off.split("+", 1)[1] if off.startswith(("d+", "p0+", "q0+")) else off, 0))
    if not d_ok:
        return out
    out["side17608"], out["side17612"] = mem.f32(d + 17608), mem.f32(d + 17612)
    pb, pe = mem.u32(d + 696), mem.u32(d + 700)
    if pb and pe >= pb and (pe - pb) % PART == 0:
        out["nparts"] = (pe - pb) // PART
        for i in range(min(out["nparts"], int(st.get("parts", 3)))):
            a = pb + i * PART
            out["parts"].append({"anim": mem.u32(a), "flip": mem.u32(a + 48), "vis": mem.u8(a + 41),
                                 "done": mem.u8(a + 40), "u104": _s16(mem, a + 104)})
    return out


def dlc_series(sn, st):
    """`read dlc` with `seconds`: samples every `every_ms` (default 16): a list of (t, sample) pairs reduced to what a
    kit judges: {samples, turns: [t of each part-0 flip change], flips: sorted set of part-0 flips, u104_min,
    side_values, first, last}."""   # (OpenHoD: each row of `series` also has sprites: [anim of each sprite], words)
    secs, every = float(st.get("seconds", 0)), st.get("every_ms", 16) / 1000.0
    t0 = time.time()
    rows, kept = [], {}
    while True:
        s = dlc(sn, st, kept)
        if s:
            rows.append((time.time() - t0, s))
        if time.time() - t0 >= secs:
            break
        time.sleep(every)
    turns, last = [], None
    flips, sides, u104s = set(), set(), []
    for t, s in rows:
        p = s["parts"][0] if s["parts"] else None
        if p:
            flips.add(p["flip"])
            if p.get("u104") is not None:
                u104s.append(p["u104"])
            if last is not None and p["flip"] != last:
                turns.append(round(t, 3))
            last = p["flip"]
        if hasattr(sn, "api"):   # (no side floats there)
            continue
        sides.add(s.get("side17612") if st.get("side") == 17612 else s.get("side17608"))
    return {"samples": len(rows), "t0": t0, "turns": turns, "flips": sorted(flips),   # (t0: the system clock at t 0,
            "u104_min": min(u104s) if u104s else None,                             # hs_clips' video times)
            "u104_values": sorted(set(u104s)), "side_values": sorted(v for v in sides if v is not None and v == v),
            "first": rows[0][1] if rows else None, "last": rows[-1][1] if rows else None,
            "xs": [round(s["x"], 1) for _, s in rows[:: max(1, len(rows) // 12)]],
            "series": [dict({"t": round(t, 3), "x": s["x"], "y": s["y"], "face": s["face"], "vx": s["vx"],
                             "flip": s["parts"][0]["flip"] if s["parts"] else None,
                             "flips": [p["flip"] for p in s["parts"]],
                             "anims": [p["anim"] for p in s["parts"]]},   # (each part's animation: clip triggers)
                            # (the step's `fields`, each sample's: e.g. room bytes and speed over a read)
                            **({"mem": s["mem"]} if "mem" in s else {}),
                            **({"sprites": [p["anim"] for p in s["sprites"]], "words": s["words"]} if "sprites" in s else {}))
                       for t, s in rows[:: max(1, len(rows) // 400)]]}


def track_numbers(pts):
    """A shot's path [(t s, x, y)] (screen px, y down) as numbers, or None when too short to measure: vx / vy (px/s from
    the first point to the first one 0.08 s later, else the last), speed, angle (degrees above level, down negative),
    rise (px it climbed above where it was first seen), apex_dx (px sideways to that highest point), dx / dy (px from
    the first point to the last, sideways unsigned, down positive: a shot that falls first and rolls later), life (s)."""
    if len(pts) < 3 or pts[-1][0] - pts[0][0] < 0.04:
        return None
    t0, x0, y0 = pts[0]
    t1, x1, y1 = next((p for p in pts if p[0] - t0 >= 0.08), pts[-1])
    vx, vy = (x1 - x0) / (t1 - t0), (y1 - y0) / (t1 - t0)
    top = min(pts, key=lambda p: p[2])
    return {"vx": round(vx, 1), "vy": round(vy, 1), "speed": round(math.hypot(vx, vy), 1),
            "angle": round(math.degrees(math.atan2(-vy, abs(vx))), 1), "rise": round(y0 - top[2], 1),
            "apex_dx": round(abs(top[1] - x0), 1), "dx": round(abs(pts[-1][1] - x0), 1),
            "dy": round(pts[-1][2] - y0, 1), "life": round(pts[-1][0] - t0, 3)}


def shots(sn, st):
    """Counts the shots a clone fires (`seconds`, polled every `every_ms` ms, default 4): {total, max_new_per_poll,
    offsets ([(dx, dy)] of each new shot from its owner when first placed), max_per_60 (most new shots in any 0.97 s window:
    60 frames with a margin for poll jitter), polls, seconds, owner, still_alive_max, tracks (track_numbers of the first 40 new shots),
    modules ({shot module vtable: count}), offsets_by_module ({shot module vtable: offsets}: a shot's own
    sub-objects have the same owner and spawn where it lands), kinds ([(born, module vtable)] of the first 64)}. A shot that is born and dies
    between two polls is missed: the count is a lower bound, so a pass on the cap (3 a frame, 8 a second) is only as
    good as the poll rate (`polls` / `seconds` says how fast it was)."""
    secs, every = float(st.get("seconds", 5)), st.get("every_ms", 4) / 1000.0
    e = find(sn, st)
    if not e:
        return None
    mem, owner = sn.mem, e["handle"]
    seen, births, new_per_poll, polls, offsets = set(), [], [], 0, []
    paths, vts, lives, mods, kinds = {}, {}, {}, {}, []
    unplaced = set()
    mod_of, by_mod = {}, {}
    t0 = time.time()
    while True:
        now = time.time() - t0
        cur = set()
        n_new = 0
        for h, o in sn.table():
            if mem.u32(o + 16) == 0x30000 and mem.u32(o + 0xA4) == owner:
                key = (h, o)
                cur.add(key)
                if key not in seen and polls:   # (the first poll only notes the shots already flying)
                    births.append(now)
                    lives[key] = [round(now, 3), None]
                    vt = "%08X" % (mem.u32(o) or 0)
                    vts[vt] = vts.get(vt, 0) + 1
                    # (the shot DLL's own object at wrapper +0x180, SHOT_MODULE_CONTRACT.md: its vtable tells which
                    # shot module made it, so a second kind of object a shot makes is told apart from a second shot)
                    mo = mem.u32(o + 0x180) or 0
                    mvt = "%08X" % ((mem.u32(mo) or 0) if mo else 0)
                    mods[mvt] = mods.get(mvt, 0) + 1
                    mod_of[key] = mvt
                    if len(kinds) < 64:
                        kinds.append((round(now, 3), mvt))
                    n_new += 1
                    if len(paths) < 40:
                        paths[key] = []
                        unplaced.add(key)
                if key in paths:
                    # (a shot wrapper's position is +0x2C / +0x30, SHOT_MODULE_CONTRACT.md; not an enemy's +0x58 / +0x5C)
                    x, y = mem.f32(o + 0x2C), mem.f32(o + 0x30)
                    if x == x and y == y and (x or y):   # (0, 0: not placed yet on its first frame; NaN: a failed read)
                        paths[key].append((now, x, y))
                        if key in unplaced:   # (where it appeared, from the owner's feet then; y up is negative)
                            unplaced.discard(key)
                            ox, oy = mem.f32(e["obj"] + 0x58), mem.f32(e["obj"] + 0x5C)
                            if ox == ox and oy == oy:
                                offsets.append((round(x - ox, 1), round(y - oy, 1)))
                                by_mod.setdefault(mod_of.get(key, "00000000"), []).append(offsets[-1])
        for key in seen - cur:   # (gone: [born, first poll without it])
            if key in lives and lives[key][1] is None:
                lives[key][1] = round(now, 3)
        seen = cur
        new_per_poll.append(n_new)
        polls += 1
        if now >= secs:
            break
        time.sleep(every)
    win = 0
    for i, t in enumerate(births):
        win = max(win, sum(1 for u in births[i:] if u - t < 0.97))
    return {"owner": e["tag"], "t0": t0, "total": len(births), "max_new_per_poll": max(new_per_poll or [0]), "max_per_60": win,
            "polls": polls, "seconds": round(time.time() - t0, 2), "offsets": offsets,
            "births": [round(t, 3) for t in births[:64]], "vtables": vts, "lives": list(lives.values())[:40],
            "modules": mods, "offsets_by_module": by_mod, "kinds": kinds,
            "tracks": [n for n in (track_numbers(v) for v in paths.values()) if n]}


def shots_api(sn, st):
    """shots() on OpenHoD (hs_api.ApiSense, game API 31's stage.objects): the same keys, from the shot wrappers (type
    word 0x30000) the clone owns, polled every `every_ms` ms (each poll is one pipe round trip, so polls are slower
    than the memory route's: `polls` / `seconds` says how fast). The owner's place is its enemy x, y (entity +0x58 /
    +0x5C, as the memory route reads)."""
    secs, every = float(st.get("seconds", 5)), st.get("every_ms", 4) / 1000.0
    sn.need(31, "read shots")
    e = find(sn, st)
    if not e:
        return None
    owner = e["handle"]
    seen, births, new_per_poll, polls, offsets = set(), [], [], 0, []
    paths, vts, lives, mods, kinds = {}, {}, {}, {}, []
    unplaced, mod_of, by_mod = set(), {}, {}
    t0 = time.time()
    while True:
        now = time.time() - t0
        cur, n_new, ox = set(), 0, None
        for o in sn.objects(0x30000):
            if o.get("owner") != owner or o.get("h") is None:
                continue
            key = o["h"]
            cur.add(key)
            if key not in seen and polls:   # (the first poll only notes the shots already flying)
                births.append(now)
                lives[key] = [round(now, 3), None]
                vt = "%08X" % (o.get("vtable") or 0)
                vts[vt] = vts.get(vt, 0) + 1
                mvt = "%08X" % (o.get("module_vtable") or 0)
                mods[mvt] = mods.get(mvt, 0) + 1
                mod_of[key] = mvt
                if len(kinds) < 64:
                    kinds.append((round(now, 3), mvt))
                n_new += 1
                if len(paths) < 40:
                    paths[key] = []
                    unplaced.add(key)
            if key in paths:
                x, y = o.get("x"), o.get("y")
                if x is not None and y is not None and x == x and y == y and (x or y):
                    paths[key].append((now, x, y))
                    if key in unplaced:   # (where it appeared, from the owner's feet then; y up is negative)
                        unplaced.discard(key)
                        if ox is None:
                            ow = next((w for w in sn.entities() if w["handle"] == owner), None)
                            ox = (ow["x"], ow["y"]) if ow else (math.nan, math.nan)
                        if ox[0] == ox[0] and ox[1] == ox[1]:
                            offsets.append((round(x - ox[0], 1), round(y - ox[1], 1)))
                            by_mod.setdefault(mod_of.get(key, "00000000"), []).append(offsets[-1])
        for key in seen - cur:
            if key in lives and lives[key][1] is None:
                lives[key][1] = round(now, 3)
        seen = cur
        new_per_poll.append(n_new)
        polls += 1
        if now >= secs:
            break
        time.sleep(every)
    win = 0
    for i, t in enumerate(births):
        win = max(win, sum(1 for u in births[i:] if u - t < 0.97))
    return {"owner": e["tag"], "t0": t0, "total": len(births), "max_new_per_poll": max(new_per_poll or [0]), "max_per_60": win,
            "polls": polls, "seconds": round(time.time() - t0, 2), "offsets": offsets,
            "births": [round(t, 3) for t in births[:64]], "vtables": vts, "lives": list(lives.values())[:40],
            "modules": mods, "offsets_by_module": by_mod, "kinds": kinds,
            "tracks": [n for n in (track_numbers(v) for v in paths.values()) if n]}


def read(sn, st):
    if st["read"] == "shots" and hasattr(sn, "api"):   # (OpenHoD: stage.objects, never memory)
        return shots_api(sn, st)
    return dlc_series(sn, st) if st["read"] == "dlc" and st.get("seconds") else dlc(sn, st) if st["read"] == "dlc" \
        else shots(sn, st)
