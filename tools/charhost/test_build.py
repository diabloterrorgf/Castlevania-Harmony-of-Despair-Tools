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
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from charhost import build as B, template as T  # noqa: E402
from hodlib import enemyproxy as ep, playerhost as ph, playermodule as pm, xexclone  # noqa: E402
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
    write(os.path.join(d, "%s.wrexxial.json" % sc["name"]), json.dumps({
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
        pms = ep.package_player_modules(g.market, "wrexxial")
        check(len(pms) == 1 and pms[0][1]["host"] == "simon" and pms[0][1]["host_key"] == hk
              and ep.player_line(pms[0][1]) == pm.seat_constants(13)["modules_line"],
              "enemyproxy lists the host with seat 13's line (%s)" % (pms and ep.player_line(pms[0][1])))
        bad = json.load(open(ph._info_path(folder, 13), encoding="utf-8"))
        check(ep._clean_player_info(dict(bad, host="Simon!"), "wrexxial") is None
              and ep._clean_player_info(dict(bad, host_key="x"), "wrexxial") is None,
              "a description with a bad host field is not used")
        check(ep._clean_player_info({k: v for k, v in bad.items() if k not in ph.HOST_FIELDS}, "wrexxial")
              .get("host") is None, "(a plain seat module's description: no host)")
        # the character moves to seat 14: seat 13's host files go
        d14 = host_entry(g, 14, b"XEX2 host clone 14", b"MZ host library 14")
        ph.place_host(folder, ph.find_host(g.rt, B.host_key(SIMON, 14), 14, g.cache))
        check(not os.path.exists(dll) and not os.path.exists(ph._info_path(folder, 13))
              and not os.path.exists(os.path.join(folder, "hodmods", "wrexxial", pm.seat_constants(13)["library"]))
              and ph.placed_host(folder, g.rt, B.host_key(SIMON, 14), 14),
              "a host placed for seat 14 takes seat 13's host out")
        check([i["seat"] for _, i, _ in ep.package_player_modules(g.market, "wrexxial")] == [14], "only seat 14 listed")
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
        check(r["state"] == "unusable" and "Wrexxial" in r["text"], "no Wrexxial game: unusable")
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
        ph.builder = lambda fresh=False: (None, "Clone building is not set up (Enemy Maker: Set up clone building…)")
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "seats 13-15" in s[1], "a proxy without seats 13-15: can't be on")
        seats_proxy(g)
        s = ph.status(m, g.exe, g.market, "ninja", "1", installed={}, cache=g.cache)
        check(s and s[0] == ph.STATUS and "host module" in s[1], "no kit, nothing cached: needs clone building (%s)"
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


# ------------------------------------------------------------------------------------------------ the rebuild loop
def v091_host(folder, seat):
    """Seat `seat`'s character host as a 0.9.1 install placed it: the clone, its library (a real PE that loads) and its
    description (0.9.1's keys; its host key from tools of another build steps' digest)."""
    sc = pm.seat_constants(seat)
    clone = b"XEX2 host clone %d (0.9.1)" % seat
    write(os.path.join(folder, "data", "player", "dllTest%d.dll" % seat), clone)
    d = os.path.join(folder, "hodmods", "wrexxial")
    write(os.path.join(d, sc["library"]), TP.real_pe({"rexruntime.dll": ["rex_a"]}, ts=0x6A000000))
    ep.approve_files([os.path.join(d, sc["library"])])
    info = dict(TP.v091_description(hashlib.sha256(clone).hexdigest(), TP.OLD_DIGEST), name=sc["name"], seat=seat,
                guest_path=sc["guest_path"], pe_name=sc["pe_name"], library=sc["library"],
                image_base="0x%08X" % sc["image_base"], modules_line=sc["modules_line"], host="simon",
                template_sha256=SIMON["module"]["sha256"], host_key="f" * 64)
    write(ph._info_path(folder, seat), json.dumps(info))


def host_rebuild_loop():
    """B-loader-host-rebuild-loop as the tester had it (M-308 Gunner on Simon's host, seat 14), with real PE files and
    the real readers: 0.9.1's host and new tools: exactly one build, then ready, Start after Start (0.10.0 refused each
    build and built it again); the sync lists it."""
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
    reader_and_key()
    hosts()
    cache_and_place()
    ensure_checks()
    status_checks()
    host_rebuild_loop()
    real_clone()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
