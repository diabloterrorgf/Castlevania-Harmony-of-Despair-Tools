"""The character host build (tools/charhost/build.py and hodlib/playerhost.py's character hosts; piece H3 of
docs/research/CHARACTER_HOST_DESIGN.md).

  .venv/Scripts/python.exe -I tools/charhost/test_build.py
Always (temp folders and test_playerhost's fake game, proxy and runtime; nothing next to a real game, the real
approved.json untouched): the template module reader, the host key, the manifest's markup characters
(hosts_of_mod), the cache (find_host), placing a host into a package (its clone, library and description; another
seat's host taken out, a carried module never), enemyproxy listing it with its seat's line, ensure_host's states and
background build, and the mod's status. With the development checkout's DLC 15 dllSimon.dll (skipped cleanly
without it): the clone for seats 12-15 (every check of build.clone), the same bytes twice, and refusals of a changed
module or image.
"""
import copy
import hashlib
import json
import os
import shutil
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from charhost import build as B, template as T  # noqa: E402
from hodlib import enemyproxy as ep, playerhost as ph, playermodule as pm, relocmodule, xexclone  # noqa: E402
from hodlib import enemyclone  # noqa: E402
from hodlib.charmodules import ANY  # noqa: E402
from hodlib import test_playerhost as TP  # noqa: E402

FAILS = TP.FAILS
check = TP.check
write = TP.write
SIMON = T.load("simon")
U = "8b5f0d0e-0000-4000-8000-00000000c013"


def raises(fn, what, text="", exc=B.HostBuildError):
    TP.raises(fn, what, text, exc)


# ------------------------------------------------------------------------------------------------ pure parts
def reader_and_key():
    t = SIMON
    raises(lambda: B.template_module(t, lambda p: None), "the template module not installed",
           "needs Simon's DLC (package 15)")
    raises(lambda: B.template_module(t, lambda p: b"XEX2 another version"), "another file at its path",
           "another version of DLC package 15")
    raises(lambda: B.template_module(t, lambda p: (_ for _ in ()).throw(OSError("denied"))), "a reader that fails",
           "needs Simon's DLC")
    seen = []
    raises(lambda: B.template_module(t, lambda p: seen.append(p)), "the path asked for", "needs Simon's DLC")
    check(seen == ["dlc:15/data/player/dllSimon.dll"], "the reader is asked for the template's path (%s)" % seen)
    keys = {s: B.host_key(t, s) for s in T.SEATS}
    check(len(set(keys.values())) == 4 and all(len(k) == 64 for k in keys.values()), "one host key per seat")
    check(B.host_key(t, 13) == keys[13], "the key is stable")
    t2 = copy.deepcopy(t)
    t2["patches"][1]["value"] = "data/opd/player/chostx{seat}/p_bod.opd"
    check(B.host_key(t2, 13) != keys[13], "a changed patch changes the key")
    t3 = copy.deepcopy(t)
    t3["module"]["sha256"] = "0" * 64
    check(B.host_key(t3, 13) != keys[13], "another template module changes the key")
    raises(lambda: B.clone(t, b"XEX2", 16), "seat 16 refused", "not a character seat")
    raises(lambda: B.clone(t, b"XEX2 not simon", 13), "another module refused", "sha256 differs")


def real_clone():
    path = T.default_module(SIMON)
    if not path:
        print("skip  the real clone (no DLC 15 dllSimon.dll in the development checkout)")
        return
    with open(path, "rb") as f:
        src = f.read()
    image = xexclone.unpack_bytes(src, "dllSimon.dll")
    shas = set()
    for seat in T.SEATS:
        sc = pm.seat_constants(seat)
        out, rep = B.clone(SIMON, src, seat, unpack=lambda b, name: image)
        pe = struct.unpack_from(">I", out, 8)[0]
        a, now = pm.id_function(out, sc["image_base"], T.num(SIMON["module"]["vtable_rva"]))
        names = T.seat_names(SIMON, seat)
        ok = (now == seat and rep["image_base"] == "0x%08X" % sc["image_base"] and rep["pe_name"] == sc["pe_name"]
              and len(rep["patches"]) == len(SIMON["patches"])
              and all(out[pe + T.num(p["rva"]):].startswith(names[p["name"]].encode() + b"\0")
                      for p in SIMON["patches"] if p["kind"] == "string")
              and T.check_image(SIMON, out[pe:], sc["image_base"], seat) == [])
        check(ok, "seat %d: the clone at 0x%08X answers id %d, its names are the seat's (%s), every check holds"
              % (seat, sc["image_base"], now, names["body_sprite"]))
        shas.add(rep["sha256"])
        if seat == 13:
            again, _ = B.clone(SIMON, src, 13, unpack=lambda b, name: image)
            check(again == out, "seat 13 twice: the same bytes")
            placed_at = pm.placement(sc["image_base"], pm.xex_image_size(out), pm.pe_sections(out)[".text"][1],
                                     slot=sc["slot"])
            check(placed_at[0] >= sc["image_base"] + rep["size"] - pe, "seat 13's image and call table fit its slot")
    check(len(shas) == 4, "four seats, four different clones")
    bad = bytearray(image)
    o = T.num(SIMON["patches"][1]["rva"])
    bad[o:o + 4] = b"DATA"
    raises(lambda: B.clone(SIMON, src, 13, unpack=lambda b, name: bytes(bad)), "a changed stock string refused",
           "doesn't match the simon template")
    bad = bytearray(image)
    o = T.num(SIMON["patches"][0]["rva"])
    bad[o + 3] = 11
    raises(lambda: B.clone(SIMON, src, 13, unpack=lambda b, name: bytes(bad)), "a changed id function refused",
           "doesn't match")
    raises(lambda: B.clone(SIMON, src, 13, unpack=lambda b, name: image[:-0x10000]), "a short image refused", "")


# ------------------------------------------------------------------------------------------------ the manifest
def manifest(seat=13, form="list", host="simon"):
    bc = {"id": "ninja", "character": U, "host": host, "scripts": ["ninja"]}
    return {"id": "ninja", "packages": [{"id": "ninja"}],
            "characters": [{"uuid": U, "name": "Ninja", "seat": seat, "package": "ninja"}],
            "behaviour": {"api": 1, "characters": [bc] if form == "list" else {"ninja": bc}}}


