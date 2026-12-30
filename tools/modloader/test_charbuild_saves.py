"""Offline proof that a character made with an older Character Builder (a format 1 mod) keeps everything when the Builder of
today opens its saved project and saves it as a format 2 mod (T-charmods-builder-format2).

builder_format1.json (tools/charhost) holds three such characters as a player has them: the saved project and the mod, both
made once by the last Builder that wrote format 1. They hold no game files, only recipes.

  1  the old mods still fit, sync and start as they are, beside mods of both formats
  2  each old project opens with every part it had, and what it is saved as opens the same again
  3  saved from the page ("make") it takes the old mod's place: one id, one UUID, still on, the same load order
  4  one character after the other is rebuilt. At each start a save written with the first start's numbers reads the same by
     UUID (items, worn items, mastery; test_mods2_saves.translate is the model of what OpenHoD does), and each character has
     the same def (stats, starting items, growth list), the same equips and the same entry for the script engine
  5  each of these checks must fail on data with one thing wrong

No game is started.   py -3 -I tools/modloader/test_charbuild_saves.py      (skips when the game's files are not here)
"""
import base64
import copy
import glob
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mods2_start as st  # noqa: E402
import test_mods2_saves as sv  # noqa: E402
from charhost import charbuild  # noqa: E402
from hodlib import behaviourmod, hodmod, identity, itemslots, mod2check, testmods2  # noqa: E402

pk, check = st.pk, st.check
FIXTURE = os.path.join(pk.ROOT, "tools", "charhost", "builder_format1.json")
IGNORED = {"seat"}   # (and weapon.index, an item's "tested": format 1's numbers)
SLOTS, GROWTH = 0x30, 0x90   # (the def's 15 starting items; its growth list)


def fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return [(x["project"], x["manifest"], {n: base64.b64decode(b) for n, b in x["files"].items()})
                for x in json.load(f)["mods"]]


def opened(project):
    """The parts a project gives."""
    return {k: v for k, v in charbuild.check(copy.deepcopy(project)).items() if k not in ("portrait", "hud_icon")}


def holds(new, old):
    """new has everything old has (it may have more: defaults filled in)."""
    if isinstance(old, dict) and isinstance(new, dict):
        return all(k == "tested" or k in new and holds(new[k], v) for k, v in old.items())
    if isinstance(old, list) and isinstance(new, list):
        return len(new) == len(old) and all(map(holds, new, old))
    return new == old and type(new) is type(old)


def lost(project):
    """What a project has and the opened parts lack."""
    got, out = opened(project), []
    for k, v in project.items():
        if k == "weapon":
            v = {a: b for a, b in v.items() if a != "index"}
        if k == "native_off" and project["frame"] == "soma" and got.get(k) == v + ["guardian"]:   # (Vlad has a mechanic on RB)
            continue
        if k not in IGNORED and not holds(got.get(k), v):
            out.append(k)
    return out


def numbers(s):
    """One start's numbers, from every installed package and hodmods\\items.json:
    ({item uuid: {id, kind, owner}}, {character uuid: {def: bytes, equips, owner}})."""
    items, chars = {}, {}
    for p in glob.glob(os.path.join(s.loader.root, "*", mod2check.IDS_FILE)):
        with open(p, encoding="utf-8") as f:
            ids = json.load(f)
        for e in ids.get("items") or []:
            items[e["uuid"]] = {"id": e["id"], "owner": e.get("owner")}
        for c in ids.get("characters") or []:
            with open(os.path.join(os.path.dirname(p), *c["def"].split("/")), "rb") as f:
                chars[c["uuid"]] = {"def": f.read(), "equips": c.get("equips"), "name": c["name"]}
    with open(os.path.join(os.path.dirname(s.exe), "hodmods", "items.json"), encoding="utf-8") as f:
        for e in json.load(f)["items"]:
            assert items.get(e["uuid"], e)["id"] == e["id"], e
            items.setdefault(e["uuid"], {"id": e["id"], "owner": e.get("owner")})
    for e in items.values():
        e["kind"] = itemslots.index_of_id(e["id"])[0]
    return items, chars


def entry(s, mid, uuid):
    """A character's entry in the script engine's characters.json, without its name in there and its numbers."""
    e = next(e for e in json.loads(s.script(mid, "characters.json")).values() if e["uuid"] == uuid)
    return {k: e.get(k) for k in ("host", "move", "native_off", "mechanics", "borrow")}


