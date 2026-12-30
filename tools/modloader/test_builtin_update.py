"""Updates of the mods that come with the tools (Dana's request 1, 2026-12-02; hodlib/shippedmods.py): Add takes a
newer version of a built-in mod (same uuid and id, higher version, nothing privileged its shipped version lacks), it is
used in the built-in's place while newer, a tools update takes over again, Remove update goes back; refused: another
uuid, another id, an equal or lower version, more powers; files copied into the tools' folder by hand; settings kept;
and tools/modloader/mods/shipped.json matches the shipped files. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_builtin_update.py"""
import os, sys, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import hodmod, identity, shippedmods
from modloader import hodmods
U = identity.mint(); U2 = identity.mint(); U3 = identity.mint()
def man(mid, uuid, version, **kw):
    m = {"format": "hodmod", "format_version": 1, "id": mid, "uuid": uuid, "version": version, "title": mid.title(),
         "author": "Ann", "needs": ["memory-patch"],
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x30F8"},
                                 "expect": "00", "write": "01"}]}]}
    m.update(kw); return hodmod.build_patch(m, {})
fails = []
def check(c, w):
    print(("ok  " if c else "FAIL"), w); c or fails.append(w)
def raises(fn, w, part):
    try: fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (w, e)); return
    check(False, w + ": no error")
tmp = tempfile.mkdtemp()
M = None
def put(data):   # (a tools-folder file rewritten at once: the loader's caches go by size and mtime, which a fast
    open(os.path.join(tmp, "b", "tm.hodmod"), "wb").write(data)   # same-size rewrite can leave unchanged)
    if M is not None:
        M.__dict__.pop("_patches", None)
        M.__dict__.pop("_shipped", None)
try:
    b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d"); os.makedirs(b)
    put(man("tm", U, 7))
    store = {}
    M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None, None, lambda c: [])
    raises(lambda: M.add(man("tm", U, 8)), "legacy (no record): refused", "comes with the tools already")
    shippedmods.note(b, hodmod.Patch(open(os.path.join(b, "tm.hodmod"), "rb").read()).m); put(open(os.path.join(b, "tm.hodmod"), "rb").read())
    check(M.paths() == [(os.path.join(b, "tm.hodmod"), True)], "record: shipped file is built-in")
    raises(lambda: M.add(man("tm", U, 7)), "equal version refused", "higher version")
    raises(lambda: M.add(man("tm", U2, 9)), "another uuid refused", "another uuid")
    raises(lambda: M.add(man("tx", U, 9)), "uuid under another id refused", "under the id tm")
    raises(lambda: M.add(man("tm", U, 9, needs=["memory-patch", "code-patch"])), "extra power refused", "needs:code-patch")
    check("enemy-kit" in shippedmods.privileged({"id": "x", "enemy_kit": {"recipes": []}}) and
          "enemy-kit" not in shippedmods.privileged({"id": "x"}),
          "an enemy kit is a built-in-only power (an update of a mod without one can't add one)")
    r = M.add(man("tm", U, 8))
    check(r["update"] and M.paths() == [(os.path.join(d, "hodmods", "tm.hodmod"), True)], "update used in built-in's place")
    check(M.patch_of("tm").m["version"] == 8, "patch_of gives v8")
    lay = M.layout()[2]["tm"]; check(lay["used"] and lay["added"] and lay["shipped"] == 7, "updates entry")
    raises(lambda: M.add(man("tm", U, 8)), "same update again refused", "in use already")
    # tools update ships v9
    put(man("tm", U, 9))
    shippedmods.note(b, hodmod.Patch(open(os.path.join(b, "tm.hodmod"), "rb").read()).m); put(open(os.path.join(b, "tm.hodmod"), "rb").read())
    check(M.paths() == [(os.path.join(b, "tm.hodmod"), True)] and not M.layout()[2]["tm"]["used"], "tools update takes over")
    put(man("tm", U, 7))
    shippedmods.note(b, hodmod.Patch(open(os.path.join(b, "tm.hodmod"), "rb").read()).m); put(open(os.path.join(b, "tm.hodmod"), "rb").read())
    check(M.paths() == [(os.path.join(d, "hodmods", "tm.hodmod"), True)], "back on v7 tools: the kept v8 update is used again")
    raises(lambda: M.remove({}, "tm"), "a built-in with an update can't be deleted", "remove its update")
    M.restore_files = lambda cfg: []
    store["hodmods.json"] = {"tm": {"enabled": True, "options": {"a": 1}, "order": 0}}
    t, n = M.remove_update({}, "tm")
    check(store["hodmods.json"]["tm"]["enabled"] and store["hodmods.json"]["tm"]["options"] == {"a": 1},
          "remove_update keeps the saved settings (one id)")
    check(M.paths() == [(os.path.join(b, "tm.hodmod"), True)] and not os.listdir(os.path.join(d, "hodmods")), "remove_update: back to shipped")
    # a package that leaves a mod out (the GitHub release): its record entry doesn't count, the mod is added as any other
    shippedmods.note(b, hodmod.Patch(man("gone", U3, 7)).m)
    M.__dict__.pop("_shipped", None)
    r = M.add(man("gone", U3, 7))
    check(not r["update"] and (os.path.join(d, "hodmods", "gone.hodmod"), False) in M.paths(),
          "a recorded mod the package left out: added as an ordinary mod (no built-in powers)")
    os.remove(os.path.join(d, "hodmods", "gone.hodmod"))
    # drop-ins
    put(man("tm", U, 8))
    check(M.paths() == [(os.path.join(b, "tm.hodmod"), True)] and M.layout()[2]["tm"]["added"] is False, "dropped-in v8: an update")
    put(man("tm", U2, 8))
    check(M.paths() == [] and len(M.layout()[1]) == 1, "dropped-in other uuid: refused")
    put(man("tm", U, 8, needs=["memory-patch", "code-patch"]))
    check(M.paths() == [] and "needs:code-patch" in M.layout()[1][0][2], "dropped-in extra power: refused")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