def hosts():
    E = ph.PlayerHostError
    h = ph.hosts_of_mod(manifest())
    check(h == [({"id": "ninja"}, {"host": "simon", "character": U, "seat": 13})], "a markup character's host (%s)" % h)
    check(ph.hosts_of_mod(manifest(form="dict"))[0][1]["host"] == "simon", "the Mod Loader's object form too")
    check(ph.hosts_of_mod(manifest(), seats={U: 15})[0][1]["seat"] == 15, "this start's seat comes first")
    check(ph.hosts_of_mod({"packages": [{"id": "x"}]}) == [] and ph.hosts_of_mod(None) == [], "none: []")
    m = manifest()
    m["characters"][0]["package"] = "gone"
    TP.raises(lambda: ph.hosts_of_mod(m), "a character whose package isn't the mod's", "is not one of the mod's", E)
    TP.raises(lambda: ph.hosts_of_mod(manifest(seat=16)), "seat 16", "no seat 12-15", E)
    TP.raises(lambda: ph.hosts_of_mod(manifest(seat=None)), "no seat", "no seat 12-15", E)
    TP.raises(lambda: ph.hosts_of_mod(manifest(host="nohost")), "an unknown template", "no character host template", E)
    TP.raises(lambda: ph.hosts_of_mod(manifest(host="../x")), "a bad template name", "not a template name", E)
    info = ph.host_info(SIMON, 13)
    check(set(info) == set(ph.HOST_FIELDS) and info["host_key"] == B.host_key(SIMON, 13), "host_info")


# ------------------------------------------------------------------------------------------------ cache and package
def host_entry(g, seat=13, guest=b"XEX2 host clone 13", lib=b"MZ host library 13", stamp="6AF3B5DA00D40000"):
    """A cache entry as playerhost.build(host=) leaves it."""
    sc = pm.seat_constants(seat)
    sha = hashlib.sha256(guest).hexdigest()
    info = ph.host_info(SIMON, seat)
    d = os.path.join(g.cache, "%s-s%d-checkout-%s-h%s" % (sha[:16], seat, stamp, info["host_key"][:8]))
    write(os.path.join(d, sc["library"]), lib)
    write(os.path.join(d, ph.GUEST), guest)
    write(os.path.join(d, "%s.harmonyrecomp.json" % sc["name"]), json.dumps({
        "name": sc["name"], "guest_path": sc["guest_path"], "pe_name": sc["pe_name"], "library": sc["library"],
        "image_base": "0x%08X" % sc["image_base"], "modules_line": sc["modules_line"]}))
    write(os.path.join(d, ph.ENTRY), json.dumps(dict(info, **{
        "dll_sha256": sha, "library_sha256": hashlib.sha256(lib).hexdigest(), "source": "root", "tag": None,
        "runtime": stamp, "mod": None, "made": time.time(), "extra_sha256": ph.extra_digest(None), "seat": seat})))
    return d


def package(g, n):
    folder = os.path.join(g.market, "HoDGameMod_%02d" % n)
    write(os.path.join(folder, "000info", "package%02d.dat" % n), b"\0")
    return folder


def seats_proxy(g):
    write(g.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK_SEATS + b"\0dev build")
    ph._PROXY["key"] = None


def cache_and_place():
    g = TP.Game()
    try:
        seats_proxy(g)
        hk = B.host_key(SIMON, 13)
        check(ph.find_host(g.rt, hk, 13, g.cache) is None, "nothing cached: no host")
        d = host_entry(g)
        hit = ph.find_host(g.rt, hk, 13, g.cache)
        check(hit and hit[0] == d, "the cached host is found by its key and seat")
        check(ph.find_host(g.rt, hk, 14, g.cache) is None and ph.find_host(g.rt, "0" * 64, 13, g.cache) is None,
              "not for another seat or key")
        write(os.path.join(d, ph.GUEST), b"XEX2 changed")
        check(ph.find_host(g.rt, hk, 13, g.cache) is None, "a changed clone in the cache: not used")
        write(os.path.join(d, ph.GUEST), b"XEX2 host clone 13")
        check(ph.find(g.rt, hashlib.sha256(b"XEX2 host clone 13").hexdigest(), cache=g.cache, seat=13) is not None,
              "(the entry is a seat-13 player module build to find() too)")
        folder = package(g, 70)
        lib = ph.place_host(folder, hit)
        dll = os.path.join(folder, "data", "player", "dllTest13.dll")
        info = json.load(open(ph._info_path(folder, 13), encoding="utf-8"))
        check(os.path.isfile(dll) and open(dll, "rb").read() == b"XEX2 host clone 13" and os.path.isfile(lib),
              "place_host: the clone is the package's seat-13 module file, the library beside its description")
        check(info.get("host") == "simon" and info.get("host_key") == hk and info.get("seat") == 13
              and info.get("dll_sha256") == hashlib.sha256(b"XEX2 host clone 13").hexdigest(),
              "the description names the host, its key and the clone's sha")
        check(ph.placed_host(folder, g.rt, hk, 13), "placed_host")
        check(not ph.placed_host(folder, g.rt, B.host_key(SIMON, 14), 13), "not for another key")
        pms = ep.package_player_modules(g.market, "harmonyrecomp")
        check(len(pms) == 1 and pms[0][1]["host"] == "simon" and pms[0][1]["host_key"] == hk
              and ep.player_line(pms[0][1]) == pm.seat_constants(13)["modules_line"],
              "enemyproxy lists the host with seat 13's line (%s)" % (pms and ep.player_line(pms[0][1])))
        bad = json.load(open(ph._info_path(folder, 13), encoding="utf-8"))
        check(ep._clean_player_info(dict(bad, host="Simon!"), "harmonyrecomp") is None
              and ep._clean_player_info(dict(bad, host_key="x"), "harmonyrecomp") is None,
              "a description with a bad host field is not used")
        check(ep._clean_player_info({k: v for k, v in bad.items() if k not in ph.HOST_FIELDS}, "harmonyrecomp")
              .get("host") is None, "(a plain seat module's description: no host)")
        # the character moves to seat 14: seat 13's host files go
        d14 = host_entry(g, 14, b"XEX2 host clone 14", b"MZ host library 14")
        ph.place_host(folder, ph.find_host(g.rt, B.host_key(SIMON, 14), 14, g.cache))
        check(not os.path.exists(dll) and not os.path.exists(ph._info_path(folder, 13))
              and not os.path.exists(os.path.join(folder, "hodmods", "harmonyrecomp", pm.seat_constants(13)["library"]))
              and ph.placed_host(folder, g.rt, B.host_key(SIMON, 14), 14),
              "a host placed for seat 14 takes seat 13's host out")
        check([i["seat"] for _, i, _ in ep.package_player_modules(g.market, "harmonyrecomp")] == [14], "only seat 14 listed")
        # a module the package carries (no host in its description) is never taken out
        other = TP.Game.package(g, 71)
        ph.place(other, g.cached() and ph.find(g.rt, hashlib.sha256(b"XEX2 nathan module v1").hexdigest(),
                                                cache=g.cache), hashlib.sha256(b"XEX2 nathan module v1").hexdigest())
        ph._drop_hosts(other, 13)
        check(os.path.isfile(ph._info_path(other, 12)), "_drop_hosts leaves a carried module alone")
        import shutil
        shutil.rmtree(os.path.join(folder, "000info"))
        TP.raises(lambda: ph.place_host(folder, ph.find_host(g.rt, B.host_key(SIMON, 14), 14, g.cache)),
                  "a package taken out", "no longer installed", ph.PackageGone)
        del d14
    finally:
        g.close()


