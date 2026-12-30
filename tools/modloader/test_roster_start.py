"""The character roster's Mod Loader half (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R-a, §3, §7), outside the game:
the seat rule's bench (charseats rule step 4: a mod with no seat waits on the bench with parking ids 17.. in UUID order,
only with a proxy carrying `hodroster 1`), a benched package (modpackage.bench: its record at the parking id with the
seat's module name, its menu art at NN = parking id - 1, its per-seat files at bench names), the start's bench of a
package (modloader._start_bench, _host_seats: no host build of its own), a scan with five host characters on,
roster.txt (hodlib/roster.py: seat, bench, alias and rows lines, the alias copies) and the save move with the proxy's
characters.json (charsave.mover: its holders when newer than the record, its bench rows filed, this start's bench rows
out). Nothing is installed or built and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_roster_start.py"""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, charsave, charseats, hodmod, modpackage, playerhost, recipes, roster, saveremap  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402
from modloader import test_charhost_mods as CM  # noqa: E402
from modloader import test_charhost_start as CS  # noqa: E402

FAILS = []
U = CM.U


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(modpackage.ModPackageError, recipes.RecipeError, charseats.SeatError,
                                      roster.RosterError, charsave.CharSaveError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def ch(n, seat=13):
    return {"uuid": U(n), "name": "C%d" % n, "seat": seat, "pin": None}


def mods_of(ns):
    return [(U(0x900 + n), "m%d" % n, [ch(n)]) for n in ns]


# ------------------------------------------------------------------ the seat rule's bench
def test_assign():
    print("-- charseats: the bench (rule step 4)")
    five = mods_of(range(1, 6))
    simon = {U(n): "simon" for n in range(1, 40)}
    s = charseats.assign(five, roster=False, templates=simon)
    check(len(s.at) == 4 and U(0x905) in s.errors and not s.bench, "no roster: the fifth is incompatible (%s)" %
          s.errors.get(U(0x905)))
    s = charseats.assign(five, roster=True, templates=simon)
    check(len(s.at) == 4 and s.bench == {U(5): 17} and not s.errors, "roster: four seated, the fifth benched at 17 "
          "(%s %s)" % (s.at, s.bench))
    check(s.numbers() == {U(n): s.at[U(n)] for n in range(1, 5)}, "numbers() are the seats only")
    check(s.bench_seats(U(5)) == [12, 13, 14, 15], "it can be swapped onto every seat of its template")
    check(any("waits on the bench (id 17)" in t for t in s.notes.get(U(0x905), [])), "its note (%s)" %
          s.notes.get(U(0x905)))
    v = s.resolve({"a": {"character": U(5), "as": "id"}, "b": {"character": U(5), "as": "index"},
                   "c": {"character": U(5), "as": "base", "plus": 8}, "d": {"character": U(5), "as": "bit"}},
                  U(0x905), [ch(5)], "test")
    check(v == {"a": 17, "b": 16, "c": charseats.BASES[12] + 8, "d": (1 << 11) | (1 << 12) | (1 << 13) | (1 << 14)},
          "a benched reference: id 17, index 16, base of the first seat, the bits of its seats (%s)" % v)
    info = s.info(U(5))
    check(info["bench"] == 17 and info["seat"] is None and info["id"] == 17, "info of a benched character (%s)" % info)
    # (parking ids in UUID order, not mod order; whole mods)
    many = mods_of(range(1, 5)) + [(U(0x990), "late", [ch(9)]), (U(0x905), "m5", [ch(30), ch(7)])]
    s = charseats.assign(many, roster=True, templates=simon)
    check(s.bench == {U(7): 17, U(9): 18, U(30): 19}, "parking ids by character UUID (%s)" % s.bench)
    # (template: a benched character needs a seat of its template; a character on no host can't wait)
    t = dict(simon, **{U(5): "maria"})
    s = charseats.assign(five, roster=True, templates=t)
    check(not s.bench and "template (maria)" in s.errors.get(U(0x905), ""), "no seat of its template: refused (%s)" %
          s.errors.get(U(0x905)))
    t = {u: x for u, x in simon.items() if u != U(5)}
    s = charseats.assign(five, roster=True, templates=t)
    check(not s.bench and "can't wait on the bench" in s.errors.get(U(0x905), ""), "no host: refused (%s)" %
          s.errors.get(U(0x905)))
    # (at most 15 on the bench)
    s = charseats.assign(mods_of(range(1, 21)), roster=True, templates=simon)
    check(len(s.bench) == 15 and sorted(s.bench.values()) == list(range(17, 32)) and
          sum("bench is full" in e for e in s.errors.values()) == 1, "15 benched (17-31), the 16th refused (%d, %s)" %
          (len(s.bench), sorted(set(s.errors.values()))))
    # (mixed templates: a bench character swaps only onto its template's seats)
    t = dict(simon, **{U(2): "maria", U(6): "maria"})
    s = charseats.assign(mods_of(range(1, 7)), roster=True, templates=t)
    check(s.bench_seats(U(6)) == [s.at[U(2)]] and s.bench_seats(U(5)) == sorted(
        x for u, x in s.at.items() if u != U(2)), "per template (%s %s)" % (s.at, s.bench))
    tmp = tempfile.mkdtemp(prefix="roster_rec_")
    try:
        s = charseats.assign(five, roster=True, templates=simon)
        cat = charseats.record(os.path.join(tmp, "identity.json"), s)
        check(cat.kind(U(5)) == "character" and U(5) not in cat.other["numbers"]["character"],
              "record: a benched character is seen, its id is no number")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ a benched package
def test_bench_package():
    print("-- modpackage.bench")
    sp = CS.spec()
    b = modpackage.bench(sp, 17, 14)
    check(b["bench"] == 17 and b["seat"] == 14, "bench 17, built for seat 14")
    check("data/player/player_test17.def" in b["make"] and "data/player/player_test14.def" not in b["make"],
          "its record named for the parking id (%s)" % sorted(b["make"]))
    d = b["make"]["data/player/player_test17.def"]["params"]
    check(d["parking"] == 17 and d["seat"] == 14 and [0x7C, "ascii:16", "chost14/p_ch14"] in d["set"],
          "the record: parking 17, seat 14's module and model names")
    check(b["make"]["data/menu/"]["params"]["seat"] == 14, "the menu art made for the seat (renamed by assemble)")
    check(b["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/chostb17/p_chb17.opd",
                              "data/sound/VX_CH.xsb": "data/sound/VX_CHb17.xsb",
                              "data/sound/VX_CH.xwb": "data/sound/VX_CHb17.xwb"},
          "seat_names files at bench names (%s)" % b["seat_files"])
    check(b["bench_names"] == {"data/opd/player/chostb17/p_chb17.opd": "data/opd/player/chost14/p_ch14.opd",
                               "data/sound/VX_CHb17.xsb": "data/sound/VX_CH14.xsb",
                               "data/sound/VX_CHb17.xwb": "data/sound/VX_CH14.xwb"},
          "bench names -> the seat's names (%s)" % b["bench_names"])
    raises(lambda: modpackage.assemble(dict(b, make={}), CS.FILES, None, 21), "a body .opd that isn't one refused",
           "can't be read")
    opd = os.path.join(os.path.dirname(TOOLS), "game", "game-data", "data", "gimmick", "ahiru", "p_drift.opd")
    if os.path.isfile(opd):
        real = open(opd, "rb").read()
        files = dict(CS.FILES, **{"files/packages/ninja/data/opd/player/chost/p_body.opd": real})
        out = modpackage.assemble(dict(b, make={}), files, None, 21)
        check("data/opd/player/chostb17/p_chb17.opd" in out and not any("chost14" in k for k in out),
              "assemble puts its files at bench names only (%s)" % sorted(out))
        check(out.get("data/player/dllTest14_b17.dll") == bytes(512) and
              not any(k.lower() == "data/player/dlltest14.dll" for k in out),
              "a bench package gets the stand-in module file dllTest14_b17.dll, never the seat's own (%s)" % sorted(out))
        body = modpackage.bench_body({"data/opd/player/chostb17/p_chb17.opd": real,
                                      "data/opd/player/chostb17/c_drift.col": b"C",
                                      "data/opd/player/chostb17/f_drift.csr": b"P",
                                      "data/other/f_drift.csr": b"Q"}, b)
        check(body == {"data/opd/player/chostb17/p_chb17.opd": body.get("data/opd/player/chostb17/p_chb17.opd"),
                       "data/opd/player/chostb17/b17c_drift.col": b"C",
                       "data/opd/player/chostb17/b17f_drift.csr": b"P", "data/other/f_drift.csr": b"Q"},
              "bench_body: its pages and palette renamed b17..., others kept (%s)" % sorted(body))
        tmpf = os.path.join(tempfile.mkdtemp(prefix="bench_opd_"), "x.opd")
        open(tmpf, "wb").write(body["data/opd/player/chostb17/p_chb17.opd"])
        from hodlib import sprites
        names = sprites.Opd(tmpf).name_fields
        shutil.rmtree(os.path.dirname(tmpf), ignore_errors=True)
        check(names == [(281, "palette", "b17c_drift.col"), (438, "label", "p_drift"),
                        (524, "page", "b17f_drift.csr")], "the .opd names them so, its label kept (%s)" % names)
        check(modpackage.bench_body({"a.opd": b"OPD"}, sp) == {"a.opd": b"OPD"}, "a seated package: as made")
    else:
        print("skip the bench body pages (no game data in the checkout)")
    art = modpackage.bench_art({"data/menu/ui_face13.dds": b"F", "data/menu/g_face13.dds": b"G",
                                "data/menu/ui_face12.dds": b"X", "data/other.bin": b"O"}, b)
    check(art == {"data/menu/ui_face16.dds": b"F", "data/menu/g_face16.dds": b"G", "data/menu/ui_face12.dds": b"X",
                  "data/other.bin": b"O"}, "menu art NN 13 (seat 14) -> 16 (parking 17) (%s)" % sorted(art))
    check(modpackage.bench_module({"a": b"A"}, sp) == {"a": b"A"}, "a seated package: no stand-in module file")
    check(modpackage.bench_module({}, b) == {"data/player/dllTest14_b17.dll": bytes(512)},
          "bench_module: dllTest<seat>_b<parking>.dll, 512 zero bytes")
    raises(lambda: modpackage.bench_module({"data/player/DLLTEST14_B17.dll": b"x"}, b),
           "a package carrying that name already refused", "bench module")
    check(modpackage.bench_art({"data/menu/ui_face13.dds": b"F"}, sp) == {"data/menu/ui_face13.dds": b"F"},
          "a seated package's art: as made")
    raises(lambda: modpackage.bench(sp, 16, 13), "parking 16 refused", "17-31")
    raises(lambda: modpackage.bench(sp, 17, 16), "seat 16 refused", "17-31")
    raises(lambda: modpackage.bench(dict(sp, player_module={"dll": "x"}), 17, 13), "own module refused",
           "character host")
    src = CM._simon_def()
    if src is None:
        print("skip the made record (no player_simon.def in the checkout)")
        return
    t = playerhost.host_template("simon")
    rec = recipes.run("def-clone", d, lambda path: src if path == t["def"]["path"] else None, pkg=21)
    check(rec[4:8] == (17).to_bytes(4, "big") and rec[0x6C:0x7C].rstrip(b"\0") == b"Test14" and
          rec[0x7C:0x8C].rstrip(b"\0") == b"chost14/p_ch14", "the made record: id 17, Test14, chost14/p_ch14")


def test_start_bench():
    print("-- modloader._start_bench / _host_seats")
    e = CS.entry({})
    e["check"]["plan"].update(bench={U(1): 18}, bench_seats={U(1): [13, 15]})
    check(ml._start_bench(e, {"id": "ninja"}) == (18, 13), "the plan's bench of its character, the first seat")
    check(ml._start_bench(CS.entry({U(1): 14}), {"id": "ninja"}) is None, "seated: None")
    check(ml._host_seats(e) == {U(1): None}, "its host seat None (no build of its own)")
    hb = playerhost.hosts_of_mod(CM.mod(), {U(1): None})
    check(hb == [], "hosts_of_mod leaves a benched character out (%s)" % hb)


# ------------------------------------------------------------------ a scan with five on
def fake_check(p, exe, gd=None, chosen=None, allowed=None, packages=None, stack=None, res=None, slots=None,
               seats=None):
    base = {"build": "b", "family": "harmonyrecomp"}
    plan = {"early": [], "early_lib": [], "modules": {}, "overlays": [], "files": {}, "features": []}
    chars = p.m.get("characters") or []
    if chars and seats is not None:   # (as hodmod.check: seated or benched)
        if any(c["uuid"] not in seats.at and c["uuid"] not in seats.bench for c in chars):
            return dict(base, status="incompatible", reason="no seat", plan=None)
        plan["seats"] = {c["uuid"]: seats.at[c["uuid"]] for c in chars if c["uuid"] in seats.at}
        if any(c["uuid"] in seats.bench for c in chars):
            plan["bench"] = {c["uuid"]: seats.bench[c["uuid"]] for c in chars if c["uuid"] in seats.bench}
            plan["bench_seats"] = {u: seats.bench_seats(u) for u in plan["bench"]}
    return dict(base, status="compatible", reason="", plan=plan)


def test_scan_five():
    print("-- the scan: five host characters on (the fifth benched with the roster, refused without)")
    tmp = tempfile.mkdtemp(prefix="roster_scan_")
    real = (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host, hodmods.Mods._proxy_log,
            hodmods.Mods.redirects_ready, hodmods.Mods.roster_ready)
    asked = []
    hodmods.hodmod.check = fake_check
    hodmods.playerhost.status = lambda *a, **k: asked.append(k.get("seats")) or None
    hodmods.playerhost.pending_host = lambda folder, hb, exe, cache=None: "cached"
    hodmods.Mods._proxy_log = classmethod(lambda cls, exe: ({}, {}, {}))
    hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)
        ids = []
        for n in range(1, 6):
            m = CM.mod()
            mid = "ninja%d" % n
            m.update(id=mid, uuid=U(0x900 + 16 * n))
            m["packages"][0]["uuid"] = U(0x901 + 16 * n)
            m["characters"][0]["uuid"] = m["behaviour"]["characters"]["ninja"]["character"] = U(n)
            open(os.path.join(user, mid + ".hodmod"), "wb").write(
                hodmod.build_patch(m, {"files/behaviour/ninja.lua": b"-- ninja\n"}))
            ids.append(mid)
        store = {"hodmods.json": {k: {"enabled": True, "order": i} for i, k in enumerate(ids)}}
        mk = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                          lambda c: tmp, lambda c: None, lambda c: [])
        cfg = {"exe": os.path.join(tmp, "no.exe")}
        hodmods.Mods.roster_ready = classmethod(lambda cls: False)
        mods, stack = mk.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(by["ninja5"]["status"] == "incompatible" and "in use" in by["ninja5"]["reason"],
              "an older proxy: the fifth is incompatible (%s)" % by["ninja5"]["reason"])
        hodmods.Mods.roster_ready = classmethod(lambda cls: True)
        asked.clear()
        mods, stack = mk.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(all(by[i]["status"] == "compatible" for i in ids), "the roster: all five on (%s)" %
              [(i, by[i]["status"], by[i]["reason"]) for i in ids])
        check(stack.seats.bench == {U(5): 17} and len(stack.seats.at) == 4, "four seated, U5 benched at 17 (%s %s)" %
              (stack.seats.at, stack.seats.bench))
        c5 = by["ninja5"]["characters"][0]
        check(c5["bench"] == 17 and c5["seat"] is None and c5["swap"] == [12, 13, 14, 15] and c5["no_seat"] is None,
              "its details: bench 17, swap onto 12-15 (%s)" % c5)
        check({U(5): None} in asked, "its host status asked with no seat of its own (%s)" % asked)
        check("waits on the bench" in by["ninja5"]["reason"], "its note (%s)" % by["ninja5"]["reason"])
        sp = by["ninja5"]["patch"].m["packages"][0]
        check(ml._start_bench(by["ninja5"], sp) == (17, 12), "Start builds its package for 17 on seat 12")
        json.dumps(hodmods.Mods.public(mods))
        check(True, "the scan's list stays JSON for the page")
    finally:
        (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host, hodmods.Mods._proxy_log,
         hodmods.Mods.redirects_ready, hodmods.Mods.roster_ready) = real
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ roster.txt
def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def test_roster_file():
    print("-- roster.txt (hodlib/roster.py)")
    tmp = tempfile.mkdtemp(prefix="roster_file_")
    try:
        mk, feat = os.path.join(tmp, "dlc"), os.path.join(tmp, "features")
        os.makedirs(feat)
        five = mods_of(range(1, 6))
        temps = {U(n): "simon" for n in range(1, 6)}
        temps[U(4)] = "maria"
        s = charseats.assign(five + [(U(0x906), "m6", [ch(6)])], roster=True,
                             templates=dict(temps, **{U(6): "simon"}))
        check(set(s.bench) == {U(5), U(6)}, "two benched (%s)" % s.bench)
        where = {}
        for n in range(1, 7):
            folder = os.path.join(mk, "hodmod_%02d" % (20 + n))
            where[U(n)] = (U(0x900 + n), folder)
            seat = s.at.get(U(n))
            tok = str(seat) if seat else "b%d" % s.bench[U(n)]
            page = "page0.dds" if seat else "b%dpage0.dds" % s.bench[U(n)]   # (bench_body's own names)
            body = b"BODY%d" % n + (b"-longer" if n == 5 else b"")
            put(os.path.join(folder, "data", "opd", "player", "chost%s" % tok, "p_ch%s.opd" % tok), body)
            put(os.path.join(folder, "data", "opd", "player", "chost%s" % tok, page), b"PAGE%d" % n)
            put(os.path.join(folder, "data", "sound", "VX_CH%s.xsb" % tok), b"XSB%d" % n)
            put(os.path.join(folder, "data", "other.bin"), b"O")
        put(os.path.join(folder, "data", "sound", "VX_CHb18.xwb"), b"XWB6")   # (U6's: no holder has one)
        put(os.path.join(feat, "roster", "99", "stale.bin"))
        got = roster.prepare(feat, s, where, mk, os.path.join(tmp, "game"))
        lines, extra, notes = got["lines"], got["extra"], got["notes"]
        check(lines[0] == "roster 1" and lines[1].startswith("root game ") and lines[2] == "root content %s" % mk,
              "header and roots")
        seat_l = [ln for ln in lines if ln.startswith("seat ")]
        bench_l = [ln for ln in lines if ln.startswith("bench ")]
        check(len(seat_l) == 4 and any(" maria %s " % U(4) in ln for ln in seat_l), "four seat lines (%s)" % seat_l)
        check(bench_l == ["bench 17 simon %s %s" % (U(5), U(0x905)), "bench 18 simon %s %s" % (U(6), U(0x906))],
              "bench lines (%s)" % bench_l)
        simon = s.bench_seats(U(5))
        check(len(simon) == 3 and simon == s.bench_seats(U(6)), "three simon seats (%s)" % simon)
        for st in simon:
            hpkg = "hodmod_%02d" % (20 + int(s.holder(st)[-1]))
            al = [ln for ln in lines if ln.startswith("alias %d " % st)]
            check(len(al) == 6, "seat %d: body and voice bank, each for its holder, U5 and U6 (%s)" % (st, al))
            game = "content:%s/data/opd/player/chost%d/p_ch%d.opd" % (hpkg, st, st)
            check(extra.get(game, (None, 0))[1] == len(b"BODY5-longer"),
                  "seat %d: the holder's body served from the start, padded to the largest (%s)" % (st, extra.get(game)))
            for who, sub, want in ((s.holder(st), str(st), b"BODY%s" % s.holder(st)[-1].encode()),
                                   (U(5), "17", b"BODY5-longer"), (U(6), "18", b"BODY6")):
                hit = [ln for ln in al if ln.startswith("alias %d %s %s\t" % (st, who, game))]
                rep = hit[0].split("\t")[1] if len(hit) == 1 else ""
                data = open(rep, "rb").read() if rep else b""
                check(rep.startswith(os.path.join(feat, "roster", sub)) and data.rstrip(b"\0") == want and
                      len(data) == len(b"BODY5-longer"), "seat %d: %s's body, padded copy in roster\\%s\\" % (st, who, sub))
            for pid in (17, 18):
                pg = "content:%s/data/opd/player/chost%d/b%dpage0.dds" % (hpkg, st, pid)
                check(pg in extra and extra[pg][1] is None, "seat %d: bench %d's page served as it is (%s)" % (st, pid, pg))
        check(not [ln for ln in lines if ln.startswith("alias %d " % s.at[U(4)])], "no alias on the maria seat")
        check(not any("hodmod_25" in ln or "hodmod_26" in ln for ln in lines) and
              not any("hodmod_25" in k or "hodmod_26" in k for k in extra), "a bench package's folder is never a game path")
        check(len(notes) == 3 and all("xwb" in n for n in notes), "U6's voice wave: no holder's file to swap: noted (%s)" % notes)
        check(not os.path.exists(os.path.join(feat, "roster", "99", "stale.bin")), "an earlier start's copy goes")
        path = roster.write(feat, lines, {U(5): bytes(range(256)) + bytes(34), U(1): bytes(290), U(6): b"short"})
        txt = open(path, "rb").read()
        rows = [ln for ln in txt.decode().splitlines() if ln.startswith("rows ")]
        check(b"\r" not in txt and rows == ["rows %s %s" % (U(5), (bytes(range(256)) + bytes(34)).hex())],
              "rows: benched characters with 290 bytes only; LF (%s)" % [r[:50] for r in rows])
        again = roster.prepare(feat, s, where, mk, os.path.join(tmp, "game"))
        check(again == got, "the same start again: the same lines")
        h = s.holder(simon[0])
        part = roster.prepare(feat, s, where, mk, out=[h])
        check(not any(ln.startswith("seat %d " % simon[0]) or ln.startswith("alias %d " % simon[0])
                      for ln in part["lines"]) and any(ln.startswith("alias %d " % simon[1]) for ln in part["lines"]),
              "a seat holder whose mod is dropped: its seat takes no swap, the others do")
        part = roster.prepare(feat, s, where, mk, out=[U(5)])
        check(not any(U(5) in ln for ln in part["lines"]) and any("stays off the bench" in n for n in part["notes"]),
              "a benched character whose mod is dropped: left out, noted (%s)" % part["notes"])
        part = roster.prepare(feat, s, where, mk, out=[s.holder(x) for x in simon])
        check(part["lines"] == ["roster 1"] and len([n for n in part["notes"] if "stays off" in n]) == 2,
              "every simon seat's holder dropped: header only, both noted (%s)" % part["notes"])
        got = roster.prepare(feat, s, where, mk, os.path.join(tmp, "game"))
        raises(lambda: roster.prepare(feat, s, dict(where, **{U(5): (U(0x905), None)}), mk), "a benched character "
               "without its package refused", "no installed package")
        roster.clear(feat)
        check(not os.path.exists(path) and not os.path.exists(os.path.join(feat, "roster")), "clear: all gone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ the save move with characters.json
XUID = "E000000000000001"


def save_at(root):
    d = os.path.join(root, XUID, saveremap.TITLE_ID, "00000001", "save0")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "savedata.dat")


