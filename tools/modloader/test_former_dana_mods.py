"""Dana's mods after the tools stopped shipping them (the user, 2026-12-02; hodlib/shippedmods.py FORMER): a player's
added copy (or one an older tools version left in the tools' mods folder) keeps the tools' own mods' rules, capped by
the last shipped version's powers; the newest copy is used; an added copy can be deleted, a left-over one can't; another
uuid is an ordinary added mod; a Dana uuid under another id and extra powers are refused. Also: what ships of
the five is in format 2, and the built files in tools/dana_mods stay within FORMER. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_former_dana_mods.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, identity, shippedmods  # noqa: E402
from modloader import hodmods  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def raises(fn, w, part):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (w, e))
        return
    check(False, w + ": no error")


def man(mid, uuid, version, code=False):
    m = {"format": "hodmod", "format_version": 1, "id": mid, "uuid": uuid, "version": version, "title": mid.title(),
         "author": "Dana", "needs": ["memory-patch"] + (["code-patch"] if code else []),
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                       "rva": "0x30F8"}, "expect": "00", "write": "01"}]}]}
    return hodmod.build_patch(m, {})


# 1. the real record: the format 1 versions don't ship (1.0.0 has the six in format 2: test_dana_mods.py), and the built
#    ones for Dana's pull requests stay within FORMER
mods = os.path.join(TOOLS, "modloader", "mods")
rec = shippedmods.load(mods) or {}
for mid in sorted(set(rec) & set(shippedmods.FORMER)):
    m = hodmod.Patch(os.path.join(mods, mid + hodmod.EXT)).m
    check(m.get("mod2") and m["uuid"] == shippedmods.FORMER[mid]["uuid"], "%s ships in format 2, with Dana's uuid" % mid)
dana = os.path.join(TOOLS, "dana_mods")
for mid in sorted(shippedmods.FORMER):
    p = os.path.join(dana, mid + hodmod.EXT)
    if not os.path.isfile(p):
        print("(no %s here: skipped)" % p)
        continue
    m = hodmod.Patch(open(p, "rb").read()).m
    check(shippedmods.is_former(m["id"], m["uuid"]) and shippedmods.former_problem(m) is None,
          "tools/dana_mods/%s (v%d) is within FORMER" % (mid, m["version"]))

# 2. the rules, on a made-up FORMER entry
U, U2 = identity.mint(), identity.mint()
probe = hodmod.Patch(man("dm", U, 3)).m
shippedmods.FORMER["dm"] = {"uuid": U, "version": 3, "privileged": shippedmods.privileged(probe)}
tmp = tempfile.mkdtemp()
try:
    b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
    os.makedirs(b)
    open(os.path.join(b, "own.hodmod"), "wb").write(man("own", U2, 1))   # (a mod the tools still ship: a record)
    shippedmods.note(b, hodmod.Patch(open(os.path.join(b, "own.hodmod"), "rb").read()).m)
    store = {}
    M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None, None,
                     lambda c: [])
    M.restore_files = lambda cfg: []

    def fresh():
        M.__dict__.pop("_patches", None)
        M.__dict__.pop("_shipped", None)

    added = os.path.join(d, "hodmods", "dm.hodmod")
    raises(lambda: M.add(man("dm", U, 4, code=True)), "a copy with more powers than the last shipped one: refused",
           "needs:code-patch")
    raises(lambda: M.add(man("dx", U, 4)), "Dana's uuid under another id: refused", "whose id is dm")
    r = M.add(man("dm", U, 2))
    fresh()
    check(not r["update"] and (added, True) in M.paths(), "an added copy (any version) gets the tools' own rules")
    u = M.layout()[2]["dm"]
    check(u["former"] and u["added"] and u["used"] and u["shipped"] is None and u["version"] == 2, "its layout entry")
    raises(lambda: M.remove_update({}, "dm"), "no update to remove (nothing shipped to go back to)", "no added update")
    # a copy an older tools version left in its folder
    left = os.path.join(b, "dm.hodmod")
    open(left, "wb").write(man("dm", U, 5))
    fresh()
    check((left, True) in M.paths() and (added, True) not in M.paths(), "a newer left-over copy is used")
    open(left, "wb").write(man("dm", U, 2))
    fresh()
    check((added, True) in M.paths() and (left, True) not in M.paths(), "on a tie the added copy is used")
    open(left, "wb").write(man("dm", U, 9, code=True))
    fresh()
    lay = M.layout()
    check((added, True) in lay[0] and any(p == left for p, _q, _w in lay[1]),
          "a left-over copy with more powers is refused; the added one is used")
    os.remove(left)
    fresh()
    store["hodmods.json"] = {"dm": {"enabled": False, "options": {}, "order": 0}}
    t, _n = M.remove({}, "dm")
    fresh()
    check(not os.path.exists(added) and all(p != added for p, _b in M.paths()), "an added copy can be deleted")
    open(left, "wb").write(man("dm", U, 3))
    fresh()
    raises(lambda: M.remove({}, "dm"), "a left-over copy in the tools' folder isn't deleted from the Mod Loader",
           "delete that file by hand")
    os.remove(left)
    # another uuid with that id: an ordinary added mod
    M.add(man("dm", identity.mint(), 1))
    fresh()
    check((added, False) in M.paths(), "another uuid with a Dana id: an ordinary added mod (no built-in rules)")
finally:
    shippedmods.FORMER.pop("dm", None)
    shutil.rmtree(tmp, ignore_errors=True)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