# ------------------------------------------------------------------------------------------------ ensure and status
class Stubs:
    def __init__(self, module=b"SIMON"):
        self.saved = (B.template_module, B.clone, ph.build)
        self.module = module
        B.template_module = lambda t, read: self._module()
        B.clone = lambda t, src, seat, unpack=None, values=None: (b"XEX2 host clone %d" % seat, {})
        self.built = []

    def _module(self):
        if self.module is None:
            raise B.HostBuildError(SIMON["module"]["missing"])
        return self.module

    def close(self):
        B.template_module, B.clone, ph.build = self.saved


def ensure_checks():
    g = TP.Game()
    st = Stubs()
    try:
        seats_proxy(g)
        hb = {"host": "simon", "character": U, "seat": 13}
        folder = package(g, 72)
        r = ph.ensure_host(folder, hb, os.path.join(g.root, "nogame", "x.exe"), g.market, cache=g.cache)
        check(r["state"] == "unusable" and "built for OpenHoD" in r["text"], "no OpenHoD: unusable")
        r = ph.ensure_host(os.path.join(g.market, "gone"), hb, g.exe, g.market, cache=g.cache)
        check(r["state"] == "unusable" and "not installed" in r["text"], "package not installed: unusable")
        st.module = None
        r = ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache)
        check(r["state"] == "unusable" and "needs Simon's DLC" in r["text"], "no template module: unusable (%s)" % r)
        st.module = b"SIMON"
        ph.builder = lambda fresh=False: (None, "no kit (Enemy Maker)")
        r = ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache)
        check(r["state"] == "needs-kit", "no builder: needs-kit")
        check(ph.pending_host(folder, hb, g.exe, cache=g.cache) is None, "pending: nothing")
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        calls = []

        def fake_build(src, runtime, mod=None, cache=None, work=None, log=print, profile=None, extra=None, seat=12,
                       id_vtable=None, host=None):
            calls.append((open(src, "rb").read(), seat, id_vtable, host))
            time.sleep(0.2)
            if not ph.find_host(g.rt, host["host_key"], seat, g.cache):
                host_entry(g, seat)
            return ph.find_host(g.rt, host["host_key"], seat, g.cache)
        ph.build = fake_build
        done = []
        r = ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache, then=lambda s, m: done.append((s, m)))
        check(r["state"] == "building", "a builder: building in the background")
        check(ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache)["state"] == "building"
              and ph.pending_host(folder, hb, g.exe, cache=g.cache) == "building", "… still building")
        for _ in range(100):
            if done:
                break
            time.sleep(0.05)
        check(done == [("done", "")], "the build ended (%s)" % done)
        check(calls and calls[0][:3] == (b"XEX2 host clone 13", 13, 0x28E8) and calls[0][3] == ph.host_info(SIMON, 13),
              "it built seat 13's clone with the template's vtable and the host fields")
        check(ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache)["state"] == "ready"
              and ph.pending_host(folder, hb, g.exe, cache=g.cache) == "placed", "then ready (placed)")
        f2 = package(g, 73)
        check(ph.pending_host(f2, hb, g.exe, cache=g.cache) == "cached", "another package: cached")
        check(ph.ensure_host(f2, hb, g.exe, g.market, cache=g.cache)["state"] == "ready"
              and os.path.isfile(os.path.join(f2, "data", "player", "dllTest13.dll")),
              "… placed from the cache with no build")
        # a failed build
        ph.build = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("codegen broke"))
        hb15 = dict(hb, seat=15)
        done.clear()
        ph.ensure_host(folder, hb15, g.exe, g.market, cache=g.cache, then=lambda s, m: done.append(s))
        for _ in range(100):
            if done:
                break
            time.sleep(0.05)
        r = ph.ensure_host(folder, hb15, g.exe, g.market, cache=g.cache)
        check(r["state"] == "failed" and "codegen broke" in r["text"], "a failed build is told once (%s)" % r["text"])
    finally:
        st.close()
        g.close()