def test_characters_json():
    print("-- charsave: the proxy's characters.json")
    tmp = tempfile.mkdtemp(prefix="roster_save_")
    try:
        root = tmp
        sp = save_at(root)
        prof = os.path.join(root, "hodmods", "_profiles", XUID)
        os.makedirs(prof)
        data = bytearray(saveremap.SAVE_SIZE)
        rows_a = bytes(60) + bytes([7]) * 4 + bytes(226)
        charsave.write_rows(data, 13, rows_a)
        rows_c = bytes(70) + bytes([5]) * 4 + bytes(216)
        charsave.write_rows(data, 12, rows_c)
        open(sp, "wb").write(data)
        rec = os.path.join(prof, saveremap.SNAPSHOT_FILE)
        old = {"character": {U(1): 13, U(4): 12}}   # (seat 12: no seat line in roster.txt, not in the json)
        open(rec, "w").write("{}")
        jpath = os.path.join(prof, charsave.CHARACTERS_FILE)
        rows_b = bytes(64) + bytes([9]) * 4 + bytes(222)
        doc = {"format": 1, "written": "2026-12-05T10:00:00", "save_sha256": saveremap.sha256(data), "seats": {"13": {"character": U(2), "mod": U(0x902)}},
               "bench": {U(1): {"mod": U(0x901), "rows": rows_b.hex()}}}
        open(jpath, "w").write(json.dumps(doc))
        live = charsave.load_characters(sp, XUID)
        check(live["seats"] == {13: (U(2), U(0x902))} and live["bench"][U(1)] == (U(0x901), rows_b),
              "read: its seats and bench rows")
        open(jpath, "w").write(json.dumps(dict(doc, save_sha256="0" * 64)))
        check(charsave.load_characters(sp, XUID) is None, "another save's sha256 (a restored backup): not read")
        open(jpath, "w").write(json.dumps(dict(doc, save_sha256=doc["save_sha256"].upper())))
        check(charsave.load_characters(sp, XUID) is not None, "the sha256 in capitals: the same save")
        raises(lambda: charsave.read_characters(json.dumps({k: v for k, v in doc.items() if k != "save_sha256"})
                                                .encode()), "no save_sha256: damaged", "damaged")
        # (this start: U2 benched (id 17), U1 back on 13, U3 new on 14)
        out = {}
        fn = charsave.mover(root, {U(1): 13, U(3): 14}, {U(1): U(0x901), U(2): U(0x902), U(3): U(0x903), U(4): U(0x904)}.get,
                            bench_now={U(2): 17}, bench_out=out)
        after = {}
        notes = fn(data, old, after, XUID, sp)
        check(charsave.read_rows(data, 13) == rows_b, "seat 13: U1's rows from the proxy's bench (%s)" % notes)
        f2 = charsave.load_file(charsave.rows_path(root, U(0x902), XUID))
        check(f2.get(U(2), {}).get("rows") == rows_a, "U2 (the json's holder of 13) filed under its mod")
        check(out[XUID]["rows"] == {U(2): rows_a}, "this start's bench rows out: U2's (%s)" % list(out[XUID]["rows"]))
        f1 = charsave.load_file(charsave.rows_path(root, U(0x901), XUID))
        check(f1.get(U(1), {}).get("rows") == rows_b, "U1's bench rows filed under its mod first")
        check(after["character"] == {U(1): 13, U(3): 14}, "the record's holders are this start's seats")
        f4 = charsave.load_file(charsave.rows_path(root, U(0x904), XUID))
        check(f4.get(U(4), {}).get("rows") == rows_c, "seat 12, missing from the json: the record's holder U4 filed")
        # (the next start finds the same characters.json (the game wrote no save) after renumbering items: its bench
        # rows were filed already and are not filed again)
        os.remove(charsave.rows_path(root, U(0x901), XUID))
        fn = charsave.mover(root, {U(1): 13, U(3): 14}, {U(1): U(0x901), U(2): U(0x902), U(3): U(0x903),
                                                          U(4): U(0x904)}.get, bench_now={U(2): 17}, bench_out={})
        fn(bytearray(open(sp, "rb").read()), {"character": {U(1): 13, U(3): 14}}, {}, XUID, sp)
        check(not os.path.exists(charsave.rows_path(root, U(0x901), XUID)),
              "the same characters.json at the next start: its bench rows are not filed twice")
        # (no characters.json, no record: the old rule; a damaged one: a note, the record's holders)
        open(jpath, "w").write("{\"format\": 2}")
        raises(lambda: charsave.load_characters(sp, XUID), "a damaged file refused", "damaged")
        data2 = bytearray(saveremap.SAVE_SIZE)
        charsave.write_rows(data2, 13, rows_a)
        fn = charsave.mover(root, {U(1): 13}, {U(1): U(0x901)}.get)
        notes = fn(data2, {"character": {U(1): 13}}, {}, XUID, sp)
        check(any("damaged" in n for n in notes) and charsave.read_rows(data2, 13) == rows_a,
              "damaged: noted, the record's holders stand (%s)" % notes)
        os.remove(jpath)
        fn = charsave.mover(root, {}, {}.get, bench_now={}, bench_out={})
        blank, after = bytearray(saveremap.SAVE_SIZE), {}
        check(fn(blank, None, after, XUID, sp) == [] and blank == bytearray(saveremap.SAVE_SIZE) and
              after == {"character": {}}, "a vanilla save (no characters.json, no record, nothing on): unchanged")
        raises(lambda: charsave.read_characters(json.dumps(dict(doc, seats={"13": {"character": U(1)}})).encode()),
               "a character both seated and benched refused", "damaged")
        raises(lambda: charsave.read_characters(json.dumps(dict(doc, seats={"16": {"character": U(3)}})).encode()),
               "seat 16 refused", "damaged")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_roster_prepare():
    print("-- modloader._roster_prepare (Start)")
    tmp = tempfile.mkdtemp(prefix="roster_prep_")
    H = ml.HODMODS
    saved = {k: H.__dict__.get(k) for k in ("start_seats", "feature_root", "roster_ready", "_game_data")}
    try:
        feat = os.path.join(tmp, "features")
        os.makedirs(feat)
        cfg = {"content_root": tmp}
        mk = ml.marketplace(cfg)
        s = charseats.assign(mods_of(range(1, 6)), roster=True, templates={U(n): "simon" for n in range(1, 6)})
        act = []
        for n in range(1, 6):
            m = CM.mod()
            m["characters"][0]["uuid"] = U(n)
            act.append({"id": "ninja%d" % n, "uuid": U(0x900 + n), "patch": types.SimpleNamespace(m=m)})
            folder = os.path.join(mk, "%s%02d" % (modpackage.PREFIX, 20 + n))
            put(os.path.join(folder, "mod.json"), json.dumps({"hodmod": "ninja%d" % n, "package_id": "ninja"}).encode())
            seat = s.at.get(U(n))
            tok = str(seat) if seat else "b%d" % s.bench[U(n)]
            put(os.path.join(folder, "data", "sound", "VX_CH%s.xsb" % tok), b"X%d" % n)
        H.start_seats, H.feature_root, H._game_data = s, (lambda: feat), (lambda c: None)
        H.roster_ready = lambda: False
        put(os.path.join(feat, "roster.txt"))
        check(ml._roster_prepare(cfg, act) is None and not os.path.exists(os.path.join(feat, "roster.txt")),
              "an older proxy: no roster, an earlier roster.txt goes")
        H.roster_ready = lambda: True
        plan = ml._roster_prepare(cfg, act)
        lines = plan["lines"]
        check("bench 17 simon %s %s" % (U(5), U(0x905)) in lines and
              any(ln.startswith("alias 12 %s content:%s" % (U(5), modpackage.PREFIX)) for ln in lines),
              "the roster's lines from the installed packages (%d lines)" % len(lines))
        x12 = [v for k, v in plan["extra"].items() if k.startswith("content:" + modpackage.PREFIX) and
               k.endswith("/data/sound/VX_CH12.xsb")]
        check(len(x12) == 1 and x12[0][1] == 2 and os.path.isfile(x12[0][0]),
              "seat 12's holder's voice bank served from the start at its size (%s)" % plan["extra"])
        plan = ml._roster_prepare(cfg, act[:4])   # (ninja5, the benched one, dropped earlier in start_setup)
        check(plan is not None and plan["lines"] == ["roster 1"] and any("stays off the bench" in n for n in plan["notes"])
              and not os.path.exists(os.path.join(feat, "roster")),
              "its mod dropped: roster.txt only its header (the proxy cuts the parking records), a note, no refusal")
        H.start_seats = charseats.assign(mods_of(range(1, 5)), roster=True)
        check(ml._roster_prepare(cfg, act) is None, "nobody benched: no roster")
    finally:
        for k, v in saved.items():
            if v is None:
                H.__dict__.pop(k, None)
            else:
                setattr(H, k, v)
        shutil.rmtree(tmp, ignore_errors=True)


