"""A scan with nothing changed doesn't check the mods again, and everything that did change is noticed
(T-loader-scan-speed-many-mods: hodmods.Mods._patch, charhost/kept.load): a mod file changed, replaced, damaged,
put right or taken away (with the same size and time too), a character host template changed or damaged.
Nothing that was kept is written to a file, and a scan changes none of it. In %TEMP%; the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_scan_again.py"""
import hashlib
import io
import json
import os
import pickle
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from charhost import kept, template as T  # noqa: E402
from hodlib import hodmod, identity, playerhost, testmods2  # noqa: E402
from modloader import hodmods  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def same_stat(path, data):
    """data over the file, which keeps its time (and its size, when data is as long)."""
    st = os.stat(path)
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    return os.stat(path).st_size == st.st_size and os.stat(path).st_mtime_ns == st.st_mtime_ns


def plain(mid, uuid, title):
    """A small mod whose bytes are as long for every title of one length (stored, not packed)."""
    m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": title, "author": "Test",
         "needs": ["memory-patch"],
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                       "rva": "0x30F8"}, "expect": "00", "write": "01"}]}]}
    if uuid:
        m["uuid"] = uuid
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo("hodmod.json"), json.dumps(m))
    return buf.getvalue()


def tree(folder):
    return {os.path.relpath(os.path.join(r, f), folder): hashlib.sha256(open(os.path.join(r, f), "rb").read()).hexdigest()
            for r, _d, fs in os.walk(folder) for f in fs}


READ, CHECKED = [], []   # (the mods and the templates that were really checked)
_patch, _validate = hodmod.Patch.__init__, T.validate


def patch_init(self, source, frozen=None):
    READ.append(source)
    _patch(self, source, frozen)


def validate(t):
    CHECKED.append(t.get("template"))
    return _validate(t)