def status_checks():
    g = TP.Game()
    st = Stubs()
    try:
        m = manifest()
        ph.builder = lambda fresh=False: (None, "no compiler")
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "seats 13-15" in s[1], "a proxy without seats 13-15: can't be on")
        seats_proxy(g)
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == ph.STATUS and "host module" in s[1], "no builder, nothing cached: can't be built here (%s)"
              % (s and s[1]))
        st.module = None
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "needs Simon's DLC (package 15)" in s[1], "no DLC 15: incompatible")
        st.module = b"SIMON"
        host_entry(g)
        check(ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache) is None,
              "a host cached for the seat: it can be on without a kit or the DLC module's check")
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache, seats={U: 14})
        check(s and s[0] == ph.STATUS, "on another seat this start: that seat's host is needed")
        ph.builder = lambda fresh=False: ({"source": "kit", "tag": "v0.6.0"}, "")
        check(ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache, seats={U: 14}) is None,
              "… a kit here: fine (built on Install)")
        m2 = manifest()
        m2["packages"][0]["player_module"] = dict(TP.GOOD)
        s = ph.status(m2, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "no module of its own" in s[1], "a host package with a module refused")
        m3 = manifest(seat=12)
        m3["packages"].append({"id": "nathan", "player_module": dict(TP.GOOD)})
        s = ph.status(m3, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "seat 12 gets two player modules" in s[1], "a seat clash refused")
        m4 = manifest()
        m4["characters"].append({"uuid": U[:-1] + "4", "seat": 14, "package": "ninja"})
        m4["behaviour"]["characters"].append({"character": U[:-1] + "4", "host": "simon"})
        s = ph.status(m4, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "more than one character" in s[1], "two hosts in one package refused")
        s = ph.status(manifest(host="nohost"), g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "no character host template" in s[1], "an unknown template refused")
    finally:
        st.close()
        g.close()


# ------------------------------------------------------------------------------------------------ template images
# (OpenHoD "char-modules", docs/research/OPENHOD_CHAR_MODULES.md T-3: one image per template at a player slot)
P5 = 0x89380000


def image_keys():
    k = B.image_key(SIMON, P5)
    check(len(k) == 64 and k == B.image_key(SIMON, P5) and k != B.image_key(SIMON, 0x85700000)
          and k not in {B.host_key(SIMON, s) for s in T.SEATS}, "image_key: per base, never a seat host's key")
    sh = T.load("shanoa")
    check(B.image_key(sh, P5, {"package_weapon_index": 0x40}) != B.image_key(sh, P5)
          and B.image_key(SIMON, P5, {"package_weapon_index": 0x40}) == k, "baked values count only where used")
    check(B.image_values(sh, {"package_weapon_index": 7, "x": 1, T.WEAPON_ART_VALUE: None}) ==
          {"package_weapon_index": 7}, "image_values keeps the template's host values")
    raises(lambda: B.image_clone(SIMON, b"XEX2", P5), "another module refused", "sha256 differs")
    ps = T.seat_patches(SIMON, None, P5, seatless=True)
    check([p["name"] for p in ps] == ["id"] and ps[0]["new"] == struct.pack(">II", 0x38600000 | T.SEATLESS_ID,
                                                                              0x4E800020),
          "Simon's image patches: the id placeholder only (strings stock: the fork answers them)")
    so = T.load("soma")
    names = [p["name"] for p in T.seat_patches(so, None, P5, seatless=True)]
    check("package_files" in names and "body_sprite" not in names and not any(n.startswith("voice_cues") for n in names),
          "Soma's: id stub and package_files kept, names left out (%s)" % names)
    TP.raises(lambda: T.seat_patches(SIMON, None, None, seatless=True), "no base refused", "image base",
              T.TemplateError)
    ic = pm.image_constants("data/player/dllhsimon.dll", P5)
    check(ic["modules_line"] == "module data/player/dllhsimon.dll|dllhsimon.dll|modules\\harmonyrecomp_dllhsimon.dll"
          "|0x89380000" and ic["library"] == "harmonyrecomp_dllhsimon.dll" and ic["seat"] is None
          and ic["slot"] == (P5, P5 + 0x200000, "player slot 0x89380000"), "image_constants (%s)" % ic["modules_line"])
    TP.raises(lambda: pm.image_constants("data/player/dlltest13.dll", P5), "a seat path refused", "player module",
              pm.PlayerModuleError)
    TP.raises(lambda: pm.image_constants("data/player/dllhsimon.dll", 0x85800000), "another base refused",
              "player slot", pm.PlayerModuleError)


def real_images():
    done = 0
    for name in T.names():
        t = T.load(name)
        path = T.default_module(t)
        if not path:
            continue
        with open(path, "rb") as f:
            src = f.read()
        image = xexclone.unpack_bytes(src, t["module"]["file"])
        values = {"package_weapon_index": 0x2A} if "package_weapon_index" in T.host_values(t) else None
        out, rep = B.image_clone(t, src, P5, unpack=lambda b, nm: image, values=values)
        pe = struct.unpack_from(">I", out, 8)[0]
        a, now = pm.id_function(out, P5, T.num(t["module"]["vtable_rva"]))
        strings_stock = all(out[pe + T.num(p["rva"]):].startswith(p["stock"].encode())
                            for p in t["patches"] if p["kind"] == "string")
        ok = (now == T.SEATLESS_ID and rep["pe_name"] == "dllh%s.dll" % name and rep["seat"] is None
              and strings_stock and T.check_image(t, out[pe:], P5, values=values, seatless=True) == []
              and rep["values"] == (values or {}))
        if values:
            ok = ok and all(struct.unpack_from(">I", out, pe + T.num(r))[0] & 0xFFFF == 0x2A
                            for p in t["patches"] if p["kind"] == "imm16" for r in p["rvas"])
        ic = pm.image_constants("data/player/dllh%s.dll" % name, P5)
        fit = pm.placement(P5, pm.xex_image_size(out), pm.pe_sections(out)[".text"][1], slot=ic["slot"])
        small = pm.placement(0x836C0000, pm.xex_image_size(out), pm.pe_sections(out)[".text"][1],
                             slot=pm.image_constants("data/player/dllh%s.dll" % name, 0x836C0000)["slot"])
        check(ok and fit and small, "%s: the template image at 0x%08X answers id %d, its names stock, values %s, every "
              "check holds, it fits a full and the small P0 slot" % (name, P5, now, rep["values"]))
        # (an image that runs at any address is moved by its own library: the same bytes as one made there)
        from hodlib import charmodules, relocmodule
        at = lambda base: B.image_clone(t, src, base, unpack=lambda b, nm: image, values=values)[0]
        stored = at(charmodules.ANY_STORED)
        sites = relocmodule.reloc(stored, at(charmodules.ANY_OTHER))
        check(all(relocmodule.move(stored, sites, base) == at(base) for base, _ in charmodules.PLAYER_SLOTS),
              "%s: the image stored at 0x%08X, moved to each of the 11 player slots, is the one made there (%d places)"
              % (name, charmodules.ANY_STORED, len(sites.sites)))
        if name == "simon":
            again, _ = B.image_clone(t, src, P5, unpack=lambda b, nm: image)
            check(again == out, "simon twice: the same bytes")
            other, _ = B.image_clone(t, src, 0x85700000, unpack=lambda b, nm: image)
            check(other != out, "another base: other bytes")
        done += 1
    if not done:
        print("skip  the real template images (no template modules in the development checkout)")