def def_by_uuid(d, items):
    """A def with every item number in it as the item's UUID and its text numbers left out."""
    who = {e["id"]: u for u, e in items.items()}
    words = list(struct.unpack(">%dI" % (len(d) // 4), d[:len(d) // 4 * 4]))
    for at in list(range(SLOTS, SLOTS + 60, 4)) + list(range(GROWTH, GROWTH + 4 * d[0x8D], 4)):
        words[at // 4] = who.get(words[at // 4], words[at // 4])
    for at in (8, 12, 16):
        words[at // 4] = "text" if words[at // 4] != 0xFFFFFFFF else None
    return words


def char_problems(A, A_chars, B, B_chars, entries):
    """Each character of A against itself in B."""
    out = []
    for u, a in A_chars.items():
        b = B_chars.get(u)
        if b is None:
            out.append("%s is gone" % a["name"])
            continue
        x, y = def_by_uuid(a["def"], A), def_by_uuid(b["def"], B)
        bad = [hex(i * 4) for i in range(max(len(x), len(y))) if x[i:i + 1] != y[i:i + 1]]
        if bad:
            out.append("%s: the def differs at %s" % (a["name"], bad[:6]))
        if a["name"] != b["name"]:
            out.append("%s is now %s" % (a["name"], b["name"]))
        e, f = equips(a), equips(b)
        named = {w for w in x if isinstance(w, str)} | {identity.official("item", w) for w in x[SLOTS // 4:SLOTS // 4 + 15] if isinstance(w, int) and w} | {
            identity.official("item", w) for w in x[GROWTH // 4:GROWTH // 4 + a["def"][0x8D]] if isinstance(w, int)}
        # (more than before: format 2 lists what the character starts with or grows by, and Axe Armor equips like himself)
        if e["like"] not in (None, f["like"]) or e["kinds"] != f["kinds"] or set(e["items"]) - set(f["items"]) or \
                set(f["items"]) - set(e["items"]) - named:
            out.append("%s: equips %s, was %s" % (a["name"], equips(b), equips(a)))
        if entries[0].get(u) != entries[1].get(u):
            out.append("%s: the script engine's entry is %s, was %s" % (a["name"], entries[1].get(u), entries[0].get(u)))
    return out


def equips(c):
    e = c["equips"] or {}
    return {"like": e.get("like"), "kinds": sorted(e.get("kinds") or []), "items": sorted(e.get("items") or [])}


def item_problems(A, B):
    out = ["%s is gone" % u for u in A if u not in B]
    out += ["%s was %s of %s, is %s of %s" % (u, A[u]["kind"], A[u]["owner"], B[u]["kind"], B[u]["owner"]) for u in A if u in B and (
        A[u]["kind"] != B[u]["kind"] or A[u]["owner"] and B[u]["owner"] and A[u]["owner"] != B[u]["owner"])]
    return out


def save_problems(A, B, save, tr=sv.translate):
    """test_mods2_saves' round trip; B may have more items than A."""
    return sv.roundtrip_problems(A, B, save, tr)


def main_test(tmp, read):
    old = fixture()
    s = st.Start(tmp, read, ("char-mechanics", behaviourmod.CHAR_FEATURE))   # (Vlad has 136 motions)
    kick = next(p["record"]["start"]["12"] for p, _m, _f in old if p["name"] == "Vlad")
    mods = st.old_mods()
    arts = next(m for m, _f in mods if m["uuid"] == kick["mod"]["uuid"])
    next(i for i in arts["item_slots"] if i["uuid"] == kick["item"])["slot"] = "special"
    s.loader.put(*mods, *[(m, f) for _p, m, f in old], testmods2.with_art(st.base.bare(1), read))
    os.makedirs(s.loader.m.user_dir, exist_ok=True)
    for _p, m, _f in old:   # (a mod the player added, not one that comes with the tools)
        os.replace(os.path.join(s.loader.dir, m["id"] + ".hodmod"), os.path.join(s.loader.m.user_dir, m["id"] + ".hodmod"))
    ids = {p["name"]: (m["id"], m["uuid"], m["characters"][0]["uuid"]) for p, m, _f in old}

    print("-- the old mods as they are")
    listed, _stack = s.loader.scan()
    check(all(listed[i[0]]["status"] == "compatible" for i in ids.values()), "the old mods fit: %s" % {
        i[0]: listed[i[0]]["reason"] for i in ids.values() if listed[i[0]]["status"] != "compatible"})
    bad = s.sync()
    why = s.refused()
    check(not bad and not why, "synced and started %s %s" % (bad, why))
    A, A_chars = numbers(s)
    A_chars = {u: A_chars[u] for _i, _m, u in ids.values()}
    entries = {u: entry(s, i, u) for i, _m, u in ids.values()}
    own = {n: identity.host_item(i[2], 0) for n, i in ids.items()}
    check(set(own.values()) & set(A) == {own["Vlad"], own["Any"]}, "the two with equipment have their own weapon (Axe Armor's frame has none)")
    check(def_by_uuid(A_chars[ids["Vlad"][2]]["def"], A)[(SLOTS + 48) // 4] == kick["item"], "Vlad starts with the Kicks mod's Kick")
    save = sv.make_save(A, A_chars)

    print("-- the old projects open")
    for p, _m, _f in old:
        check(not lost(p), "%s: every part is there %s" % (p["name"], lost(p)))

    print("-- saved by today's Builder, one after the other")
    store = s.loader.store["hodmods.json"]
    for p, m, _f in old:
        name, mid = p["name"], m["id"]
        before = copy.deepcopy(store)
        got = charbuild.handle_post("/api/charbuild/make", {"parts": copy.deepcopy(p)}, {"exe": pk.EXE}, lambda data, n, rom: s.loader.m.add(data, n))
        check(got.get("ok") and got["id"] == mid, "%s: saved, under its old id %s" % (name, got.get("error") or mid))
        if not got.get("ok"):
            return
        check(holds(opened(p), got["parts"]) and not set(opened(p)) - set(got["parts"]), "%s: the page gets every part back" % name)
        with open(os.path.join(s.loader.m.user_dir, mid + ".hodmod"), "rb") as f:
            new = hodmod.Patch(f.read())
        check(new.m.get("mod2") is not None and new.uuid == m["uuid"] and [c.uuid for c in new.m["mod2"].characters] == [ids[name][2]],
              "%s: format 2, the old mod's UUID and its character's" % name)
        listed, _stack = s.loader.scan()
        check(store == before and store[mid]["enabled"] and listed[mid]["status"] == "compatible", "%s: on, in its place: %s" % (
            name, listed[mid]["reason"]))
        check("not up to date" in s.refused(), "%s: the start asks for a sync" % name)
        bad, why = s.sync(), s.refused()
        check(not bad and not why, "%s: synced and started %s %s" % (name, bad, why))
        B, B_chars = numbers(s)
        now = {u: entry(s, i, u) for i, _m, u in ids.values()}
        for what, got in (("items", item_problems(A, B)), ("save", save_problems(A, B, save)),
                          ("characters", char_problems(A, A_chars, B, B_chars, (entries, now)))):
            check(not got, "%s in format 2: %s as before %s" % (name, what, got[:4]))
    moved = [u for u in A if A[u]["id"] != B[u]["id"]]
    check(own["Vlad"] in moved, "%d of %d items have another number now, Vlad's weapon among them" % (len(moved), len(A)))

    print("-- the Kicks mod's items get other numbers")
    reg = itemslots.load_registry(s.loader.m.slots_path)
    reg["martial"][kick["item"]] += 5
    itemslots.save_registry(s.loader.m.slots_path, reg)
    check("not up to date" in s.refused(), "Vlad's def has Kick's old number: the start asks for a sync")
    bad, why = s.sync(), s.refused()
    check(not bad and not why, "synced and started %s %s" % (bad, why))
    C, C_chars = numbers(s)
    check(C[kick["item"]]["id"] != B[kick["item"]]["id"], "Kick was %d and is %d" % (B[kick["item"]]["id"], C[kick["item"]]["id"]))
    got = char_problems(A, A_chars, C, C_chars, (entries, now)) + save_problems(A, C, save)
    check(not got, "Vlad still starts with it, and the save reads the same %s" % got[:4])
    s.switch("kicks", False)
    listed, _stack = s.loader.scan()
    check(listed[ids["Vlad"][0]]["status"] != "compatible", "without the Kicks mod he stays off: %s" % listed[ids["Vlad"][0]]["reason"])
    print("-- every check must be able to fail")
    vlad, weapon = ids["Vlad"][2], own["Vlad"]
    gone = {u: e for u, e in B.items() if u != weapon}
    check(bool(item_problems(A, gone)) and bool(save_problems(A, gone, save)), "red: his weapon under another UUID")
    check(bool(item_problems(A, dict(B, **{weapon: dict(B[weapon], kind="armor")}))), "red: another kind")
    check(bool(save_problems(A, B, save, sv.naive)), "red: a save read by number")

    def changed(**kw):
        return char_problems(A, A_chars, B, dict(B_chars, **{vlad: dict(B_chars[vlad], **kw)}), (entries, now))
    d = bytearray(B_chars[vlad]["def"])
    d[0x21] ^= 1
    check(bool(changed(**{"def": bytes(d)})) and bool(changed(equips={})) and bool(changed(name="V")), "red: other HP, equips, name")
    check(bool(char_problems(A, A_chars, B, B_chars, (entries, dict(now, **{vlad: {}})))), "red: no moves of his own")
    check(bool(lost(dict(old[0][0], stats={"hp": 5}, bio="x\ty"))), "red: a part changed on opening")


def main():
    if not os.path.exists(pk.EXE):
        print("skip: the game's files are not in this checkout")
        return 0
    read = charbuild.game_reader(pk.EXE)
    st.base.fake_images()
    ready, dev = mod2check.TOOLS_READY, os.environ.pop(mod2check.DEV, None)   # (as on a player's PC)
    mod2check.TOOLS_READY = True
    try:
        with tempfile.TemporaryDirectory(prefix="charbuild_saves_") as tmp:
            main_test(tmp, read)
    finally:
        mod2check.TOOLS_READY = ready
        if dev is not None:
            os.environ[mod2check.DEV] = dev
    print("\n%s" % ("%d FAILED: %s" % (len(pk.FAILS), pk.FAILS) if pk.FAILS else "all passed"))
    return 1 if pk.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