# the tools' record matches their files (make_hodmods.py writes it with each build: a file committed without it would
# be refused by the loader)
mods = os.path.join(HERE, "mods")
rec = shippedmods.load(mods)
check(rec is not None, "tools/modloader/mods/shipped.json is there")
seen = set()
for f in sorted(os.listdir(mods)):
    if f.endswith(hodmod.EXT):
        m = hodmod.Patch(open(os.path.join(mods, f), "rb").read()).m
        seen.add(m["id"])
        check(rec and rec.get(m["id"]) == shippedmods.entry(m), "shipped.json matches %s (v%d)" % (f, m["version"]))
check(rec is not None and set(rec) == seen, "shipped.json names exactly the shipped files")
# a built-in with code-patch (glyphs v9's weapon gate): an update may make only the shipped version's code writes
old = os.path.join(os.path.dirname(HERE), "dana_mods", "glyphs" + hodmod.EXT)   # (the format 1 Glyphs, as if it shipped)
if os.path.isfile(old):
    import copy
    g = hodmod.Patch(open(old, "rb").read()).m
    rec = {"glyphs": shippedmods.entry(g)}
    u = dict(copy.deepcopy(g), version=g["version"] + 1)
    check(shippedmods.update_problem(u, rec["glyphs"]) is None, "glyphs update with the shipped writes: accepted")
    w = u["groups"][0]["writes"][0]
    w["target"] = dict(w["target"], offset=w["target"]["offset"] + 1)
    check("code-write:" in (shippedmods.update_problem(u, rec["glyphs"]) or ""), "glyphs update with another write: refused")
    u = dict(copy.deepcopy(g), version=g["version"] + 1, groups=[], needs=[n for n in g["needs"] if n != "code-patch"])
    check(shippedmods.update_problem(u, rec["glyphs"]) is None, "glyphs update without the gate: accepted")
from hodlib import danamods, version
for name in sorted(n for n in os.listdir(mods) if n.endswith(hodmod.EXT)):
    made = hodmod.Patch(open(os.path.join(mods, name), "rb").read()).m.get("made_with")
    tool = "pack_dana_mods.py" if name[:-len(hodmod.EXT)] in danamods.MODS else "make_hodmods.py"   # (Dana's: written in their folders)
    check(made == version.made_with(tool), "%s was made with this version of the tools (%s): %s" % (name, tool, made))
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