def image_entry(g, base=P5, guest=b"XEX2 simon image", lib=b"MZ simon image library", stamp="6AF3B5DA00D40000",
                values=None, name="simon", anywhere=False):
    """A cached template image build as playerhost.build leaves it; anywhere: one that runs at any address
    (base charmodules.ANY: its file stored at charmodules.ANY_STORED, "relocatable" in its description)."""
    t = T.load(name)
    ic = pm.image_constants("data/player/dllh%s.dll" % name, ANY if anywhere else base)
    sha = hashlib.sha256(guest).hexdigest()
    info = ph.image_info(t, ANY if anywhere else base, values)
    d = os.path.join(g.cache, "%s-dllh%s-%08X-checkout-%s-h%s" % (sha[:16], name, ic["image_base"], stamp,
                                                                   info["host_key"][:8]))
    write(os.path.join(d, ic["library"]), lib)
    write(os.path.join(d, ph.GUEST), guest)
    write(os.path.join(d, "%s.harmonyrecomp.json" % ic["name"]), json.dumps(dict({
        "name": ic["name"], "guest_path": ic["guest_path"], "pe_name": ic["pe_name"], "library": ic["library"],
        "image_base": "0x%08X" % ic["image_base"], "modules_line": ic["modules_line"]},
        **({"relocatable": True, "layout": relocmodule.LAYOUT} if anywhere else {}))))
    write(os.path.join(d, ph.ENTRY), json.dumps(dict(info, **{
        "dll_sha256": sha, "library_sha256": hashlib.sha256(lib).hexdigest(), "source": "root", "tag": None,
        "runtime": stamp, "mod": None, "made": time.time(), "extra_sha256": ph.extra_digest(None), "seat": None,
        "image": ic["guest_path"], "image_base": ic["image_base"], "relocatable": anywhere})))
    return d, ic