hodmod.Patch.__init__, T.validate = patch_init, validate
tmp = tempfile.mkdtemp()
real = T.TEMPLATES
try:
    T.TEMPLATES = os.path.join(tmp, "templates")
    shutil.copytree(real, T.TEMPLATES)
    b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
    os.makedirs(b)
    store = {}
    M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None, None,
                     lambda c: [])
    os.makedirs(M.user_dir)
    U = [identity.mint() for _ in range(3)]
    at = [os.path.join(M.user_dir, "m%d.hodmod" % i) for i in range(3)]
    for i in (0, 1):
        open(at[i], "wb").write(plain("m%d" % i, U[i], "Title A"))
    open(at[2], "wb").write(plain("m2", None, "Title A"))   # (no uuid: never loads)
    hosted = {}
    for m in (testmods2.rusty(1), testmods2.nathan(1)):   # (both are played on a character host template)
        path = os.path.join(M.user_dir, m[0]["id"] + ".hodmod")
        open(path, "wb").write(testmods2.pack(*m))
        hosted[m[0]["id"]] = path
    cfg = {}

    def scan():
        READ.clear()
        CHECKED.clear()
        return {m["id"]: m for m in M.list(cfg)}

    def broken(got, path):
        e = got.get("file:" + os.path.basename(path))
        return bool(e and e.get("broken") and e["reason"])

    # 1. nothing changed
    first = scan()
    check({"m0", "m1"} | set(hosted) | {"file:m2.hodmod"} == set(first) and broken(first, at[2]), "every mod is listed: %s" % sorted(first))
    os.remove(at[2])
    check(len(READ) == 5 and CHECKED and len(CHECKED) == len(set(CHECKED)),
          "the first scan checks each mod once (%d) and each template once (%d)" % (len(READ), len(CHECKED)))
    store["hodmods.json"] = {k: {"enabled": True, "options": {}, "order": i} for i, k in enumerate(sorted(first))}
    was = {k: hashlib.sha256(pickle.dumps((m["patch"].m, m["patch"].files))).hexdigest() for k, m in scan().items()}
    files = tree(tmp)
    again = scan()
    check(READ == [] and CHECKED == [], "a scan with nothing changed checks no mod and no template again")
    check(tree(tmp) == files, "and writes no file: what is kept is in memory only")
    check(was == {k: hashlib.sha256(pickle.dumps((m["patch"].m, m["patch"].files))).hexdigest() for k, m in again.items()},
          "scans with the mods on change nothing of what is kept")
    check([(m["id"], m["status"], m["reason"], m["title"]) for m in again.values()] ==
          [(m["id"], m["status"], m["reason"], m["title"]) for m in scan().values()], "and the answer is the same")

    # 2. a changed file with the same size and the same time
    good = open(at[0], "rb").read()
    check(same_stat(at[0], plain("m0", U[0], "Title B")), "(the changed file has the old one's size and time)")
    check(scan()["m0"]["title"] == "Title B" and len(READ) == 1, "a changed file: noticed, the only one checked again")
    # 3. replaced by another mod, the same size and time
    other = identity.mint()
    check(same_stat(at[0], plain("mx", other, "Title C")), "(so has the other mod's)")
    got = scan()
    check("m0" not in got and got["mx"]["uuid"] == other, "a file replaced by another mod: the other one is listed")
    check(M.patch_of("m0") is None and M.patch_of("mx").m["title"] == "Title C", "patch_of too")
    # 4. damaged (one byte; cut off), and put right again
    bad = bytearray(good)
    bad[good.index(b"Title A")] ^= 1   # (the zip's own check finds it)
    check(same_stat(at[0], bytes(bad)), "(so has the damaged one)")
    got = scan()
    check(broken(got, at[0]), "one damaged byte: listed as broken (%s)" % got.get("file:m0.hodmod", {}).get("reason"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_LZMA) as z:
        z.writestr("hodmod.json", json.dumps({"id": "m0", "pad": "x" * 400}))
    packed = bytearray(buf.getvalue())
    packed[30 + len("hodmod.json") + 12:30 + len("hodmod.json") + 24] = b"\xff" * 12
    open(at[0], "wb").write(bytes(packed))
    check(broken(scan(), at[0]), "damaged inside another packing (LZMA): listed as broken too")
    open(at[0], "wb").write(good)
    same_stat(at[0], good[:len(good) // 2])
    got = scan()
    check(broken(got, at[0]) and "m1" in got, "a file cut off in the middle: listed as broken, the others stay")
    check(broken(scan(), at[0]), "and it stays broken at the next scan")
    same_stat(at[0], good)
    check(scan()["m0"]["title"] == "Title A", "put right with the old size and time: listed again")
    # 5. gone, and back
    os.remove(at[0])
    check("m0" not in scan() and at[0] not in M._patches, "a file taken away: gone from the list and from memory")
    open(at[0], "wb").write(good)
    check("m0" in scan(), "put back: there again")

    # 6. the templates
    used = {k: next(h["host"] for h in hodmod.host_characters(again[k]["patch"].m)) for k in hosted}
    name = used[sorted(hosted)[0]]
    path = os.path.join(T.TEMPLATES, name + ".json")
    raw = open(path, "rb").read()
    a = kept.load(name)
    a["states"].clear()
    a["def"]["fields"]["id"]["stock"] = "spoiled"
    check(kept.load(name)["states"] and kept.load(name) == json.loads(raw.decode("utf-8")), "a caller's changes to a template stay its own")
    CHECKED.clear()
    changed = raw.replace(b'"states"', b'"stat3s"', 1)
    check(changed != raw and same_stat(path, changed), "(a template damaged with the same size and time)")
    try:
        kept.load(name)
        check(False, "a damaged template is refused")
    except T.TemplateError as e:
        check(CHECKED == [name], "a damaged template is refused (%s)" % str(e)[:80])
    on_it = [k for k in hosted if used[k] == name]

    def anew(what):   # (the list again: its mods checked again, and the answer of a Mod Loader that kept nothing)
        got = scan()
        read = len(READ)
        was, kept._LOADED, M._patches = kept._LOADED, {}, {}
        same = [(k, m["status"], m["reason"]) for k, m in got.items()] == \
            [(k, m["status"], m["reason"]) for k, m in scan().items()]
        kept._LOADED = was
        check(on_it and read >= len(hosted) and same, "%s: every mod is checked again (%d), as at a first start" % (what, read))
    anew("a damaged template")
    same_stat(path, raw)
    anew("put right")
    os.remove(path)
    try:
        kept.load(name)
        check(False, "a template that is gone is refused")
    except T.TemplateError as e:
        check("no character host template" in str(e), "a template that is gone is refused (%s)" % e)
    anew("a template that is gone")
    open(path, "wb").write(raw)
    anew("put back")
    scan()
    check(READ == [] and CHECKED == [] and kept.load(name) == json.loads(raw.decode("utf-8")), "and then nothing is checked again")

    # 7. the details of the characters: what many of them share is looked at once in a scan, and again in the next one
    p = scan()[on_it[0]]["patch"]
    who = [h["uuid"] for h in hodmod.host_characters(p.m)]
    asked, state, pending = [], ["placed"], playerhost.pending_image

    def image(*a, **k):
        asked.append(a)
        return state[0]
    playerhost.pending_image = image
    try:
        def states(seen):
            return [e["state"] for e in M.hosts_for_page(p, {"plan": {"seatless_bases": dict.fromkeys(who, 1)}}, "x.exe",
                                                         None, seen)]
        one = {}
        check(states(one) + states(one) == ["placed"] * 2 * len(who) and len(asked) == 1,
              "two mods on one template image: it is looked at once in a scan")
        state[0] = "building"
        check(states({}) == ["building"] * len(who) and len(asked) == 2, "and again in the next scan")
    finally:
        playerhost.pending_image = pending
finally:
    T.TEMPLATES = real
    hodmod.Patch.__init__, T.validate = _patch, _validate
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILED: %s" % fails if fails else "all ok")
sys.exit(bool(fails))