def test_add_redirects():
    print("-- hodmods.Mods.add_redirects (the roster's files in the start's redirect table)")
    tmp = tempfile.mkdtemp(prefix="roster_redir_")
    try:
        built, dlc = os.path.join(tmp, "built"), os.path.join(tmp, "dlc")
        os.makedirs(os.path.join(built, "00000000000000aa"))
        src = os.path.join(tmp, "src.bin")
        put(src, b"abc")
        page = os.path.join(tmp, "page.dds")
        put(page, b"PG")
        obj = types.SimpleNamespace(built=built, start_redirects=None)
        extra = {"content:P_21/data/x.opd": (src, 8), "content:P_21/data/b17page.dds": (page, None)}
        table = hodmods.Mods.add_redirects(obj, extra, os.path.join(tmp, "game"), dlc)
        txt = open(table, encoding="utf-8").read().splitlines()
        check(txt[0] == "hodredirects 1" and "root content %s" % os.path.abspath(dlc) in txt and
              any(ln.startswith("root game ") for ln in txt), "a table made for them: header and roots (%s)" % txt[:3])
        got = dict(ln.split("\t", 1) for ln in txt if "\t" in ln)
        check(set(got) == set(extra) and all(v.startswith(os.path.join(os.path.dirname(table), "roster")) for v in got.values()),
              "a line per file, copies in the table's roster folder (%s)" % got)
        check(open(got["content:P_21/data/x.opd"], "rb").read() == b"abc" + bytes(5) and
              open(got["content:P_21/data/b17page.dds"], "rb").read() == b"PG", "padded to its size; a page as it is")
        check(obj.start_redirects == table and not os.path.exists(os.path.join(built, "00000000000000aa")),
              "the start's table; an earlier set goes")
        own = os.path.join(built, "00000000000000bb", "redirects.txt")
        put(own, ("hodredirects 1" + chr(10) + "data/y.bin" + "\t" + "C:/y.bin" + chr(10)).encode())
        obj.start_redirects = own
        hodmods.Mods.add_redirects(obj, extra, None, dlc)
        txt = open(own, encoding="utf-8").read().splitlines()
        check(txt[1].startswith("root content ") and "data/y.bin\tC:/y.bin" in txt and
              sum(1 for ln in txt if ln.startswith("content:P_21/")) == 2, "appended to a mod's table (%s)" % txt)
        obj.start_redirects = own
        put(own, ("hodredirects 1" + chr(10) + "content:P_21/data/x.opd" + "\t" + "C:/x" + chr(10)).encode())
        raises(lambda: hodmods.Mods.add_redirects(obj, extra, None, dlc), "a path a mod's file is already: refused",
               "already", errors=(hodmod.PatchError,))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_behaviour_lines():
    print("-- behaviour.txt: a benched host character at its parking id")
    check(behaviourmod._character_lines([("hero", 17, "simon"), ("two", 13, "maria")]) ==
          ["character hero 17 simon", "character two 13 maria"], "parking id 17 and seat 13 written")
    for bad in (16, 11, 32):
        raises(lambda: behaviourmod._character_lines([("hero", bad, "simon")]), "id %d refused" % bad, "",
               errors=(behaviourmod.BehaviourError,))


def main():
    test_assign()
    test_roster_prepare()
    test_bench_package()
    test_start_bench()
    test_scan_five()
    test_roster_file()
    test_characters_json()
    test_add_redirects()
    test_behaviour_lines()
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