def image_cache_and_place():
    g = TP.Game()
    try:
        hk = ph.image_info(SIMON, P5)["host_key"]
        ic = pm.image_constants("data/player/dllhsimon.dll", P5)
        check(ph.find_image(g.rt, hk, ic, g.cache) is None, "nothing cached: no image")
        d, _ = image_entry(g)
        hit = ph.find_image(g.rt, hk, ic, g.cache)
        check(hit and hit[0] == d, "the cached image is found by its key and base")
        check(ph.find_image(g.rt, hk, pm.image_constants("data/player/dllhsimon.dll", 0x85700000), g.cache) is None,
              "not for another base")
        f1, f2 = package(g, 80), package(g, 81)
        seat_host = host_entry(g, 13)   # (f1 had a seat host from a seated start: taken out)
        ph.place_host(f1, ph.find_host(g.rt, B.host_key(SIMON, 13), 13, g.cache))
        for f in (f1, f2):
            ph.place_image(f, hit, ic)
        check(not os.path.exists(os.path.join(f1, "data", "player", "dllTest13.dll"))
              and not os.path.exists(ph._info_path(f1, 13)), "place_image takes a seat host out")
        check(all(ph.placed_image(f, g.rt, hk, ic) for f in (f1, f2))
              and open(os.path.join(f1, "data", "player", "dllhsimon.dll"), "rb").read() == b"XEX2 simon image",
              "place_image: the image and its library in both packages")
        check(not ph.placed_image(f1, g.rt, ph.image_info(SIMON, 0x85700000)["host_key"], ic), "not for another key")
        pd = os.path.join(f1, "data", "player")
        check("dllHsimon.dll" in os.listdir(pd), "the image's name on disk holds the def's Hsimon (%s)" % os.listdir(pd))
        # an older install: the lower-case name and the all-zero stand-in (B-fork-seatless-standin)
        os.rename(os.path.join(pd, "dllHsimon.dll"), os.path.join(pd, "dllhsimon.dll"))
        check("dllhsimon.dll" in os.listdir(pd) and not ph.placed_image(f1, g.rt, hk, ic)
              and len(ep.package_player_images(g.market, "harmonyrecomp")) == 1, "the old spelling is not in place")
        ph.place_image(f1, hit, ic)
        check([x for x in os.listdir(pd) if x.lower().endswith(".dll")] == ["dllHsimon.dll"]
              and ph.placed_image(f1, g.rt, hk, ic), "placed again: the name on disk really changes")
        standin, real = (os.path.join(pd, "dllHsimon_c%s.dll" % t) for t in ("1A2B3C4D", "1A2B3C4E"))
        open(standin, "wb").write(bytes(512))
        open(real, "wb").write(b"XEX2" + bytes(508))
        check(not ph.placed_image(f1, g.rt, hk, ic), "a stand-in left: placed again")
        ph.place_image(f1, hit, ic)
        check(not os.path.exists(standin) and os.path.exists(real) and ph.placed_image(f1, g.rt, hk, ic),
              "the stand-in goes, a file with content stays")
        os.remove(real)
        # a declared character with no image: said, only on OpenHoD
        f0 = package(g, 79)
        with open(os.path.join(f0, "openhod_ids.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "characters": [{"uuid": "u", "name": "Ann", "module": {"template": "simon"}}]}, f)
        rt_of = ep.runtime_of
        try:
            said = [x for x in ep.plan(g.exe, g.market)["problems"] if "Ann" in x]
            ep.runtime_of = lambda exe: (rt_of(exe)[0], "hodfork")
            told = [x for x in ep.plan(g.exe, g.market)["problems"] if "Ann" in x]
        finally:
            ep.runtime_of = rt_of
        check(not said and len(told) == 1 and "left out of the game" in told[0], "no image: left out, said (%s)" % told)
        pms = ep.package_player_images(g.market, "harmonyrecomp")
        check(len(pms) == 2 and all(i["image"] and i["host"] == "simon" for _, i, _ in pms), "both packages' images")
        p = ep.plan(g.exe, g.market)
        imgs = [i for _, i, _ in p["player_modules"] if i.get("image")]
        check(len(imgs) == 1 and ep.player_line(imgs[0]) == ic["modules_line"],
              "the plan lists one image, with its player slot line (%s)" % [ep.player_line(i) for i in imgs])
        # a third package with an image built for another start (another base): left out, said
        d2, ic2 = image_entry(g, 0x85700000, b"XEX2 simon image 2", b"MZ simon image library 2")
        f3 = package(g, 82)
        ph.place_image(f3, ph.find_image(g.rt, ph.image_info(SIMON, 0x85700000)["host_key"], ic2, g.cache), ic2)
        p = ep.plan(g.exe, g.market)
        check(len([i for _, i, _ in p["player_modules"] if i.get("image")]) == 1
              and any("built for another start" in x for x in p["problems"]), "a stale copy is left out and said")
        del d2, seat_host
        # the editor's sync writes the line once
        ep.sync(g.exe, g.market)
        lines = g.modules_txt() or []
        check(lines.count(ic["modules_line"]) == 1, "modules.txt: the image's line once (%s)" % lines[2:])
        check(ep._clean_image_info({"image": True, "seat": 13}, "harmonyrecomp") is None
              and ep._clean_image_info(dict(json.load(open(ph._image_info_path(f1, ic, "harmonyrecomp"))), host="X!"),
                                       "harmonyrecomp") is None, "bad image descriptions are not used")
    finally:
        g.close()


def any_image_checks():
    """Images that run at any address (charmodules.ANY): the cache and the package tell them from fixed ones by the
    "relocatable" field, an older fixed image stays in use without a builder, enemyproxy lists them with an "|any" line."""
    g = TP.Game()
    saved = (B.template_module, ph.builder, ep.runtime_of, ep.any_player_ok)
    try:
        icA = pm.image_constants("data/player/dllhsimon.dll", ANY)
        icF = pm.image_constants("data/player/dllhsimon.dll", 0x85700000)   # (the same stored base as ANY's)
        check(icA["relocatable"] and not icF["relocatable"] and icA["image_base"] == icF["image_base"] == 0x85700000,
              "image_constants: ANY is relocatable and stored at the first slot's base")
        hkA, hkF = ph.image_info(SIMON, ANY)["host_key"], ph.image_info(SIMON, 0x85700000)["host_key"]
        check(hkA != hkF, "ANY and a fixed base have different host keys")
        # -- the cache: find_image and _same_place
        dA, _ = image_entry(g, anywhere=True)
        hit = ph.find_image(g.rt, hkA, icA, g.cache)
        check(hit and hit[0] == dA, "a cached relocatable image is found for ANY")
        check(ph.find_image(g.rt, hkA, icF, g.cache) is None and ph.find_image(g.rt, hkF, icF, g.cache) is None,
              "... and not for the fixed base it is stored at")
        check(ph.find_image(g.rt, hkA, pm.image_constants("data/player/dllhsimon.dll", 0x836C0000), g.cache) is None,
              "... nor another base")
        dF, _ = image_entry(g, 0x85700000, b"XEX2 fixed image", b"MZ fixed library")
        hitF = ph.find_image(g.rt, hkF, icF, g.cache)
        check(hitF and hitF[0] == dF and ph.find_image(g.rt, hkF, icA, g.cache) is None,
              "a cached fixed image is found for its base and not for ANY")
        check(ph.find_image(g.rt, hkA, icA, g.cache)[0] == dA, "the fixed one doesn't hide the relocatable one")
        # -- the package: placed_image
        f1, f2 = package(g, 90), package(g, 91)
        ph.place_image(f1, hit, icA)
        ph.place_image(f2, hitF, icF)
        check(ph.placed_image(f1, g.rt, hkA, icA) and not ph.placed_image(f1, g.rt, hkA, icF)
              and not ph.placed_image(f1, g.rt, hkF, icF), "placed_image: a relocatable one is in place for ANY only")
        check(ph.placed_image(f2, g.rt, hkF, icF) and not ph.placed_image(f2, g.rt, hkF, icA)
              and not ph.placed_image(f2, g.rt, hkA, icA), "placed_image: a fixed one is in place for its base only")
        soma = T.load("soma")
        dS, icS = image_entry(g, guest=b"XEX2 soma image", lib=b"MZ soma image library", name="soma", anywhere=True)
        f4 = package(g, 95)
        ph.place_image(f4, ph.find_image(g.rt, ph.image_info(soma, ANY)["host_key"], icS, g.cache), icS)
        # -- _older_image
        t_other_sha = copy.deepcopy(SIMON)
        t_other_sha["module"]["sha256"] = "0" * 64
        check(ph._older_image(f2, g.rt, SIMON, icA), "_older_image: a placed fixed image of the same template")
        check(not ph._older_image(f2, g.rt, soma, icA), "_older_image: not for another template")
        check(not ph._older_image(f2, g.rt, t_other_sha, icA), "_older_image: not for another module sha")
        check(not ph._older_image(f1, g.rt, SIMON, icA), "_older_image: not a relocatable one")
        check(not ph._older_image(package(g, 92), g.rt, SIMON, icA), "_older_image: not a package with no image")
        # -- ensure_image with no builder: an older image in every folder stays in use
        B.template_module = lambda t, read: b"SIMON"
        ph.builder = lambda fresh=False: (None, "no kit (Enemy Maker)")
        f3 = package(g, 93)
        ph.place_image(f3, hitF, icF)
        empty = os.path.join(g.root, "cache-empty")   # (no relocatable build to place: only the older images count)
        os.makedirs(empty)
        r = ph.ensure_image([f2, f3], "simon", ANY, g.exe, g.market, cache=empty, values={})
        check(r["state"] == "ready", "ensure_image(ANY), no builder, an older image in both folders: ready (%s)" % r)
        r = ph.ensure_image([f2, package(g, 94)], "simon", ANY, g.exe, g.market, cache=empty, values={})
        check(r["state"] == "needs-kit", "... one folder without it: needs-kit (%s)" % r)
        check(ph.image_status("simon", ANY, g.exe, g.market, empty)[0] == ph.STATUS,
              "status(ANY), no builder, nothing cached: can't be built here")
        # (no builder, only a build for one address cached: the mod can be on, and the start puts that build in place)
        old = os.path.join(g.root, "cache-old")
        os.makedirs(old)
        shutil.copytree(hitF[0], os.path.join(old, os.path.basename(hitF[0])))
        check(ph.image_status("simon", ANY, g.exe, g.market, old) is None, "... an older build cached: it can be on")
        f5 = package(g, 96)
        r = ph.ensure_image([f2, f5], "simon", ANY, g.exe, g.market, cache=old, values={})
        check(r["state"] == "ready" and ph._older_image(f5, g.rt, SIMON, icA),
              "... and the start puts it in the package that has none (%s)" % r)
        check(ph._older_cached(g.rt, t_other_sha, old) is None and ph._older_cached(g.rt, soma, old) is None,
              "... not for another module sha or template")
        r = ph.ensure_image([f2, f3], "simon", 0x85700000, g.exe, g.market, cache=g.cache, values={})
        check(r["state"] == "ready", "a fixed base: its own image in place is ready (%s)" % r)
        # -- enemyproxy: _clean_image_info and plan
        ph.builder = saved[1]
        pd = os.path.join(f1, "hodmods", "harmonyrecomp")
        fd = os.path.join(f1, "hodmods", "hodfork")
        os.rename(pd, fd)
        os.rename(os.path.join(fd, "dllhsimon.harmonyrecomp.json"), os.path.join(fd, "dllhsimon.hodfork.json"))
        with open(os.path.join(fd, "dllhsimon.hodfork.json"), encoding="utf-8") as fh:
            desc = json.load(fh)
        clean = lambda d, prof="hodfork": ep._clean_image_info(d, prof)   # noqa: E731
        c = clean(desc)
        check(c and c["relocatable"] is True and c["image_base"] == 0x85700000, "_clean_image_info: a relocatable image is taken")
        check(ep.player_line(c) == icA["modules_line"] and ep.player_line(c).endswith("|any"),
              "player_line: ends in |any (%s)" % ep.player_line(c))
        fixed = clean(dict(desc, relocatable=None, layout=None))
        check(fixed and "relocatable" not in fixed and ep.player_line(fixed).endswith("|0x85700000"),
              "_clean_image_info: a fixed description is as before")
        check(clean(dict(desc, layout=relocmodule.LAYOUT + 1)) is None, "a relocatable image of another layout: refused")
        check(clean(dict(desc, layout=enemyclone.LAYOUT)) is None, "a relocatable image with the fixed layout: refused")
        check(clean(desc, "harmonyrecomp") is None, "a relocatable image for another game: refused")
        check(clean(dict(desc, image_base="0x85800000")) is None, "a relocatable image not at its stored base: refused")
        write(os.path.join(g.gdir, "rexkernel.dll"), b"MZ")
        ep._imports = lambda lib, prefix=None, folder=None: {"rexkernel.dll": ["rex_a"]}
        ep.runtime_of = lambda exe: ("rexkernel.dll", "hodfork")
        ep.any_player_ok = lambda exe: True
        p = ep.plan(g.exe, g.market)
        imgs = [i for _, i, _ in p["player_modules"] if i.get("image")]
        check(len(imgs) == 1 and ep.player_line(imgs[0]).endswith("|any") and imgs[0]["relocatable"]
              and not p["problems"], "plan: a relocatable image on a game with the mark: an |any line (%s)" % p["problems"])
        ep.any_player_ok = lambda exe: False
        p = ep.plan(g.exe, g.market)
        check(not [i for _, i, _ in p["player_modules"] if i.get("image")]
              and any("runs at any address" in x for x in p["problems"]),
              "plan: without the mark it is left out and said (%s)" % p["problems"])
        # a description that is half relocatable is not listed either
        write(os.path.join(fd, "dllhsimon.hodfork.json"), json.dumps(dict(desc, layout=relocmodule.LAYOUT + 1)))
        ep.any_player_ok = lambda exe: True
        check(not [i for _, i, _ in ep.plan(g.exe, g.market)["player_modules"] if i.get("image")],
              "plan: a description of another layout is not listed")
        write(os.path.join(fd, "dllhsimon.hodfork.json"), json.dumps(desc))
        # two relocatable images (two templates): no shared slot; the same two as fixed images do share one
        fd4 = os.path.join(f4, "hodmods", "hodfork")
        os.rename(os.path.join(f4, "hodmods", "harmonyrecomp"), fd4)
        os.rename(os.path.join(fd4, "dllhsoma.harmonyrecomp.json"), os.path.join(fd4, "dllhsoma.hodfork.json"))
        p = ep.plan(g.exe, g.market)
        check(len([i for _, i, _ in p["player_modules"] if i.get("image")]) == 2
              and not [x for x in p["problems"] if "share the player slot" in x],
              "plan: two relocatable images: no shared slot (%s)" % p["problems"])
        for f_, nm in ((fd, "dllhsimon"), (fd4, "dllhsoma")):
            jp = os.path.join(f_, nm + ".hodfork.json")
            with open(jp, encoding="utf-8") as fh:
                d_ = json.load(fh)
            d_.pop("relocatable"), d_.pop("layout")
            write(jp, json.dumps(d_))
        p = ep.plan(g.exe, g.market)
        check(any("share the player slot 0x85700000" in x for x in p["problems"]),
              "plan: the same two as fixed images at one base do share it (%s)" % p["problems"])
    finally:
        B.template_module, ph.builder, ep.runtime_of, ep.any_player_ok = saved
        g.close()


def image_ensure_checks():
    g = TP.Game()
    saved = (B.template_module, B.image_clone, ph.build)
    try:
        B.template_module = lambda t, read: b"SIMON"
        made = []
        B.image_clone = lambda t, src, base, unpack=None, values=None: (made.append((base, values)) or
                                                                        b"XEX2 simon image", {})
        f1, f2 = package(g, 83), package(g, 84)
        ph.builder = lambda fresh=False: (None, "no kit (Enemy Maker)")
        check(ph.ensure_image([f1], "simon", P5, g.exe, g.market, cache=g.cache)["state"] == "needs-kit",
              "no builder: needs-kit")
        check(ph.image_status("simon", P5, g.exe, g.market, g.cache)[0] == ph.STATUS, "status: can't be built here")
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        check(ph.image_status("simon", P5, g.exe, g.market, g.cache) is None, "status with a builder: fine")
        calls = []

        def fake_build(src, runtime, mod=None, cache=None, work=None, log=print, profile=None, extra=None, seat=12,
                       id_vtable=None, host=None, image=None):
            calls.append((open(src, "rb").read(), image and image["guest_path"], id_vtable, host))
            d, ic = image_entry(g)
            return ph.find_image(g.rt, host["host_key"], ic, g.cache)
        ph.build = fake_build
        done = []
        r = ph.ensure_image([f1, f2], "simon", P5, g.exe, g.market, cache=g.cache,
                            then=lambda s, m: done.append((s, m)))
        check(r["state"] == "building", "building in the background")
        for _ in range(100):
            if done:
                break
            time.sleep(0.05)
        check(done == [("done", "")] and made == [(P5, {})] and calls[0][1] == "data/player/dllhsimon.dll",
              "one build for both packages (%s, %s)" % (done, made))
        check(ph.ensure_image([f1, f2], "simon", P5, g.exe, g.market, cache=g.cache)["state"] == "ready"
              and ph.pending_image([f1, f2], "simon", P5, g.exe, g.cache) == "placed", "then ready in both")
        check(ph.image_status("simon", P5, g.exe, g.market, g.cache) is None, "status: cached")
        check(ph.image_status("nohost", P5, g.exe, g.market, g.cache)[0] == "incompatible", "an unknown template")
        sh = T.load("shanoa")
        saved_hv = ph.host_values
        try:
            vals = {f1: {"package_weapon_index": 5}, f2: {"package_weapon_index": 5}}
            ph.host_values = lambda t, folder, seat=None: dict(vals.get(folder, {}))
            check(ph.common_values(sh, [f1, f2]) == {"package_weapon_index": 5}, "values alike: baked")
            vals[f2] = {"package_weapon_index": 6}
            check(ph.common_values(sh, [f1, f2]) == {}, "values that differ: stock")
            vals[f2] = {}
            check(ph.common_values(sh, [f1, f2]) == {} and ph.common_values(sh, [f1]) == {"package_weapon_index": 5},
                  "a package without one: stock; one character: its own")
        finally:
            ph.host_values = saved_hv
    finally:
        B.template_module, B.image_clone, ph.build = saved
        g.close()


# ------------------------------------------------------------------------------------------------ the rebuild loop
def v091_host(folder, seat):
    """Seat `seat`'s character host as a 0.9.1 install placed it: the clone, its library (a real PE that loads) and its
    description (0.9.1's keys; its host key from tools of another build steps' digest)."""
    sc = pm.seat_constants(seat)
    clone = b"XEX2 host clone %d (0.9.1)" % seat
    write(os.path.join(folder, "data", "player", "dllTest%d.dll" % seat), clone)
    d = os.path.join(folder, "hodmods", "harmonyrecomp")
    write(os.path.join(d, sc["library"]), TP.real_pe({"rexruntime.dll": ["rex_a"]}, ts=0x6A000000))
    ep.approve_files([os.path.join(d, sc["library"])])
    info = dict(TP.v091_description(hashlib.sha256(clone).hexdigest(), TP.OLD_DIGEST), name=sc["name"], seat=seat,
                guest_path=sc["guest_path"], pe_name=sc["pe_name"], library=sc["library"],
                image_base="0x%08X" % sc["image_base"], modules_line=sc["modules_line"], host="simon",
                template_sha256=SIMON["module"]["sha256"], host_key="f" * 64)
    write(ph._info_path(folder, seat), json.dumps(info))


def host_rebuild_loop():
    """B-loader-host-rebuild-loop as the tester had it (M-308 Gunner on Simon's host, seat 14), with real PE files and
    the real readers: 0.9.1's host and new tools: exactly one build, then ready, Start after Start (release 0.10.0
    refused each build and built it again); the sync lists it."""
    if not ep.can_read_pe():
        print("skip  the host rebuild loop with real PE files (no pefile in this Python)")
        return
    g = TP.Game()
    st = Stubs()
    stamps = iter(range(0x6B000001, 0x6B000100))
    builds = []

    def fake_build(src, runtime, mod=None, cache=None, work=None, log=print, profile=None, extra=None, seat=12,
                   id_vtable=None, host=None):
        builds.append(seat)
        with open(src, "rb") as f:
            guest = f.read()
        d = host_entry(g, seat, guest=guest, lib=TP.real_pe({"rexruntime.dll": ["rex_a"]}, ts=next(stamps)),
                       stamp=ph.runtime_key(g.rt))
        with open(os.path.join(d, ph.ENTRY), encoding="utf-8") as f:
            return d, json.load(f)
    try:
        seats_proxy(g)
        ep._imports, ep._exports = TP.REAL_PE_READERS
        ep._IMPORTS.clear()
        write(g.rt, TP.real_pe(exports=["rex_a", "rex_b"]))
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        ph.build = fake_build
        folder = package(g, 62)
        v091_host(folder, 14)
        hb = {"host": "simon", "character": U, "seat": 14}
        hk = ph.host_info(SIMON, 14)["host_key"]
        check(ph.placed(folder, g.rt, seat=14) and not ph.placed_host(folder, g.rt, hk, 14),
              "0.9.1's host is read (in place, its library loads), with another tools version's host key")
        states, done = [], []
        for _ in range(4):   # (Start after Start)
            states.append(ph.ensure_host(folder, hb, g.exe, g.market, cache=g.cache,
                                         then=lambda s, m: done.append(s))["state"])
            TP._settle(lambda: ph.host_job(hk))
        check(states == ["building", "ready", "ready", "ready"] and builds == [14] and done == ["done"],
              "exactly one build, then ready (%s, builds %s; 0.10.0: building every time)" % (states, builds))
        p = ep.plan(g.exe, g.market)
        check([i["seat"] for _, i, _ in p["player_modules"]] == [14] and not p["problems"],
              "... and the sync lists it with seat 14's line (%s)" % p["problems"])
    finally:
        st.close()
        g.close()


if __name__ == "__main__":
    image_keys()
    image_cache_and_place()
    image_ensure_checks()
    any_image_checks()
    real_images()
    reader_and_key()
    hosts()
    cache_and_place()
    ensure_checks()
    status_checks()
    host_rebuild_loop()
    real_clone()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
