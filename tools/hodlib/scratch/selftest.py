"""Offline tests of the from-scratch enemy tools (no game launch, nothing installed).

  python -m hodlib.scratch.selftest [test ...]        (from tools/; no names: all)

  opd        every shipped p_*.opd read + written back byte for byte, and written from the bare model field-equal for
             everything the loader reads; a new opd written, read back by hodlib/sprites.py and drawn the same
  csrcol     every shipped 4 bpp page and every palette bank read + written back byte for byte, and from the bare
             data equal for what the game reads; new ones written
  artpack    pictures -> parts/pages/rows and back: exact for art of 15 colours or fewer per part; packing limits
  stems      the M1 stems are free game-wide; a shipped stem is refused
  ppcasm     every instruction the generator uses, encoded, against capstone's decoding
  module     the M1 module: built, XEX checked against the loaders' rules, played on the interpreter like the exe
             drives it (harness.run)
  reference  differential test: every generated accessor and the hand-written routines against the DLC library's
             behaviour for the same slot (the player's own Origins zombie DLL, unpacked to a temp file, only as a test
             oracle; skipped when it is not installed)
  codegen    both recomps' codegen logs of the M1 build: no analysis problem in our image range, every function
             generated (skipped when M1's modules were not built here)
  package    the M1 level built into a package (not installed), staged files checked, finalized into a temp copy for
             package 20 (records, text, names, sprites, portrait, the XEX at its game name), exported as a
             .hodchapter (format 6, no official-path files) and read back; the proxy's module list sees its module
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import time

import numpy as np

from .. import gamefiles, library
from . import artpack, csrcol, guestlib, harness, opdfile, ppcasm, stems, xexcheck, xexwrite


def _files(ext, prefix=None):
    """Files of the base game and the official DLC only, from the install the tools use (library: paths.json or the
    checkout's game/). Levels and mods installed there are skipped."""
    for root in [library.GAME_DATA] + library.official_folders():
        for dp, _, fn in os.walk(root):
            for f in fn:
                low = f.lower()
                if low.endswith(ext) and (prefix is None or low.startswith(prefix)):
                    yield os.path.join(dp, f)


def t_opd():
    n = byte = field = 0
    bad = []
    for p in _files(".opd", "p_"):
        d = open(p, "rb").read()
        n += 1
        m = opdfile.read(d)
        if m.write(check=False) == d:
            byte += 1
        else:
            bad.append("bytes " + p)
        if opdfile.loader_view(opdfile.clean_copy(m).write(check=False)) == opdfile.loader_view(d):
            field += 1
        else:
            bad.append("fields " + p)
    assert n == 395, "expected the 395 shipped sprite files (base game and all DLC), found %d in %s and %d DLC folders of %s" % (
        n, library.GAME_DATA, len(library.official_folders()), library.CONTENT)
    assert not bad, bad[:5]
    # a new one, read back by the editor's own reader and drawn
    from . import m1
    from ..sprites import Opd, Sprite
    packed, blob, files, _ = m1.make_art()
    tmp = tempfile.mkdtemp()
    try:
        for fn, b in files.items():
            open(os.path.join(tmp, fn), "wb").write(b)
        o = Opd(os.path.join(tmp, "p_gloop.opd"))
        assert len(o.frames) == 4 and len(o.anims) == 1 and [k for k in o.anims[0].keys] == [(f, t) for f, t in m1.IDLE]
        assert o.pages == ["f_gloop.csr"] and o.palettes[:1] == ["c_gloop.col"]
        assert all(len(f.hitboxes) == 1 for f in o.frames)
        assert blob[8] == 0x0F
        sp = Sprite(os.path.join(tmp, "p_gloop.opd"))
        for i in range(4):
            a, _ = sp.render(i)
            b, _ = artpack.render(packed, i)
            assert a.shape == b.shape and (a[..., 3] > 0).sum() == (b[..., 3] > 0).sum(), "frame %d draws differently" % i
        back = opdfile.read(blob)
        assert opdfile.loader_view(back.write()) == opdfile.loader_view(blob)
        for k in back.anims[0].keys:
            assert k.dx == 0 and k.dy == 0
        # per-key draw offsets survive
        a2 = opdfile.OpdFile("c_x.col", ["f_x.csr"], back.frames, [opdfile.Anim("a", [(0, 5, 3, -2), (1, 7, -4, 9)])]).write()
        assert opdfile.loader_view(a2)[4] == [[(0, 5, 3, -2), (1, 7, -4, 9)]]
        for badf in (lambda: opdfile.OpdFile("c.col", ["f.csr"], [opdfile.Frame("x", 0, 0, [], [])], []).write(),
                     lambda: opdfile.OpdFile("c.col", [], back.frames, []).write()):
            try:
                badf()
                raise AssertionError("a broken sprite was written")
            except opdfile.OpdError:
                pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "395 shipped files: %d byte for byte, %d field-equal from the bare model; new file read back and drawn" % (byte, field)


def t_csrcol():
    pages = pbyte = pfield = 0
    for p in _files(".csr"):
        d = open(p, "rb").read()
        try:
            idx, hdr = csrcol.read_csr(d)
        except csrcol.ArtError:
            continue
        pages += 1
        out = csrcol.write_csr(idx, hdr)
        if out == d[:len(out)] and len(d) == len(out):
            pbyte += 1
        if csrcol.csr_view(csrcol.write_csr(idx)) == csrcol.csr_view(d):
            pfield += 1
    banks = bbyte = bfield = 0
    for p in _files(".col"):
        d = open(p, "rb").read()
        try:
            ent, hdr, depth = csrcol.read_col(d)
        except csrcol.ArtError:
            continue
        banks += 1
        if csrcol.write_col_raw(ent, hdr) == d:
            bbyte += 1
        if csrcol.col_view(csrcol.write_col_raw(ent, bytes(0x1F) + bytes([depth]))) == csrcol.col_view(d):
            bfield += 1
    assert pages > 900 and pbyte == pages and pfield == pages, (pages, pbyte, pfield)
    assert banks > 300 and bbyte == banks and bfield == banks, (banks, bbyte, bfield)
    # new ones
    idx = (np.arange(128 * 128).reshape(128, 128) % 16).astype(np.uint8)
    c = csrcol.write_csr(idx)
    assert len(c) == 8752 and csrcol.read_csr(c)[0].tolist() == idx.tolist() and c[:2] == b"\x03\x74"
    col = csrcol.write_col({0: [(0, 0, 0), (255, 0, 0), (0, 255, 0, 3)], 5: [(10, 20, 30)]})
    assert len(col) == 16416 and col[8] == 6 and col[0x1F] == 2
    rows = csrcol.rows_rgb(col)
    assert rows[0][1][:3] == (255, 0, 0) and rows[0][2] == (0, 255, 0, 3)
    from ..sprites import parse_col
    pc = parse_col(col)
    assert tuple(pc[0][1][:3]) == (255, 0, 0)
    return "%d pages and %d palette banks byte for byte and field-equal; new page and bank written" % (pages, banks)


def t_artpack():
    rnd = np.random.default_rng(3)
    pal = rnd.integers(0, 256, (30, 3))
    img = np.zeros((200, 150, 4), np.uint8)
    img[10:190, 5:140, :3] = pal[12 + rnd.integers(0, 12, (180, 135))]
    img[10:190, 5:140, 3] = 255
    img[10:138, 5:133, :3] = pal[rnd.integers(0, 12, (128, 128))]    # the first 128x128 part: 12 other colours
    img[0:5, :, 3] = 0
    packed = artpack.pack([{"image": img, "pivot": (70, 190), "hitboxes": [(20, 20, 120, 190)]}])
    assert len(packed.frames[0].parts) == 4, "a 135x180 picture is 4 parts of at most 128"
    assert all(p.w % 2 == 0 and p.h % 2 == 0 and p.u + p.w <= 128 and p.v + p.h <= 128 for p in packed.frames[0].parts)
    back, (x0, y0) = artpack.render(packed, 0)
    src = img[10:190, 5:140]
    got = back[(10 - 190) - y0:(10 - 190) - y0 + 180, (5 - 70) - x0:(5 - 70) - x0 + 135]
    assert (got[..., :3] == src[..., :3]).all(), "pack + render is not exact"
    assert packed.frames[0].hitboxes == [(-50, -170, 100, 170)]
    assert len(packed.rows) == 2, "two sets of 12 colours need two rows (%d)" % len(packed.rows)
    # many colours: reduced to 15 per part, rows shared
    img2 = np.zeros((40, 40, 4), np.uint8)
    img2[..., :3] = rnd.integers(0, 256, (40, 40, 3))
    img2[..., 3] = 255
    p2 = artpack.pack([{"image": img2, "pivot": (20, 40)}])
    assert all(len(set(r[1:])) <= 15 for r in p2.rows.values())
    return "4-part frame exact; 1600-colour frame reduced to %d row(s) of 15" % len(p2.rows)


def t_stems():
    stems.check(["p_gloop", "f_gloop", "c_gloop"], skip="DLL_Gloop")
    for s in ("p_fczombi", "c_fczonbi"):
        try:
            stems.check([s])
            raise AssertionError("a shipped stem was accepted: " + s)
        except ValueError:
            pass
    return "%d stems in the game and DLC; the M1 stems are free, shipped ones refused" % len(stems.taken())


def t_ppcasm():
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
    m = ppcasm.Module()
    f = m.func("t")
    f.label(".top")
    want = []

    def e(text, fn, *a):
        fn(*a)
        want.append(text)
    e("addi r3, r4, -5", f.addi, 3, 4, -5)
    e("lis r6, -0x4080", f.lis, 6, 0xBF80)
    e("mulli r3, r4, 0x84", f.mulli, 3, 4, 132)
    e("ori r3, r4, 0xffff", f.ori, 3, 4, 0xFFFF)
    e("xori r3, r11, 1", f.xori, 3, 11, 1)
    e("andi. r0, r30, 1", f.andi_, 0, 30, 1)
    e("add r12, r12, r0", f.add, 12, 12, 0)
    e("subf r9, r10, r11", f.subf, 9, 10, 11)
    e("divw r3, r11, r10", f.divw, 3, 11, 10)
    e("divwu r26, r9, r8", f.divwu, 26, 9, 8)
    e("mr r31, r3", f.mr, 31, 3)
    e("and r11, r11, r5", f.and_, 11, 11, 5)
    e("cntlzw r11, r11", f.cntlzw, 11, 11)
    e("lwzx r3, r10, r11", f.lwzx, 3, 10, 11)
    e("slwi r11, r4, 2", f.slwi, 11, 4, 2)
    e("srwi r11, r11, 5", f.srwi, 11, 11, 5)
    e("rldicl r11, r6, 0x20, 0x20", f.srdi, 11, 6, 32)
    e("cmpwi cr6, r8, 0", f.cmpwi, 6, 8, 0)
    e("cmplwi cr6, r4, 9", f.cmplwi, 6, 4, 9)
    e("cmplw cr6, r30, r29", f.cmplw, 6, 30, 29)
    e("lwz r11, 0x44a4(r3)", f.lwz, 11, 17572, 3)
    e("lbz r3, 0x3d(r3)", f.lbz, 3, 61, 3)
    e("lhz r11, 0x68(r12)", f.lhz, 11, 104, 12)
    e("stw r12, -8(r1)", f.stw, 12, -8, 1)
    e("stwu r1, -0x60(r1)", f.stwu, 1, -96, 1)
    e("stb r4, 0x230(r3)", f.stb, 4, 560, 3)
    e("sth r11, 0x21c(r3)", f.sth, 11, 540, 3)
    e("lfs f1, 0x43ec(r3)", f.lfs, 1, 17388, 3)
    e("stfs f0, 0x4450(r31)", f.stfs, 0, 17488, 31)
    e("std r31, -0x10(r1)", f.std, 31, -16, 1)
    e("ld r31, -0x10(r1)", f.ld, 31, -16, 1)
    e("mflr r12", f.mflr, 12)
    e("mtlr r12", f.mtlr, 12)
    e("mtctr r11", f.mtctr, 11)
    e("bctrl ", f.bctrl)
    e("beq cr6, 0x86010000", f.bc, "eq", 6, ".top")
    e("bge cr6, 0x86010000", f.bc, "ge", 6, ".top")
    e("bdnz 0x86010000", f.bdnz, ".top")
    e("beqlr cr6", f.bclr, "eq", 6)
    e("bnelr cr6", f.bclr, "ne", 6)
    e("b 0x86010000", f.b, ".top")
    e("bl 0x86010000", f.bl, "t")
    e("blr ", f.blr)
    L = m.link(0x86000000, 0x1000, 0x10000, 0x20000)
    got = ["%s %s" % (i.mnemonic, i.op_str) for i in md.disasm(L["text"], 0x86010000)]
    assert got == want, [(a, b) for a, b in zip(got, want) if a != b][:5]
    try:
        f.addi(3, 3, 0x9000)
        raise AssertionError("an out-of-range immediate was accepted")
    except ppcasm.AsmError:
        pass
    return "%d encodings equal capstone's decoding" % len(want)


def _m1_xex():
    from . import m1
    m, how = guestlib.build(m1.spec())
    xex, info = xexwrite.write(m, m1.IMAGE_BASE, m1.NAME + ".dll")
    return xex, info, how


def t_module():
    from . import m1
    xex, info, how = _m1_xex()
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    assert not probs, probs
    from .. import enemyclone
    assert enemyclone.image_base(xex) == m1.IMAGE_BASE
    for bad, what in ((b"XEX3" + xex[4:], "magic"), (xex[:-0x10000], "size")):
        assert xexcheck.check(bad), "a broken XEX passed (%s)" % what
    rep = harness.run(xex, m1.expect())
    called = set(rep["slots_called"])
    c = guestlib.contract()
    exe_called = {s["slot"] for s in c["slots"] if s["exe_calls"]}
    stored = os.path.join(library.ROOT, "projects", "enemymods", m1.NAME, "own", m1.NAME + ".xex")
    same = os.path.exists(stored) and open(stored, "rb").read() == xex
    return ("XEX %d bytes, %d functions (%d generic, %d hand-written, %d hooks), checks clean; harness: %s; %d of the "
            "%d exe-called slots driven%s" % (len(xex), len(info["funcs"]), sum(v == "generic" for v in how.values()),
                                              sum(v == "hand" for v in how.values()), sum(v == "hook" for v in how.values()),
                                              ", ".join(rep["steps"]), len(called & exe_called), len(exe_called),
                                              "; the stored build is this one" if same else ""))


def _zombie():
    """(image, base, {slot: library function}, (allocate, free) globals) of the player's Origins zombie, or None."""
    from .. import customenemies as ce, enemyclone
    folders = ce.package_folders(library.CONTENT)
    dlc = folders.get(4)
    p = dlc and os.path.join(dlc, "dll", "enemy", "DLL_FCzombi.dll")
    if not p or not os.path.exists(p):
        return None
    try:
        img = enemyclone.unpack(p)
    except enemyclone.CloneError:
        return None
    base = enemyclone.image_base(open(p, "rb").read())
    c = guestlib.contract()
    funcs = {s["slot"]: int(s["zombie_fn"][4:], 16) for s in c["slots"] if s.get("zombie_fn")}
    return img, base, funcs, (0x884313E4, 0x884313E8)


def t_reference():
    z = _zombie()
    if not z:
        return "SKIPPED (the Origins DLC is not installed here)"
    img, base, funcs, glob = z
    xex, info, how = _m1_xex()
    c = guestlib.contract()
    n1, p1 = harness.compare_library(xex, img, base, funcs, c)
    assert not p1, p1[:10]
    n2, p2 = harness.compare_hand(xex, img, base, funcs, c, ref_globals=glob)
    assert not p2, p2
    return "%d accessor runs and %d hand-written-routine runs behave exactly as the reference library" % (n1, n2)


def codegen_report(log_path, base, size):
    """[problem lines of the codegen log that concern our image range] (empty = no analysis problem for it)."""
    import re
    out = []
    for line in open(log_path, encoding="utf-8", errors="replace"):
        for a in re.findall(r"0x([0-9A-Fa-f]{8})", line):
            if base <= int(a, 16) < base + size and re.search(r"(?i)unresolved|error|invalid|outside|fail|unknown", line):
                out.append(line.strip())
                break
    return out


def t_codegen():
    from . import m1
    xex, info, _ = _m1_xex()
    done = []
    for prof in ("dojutsu", "harmonyrecomp"):
        w = os.path.join(library.ROOT, "work", "enemy_modules", prof, m1.NAME)
        log = os.path.join(w, "codegen.log")
        if not os.path.exists(log):
            continue
        built = open(os.path.join(w, m1.NAME + ".dll"), "rb").read()
        assert built == xex, "%s: the build is of an older XEX" % prof
        probs = codegen_report(log, m1.IMAGE_BASE, info["image_size"])
        assert not probs, (prof, probs[:5])
        text = open(log, encoding="utf-8", errors="replace").read()
        assert "done   %s.dll" % m1.NAME in text, "%s: codegen did not finish our module" % prof
        gen = os.path.join(w, "generated", m1.NAME.lower())
        src = "".join(open(os.path.join(gen, f), encoding="utf-8", errors="replace").read()
                      for f in os.listdir(gen) if f.endswith(".cpp"))
        missing = [a for _, a, _ in info["funcs"] if ("%08X" % a) not in src]
        assert not missing, "%s: functions not generated: %s" % (prof, ["%08X" % a for a in missing[:5]])
        lib = os.path.join(library.ROOT, "projects", "enemymods", m1.NAME, prof, "harmonyrecomp_%s.dll" % m1.NAME)
        assert os.path.exists(lib), "%s: no host library in the store" % prof
        done.append("%s: 0 problems in our range, %d functions generated, host library %d bytes" % (prof, len(info["funcs"]), os.path.getsize(lib)))
    return "; ".join(done) if done else "SKIPPED (M1's modules were not built here)"


def t_package():
    from . import m1
    from .. import build_package, chapterpack, customenemies as ce, enemyproxy, txrc
    from ..stage import SetFile
    if not ce.module_profiles(m1.NAME):
        return "SKIPPED (M1's modules were not built here)"
    with open(m1.LEVEL, encoding="utf-8") as f:
        project = json.load(f)
    tmp = tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))
    try:
        res = build_package.build(project, install=False, out_dir=tmp)
        dst = res["path"]
        recipe = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
        e = recipe["enemies"][0]
        assert e["base"] == "own" and e["own"]["name"] == m1.NAME and e["own"]["profiles"] == ["dojutsu", "harmonyrecomp"]
        st = os.path.join(dst, "data", "enemy", "own", m1.NAME.lower())
        assert sorted(os.listdir(os.path.join(st, "sprites"))) == ["c_gloop.col", "f_gloop.csr", "p_gloop.opd"]
        for prof in ("dojutsu", "harmonyrecomp"):
            assert os.path.exists(os.path.join(dst, "hodmods", prof, "harmonyrecomp_%s.dll" % m1.NAME))
        assert chapterpack.recipe_format(dst) == chapterpack.FORMAT_OWN
        # a .hodchapter of it: the own enemy travels whole, no official-path file, format 6
        hdr = os.path.join(dst, res["content_id"] + ".header")
        pack = os.path.join(tmp, "m1.hodchapter")
        chapterpack.export_package(dst, hdr, pack, {"title": "M1", "package": 20, "stage": res["stage"]})
        man = chapterpack.read_manifest(pack)
        assert man["format"] == (chapterpack.FORMAT_LINKS if "links.json" in __import__("zipfile").ZipFile(pack).namelist() else chapterpack.FORMAT_OWN) and man["custom_enemies"] == 1 and not man["needs_dlc"]
        assert sorted(man["enemy_modules"]) == ["dojutsu", "harmonyrecomp"]
        import zipfile
        names = zipfile.ZipFile(pack).namelist()
        assert any(n.endswith("/%s.xex" % m1.NAME) for n in names) and not any("/dll/enemy/" in n for n in names)
        # finalize (what Play / the mod loader's install does) into this temp copy, package 20
        out = ce.finalize(dst, 20, library.CONTENT)
        o = out[0]
        gn = ce.clone_game_name(m1.NAME, 20)
        assert o["own"] and not o["clone"] and o["game_name"] == gn and o["index"] == ce.global_index(20, 0)
        x = open(os.path.join(dst, "dll", "enemy", gn + ".dll"), "rb").read()
        assert x == open(os.path.join(st, m1.NAME + ".xex"), "rb").read() and not xexcheck.check(x)
        assert sorted(os.listdir(os.path.join(dst, "data", "enemy", m1.NAME))) == ["c_gloop.col", "f_gloop.csr", "p_gloop.opd"]
        assert os.path.exists(os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % o["index"]))
        recs = ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam20.dat"))
        v = ce.record_values(recs[0])
        assert ce.record_name(recs[0]) == gn and v["hp"] == m1.STATS["hp"] and v["common"] == 0xD0001 and v["bestiary"]
        assert struct.unpack_from(">I", recs[0], 0)[0] == 66 and struct.unpack_from(">H", recs[0], 0x4E)[0] == ce.compendium_number(20, 0)
        key, files = txrc.read(open(os.path.join(dst, "data", "text", "textres20_en.txrc"), "rb").read())
        assert files[0][9][0] == "Gloop" and files[0][10][0] == m1.DESC
        sf = SetFile.parse(open(os.path.join(dst, "data", "stage", res["stage"] + "_set.dat"), "rb").read())
        assert [e.name for e in sf.enemies] == [gn] * 3
        # the proxy's view: the package's module for each recomp, at its address (enemyproxy.package_modules)
        market = os.path.join(tmp, "market")
        os.makedirs(market)
        shutil.copytree(dst, os.path.join(market, "HoDEditor_20"))
        for prof in ("dojutsu", "harmonyrecomp"):
            mods = enemyproxy.package_modules(market, prof)
            assert [(i["name"], i["image_base"], i["guest_path"]) for _, i, _ in mods] == [(m1.NAME, m1.IMAGE_BASE, "dll/enemy/dll_gloop.dll")]
        # and its plan: the module is required (without it the stage would stop the game) and nothing else is said
        exe = os.path.join(library.ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
        if os.path.exists(exe):
            lib = enemyproxy.package_modules(market, "dojutsu")[0][2]
            old = enemyproxy.approved
            enemyproxy.approved = lambda: {enemyproxy._sha(lib): os.path.basename(lib)}
            try:
                plan = enemyproxy.plan(exe, market)
                assert [i["name"] for _, i, _ in plan["modules"]] == [m1.NAME], plan
                assert not plan["unusable"] and not plan["problems"], plan["problems"]
                shutil.rmtree(os.path.join(market, "HoDEditor_20", "hodmods"))
                plan = enemyproxy.plan(exe, market)
                assert "HoDEditor_20" in plan["unusable"], "a missing own module was not flagged"
            finally:
                enemyproxy.approved = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ("built + staged, exported as format %d (%d files, own enemy whole, no DLC paths), finalized for package 20 as "
            "%s (record, text, names, sprites, portrait, XEX), registered by the proxy plan; a missing module is flagged"
            % (chapterpack.FORMAT_OWN, len(names), gn))


TESTS = ["opd", "csrcol", "artpack", "stems", "ppcasm", "module", "reference", "codegen", "package"]
# (M2: movement; selftest_m2.py)
from .selftest_m2 import (t_m2ppcasm, t_m2module, t_m2probes, t_m2walk, t_m2level, t_m2codegen, t_m2perch,  # noqa: E402
                          TESTS as _M2_TESTS)
TESTS += _M2_TESTS
# (M3: the AI compiled to PowerPC, and the S1 review's own-build check; selftest_m3.py)
from .selftest_m3 import (t_m3ppcasm, t_m3fmod, t_m3check, t_m3diffpre, t_m3diffgen, t_m3lib,  # noqa: E402
                          t_m3example, t_m3module, t_m3codegen, t_m3package, t_s1own, TESTS as _M3_TESTS)
TESTS += _M3_TESTS
# (M4 step 1: a from-scratch enemy as data, ownedit.py and the enemylib own kind; selftest_m4.py)
from .selftest_m4 import t_m4model, t_m4sheet, t_m4snort, t_m4package, t_m4gameart, t_m4colours, t_m4review, t_m4loop, t_m4flow, t_m4start, t_m4store, t_m4share, t_m4d, t_m4e, TESTS as _M4_TESTS  # noqa: E402,E501
TESTS += _M4_TESTS
# (M5: the attack box and own projectiles; selftest_m5.py)
from .selftest_m5 import t_m5attack, t_m5shotlib, t_m5shoot, TESTS as _M5_TESTS  # noqa: E402
TESTS += _M5_TESTS
# (own sounds, 2026-12-01: selftest_snd.py)
from .selftest_snd import t_sndunit, t_sndxex, t_sndlife, t_sndpackage, TESTS as _SND_TESTS  # noqa: E402
TESTS += _SND_TESTS
# (the boss setting, 2026-12-02: selftest_boss.py)
from .selftest_boss import t_bossunit, t_bossxex, t_bosspackage, TESTS as _BOSS_TESTS  # noqa: E402
TESTS += _BOSS_TESTS
# (ROM art and sound for enemies made from scratch, 2026-12-05: selftest_rom.py)
from .selftest_rom import t_romunit, t_rompackage, TESTS as _ROM_TESTS  # noqa: E402
TESTS += _ROM_TESTS
# (script enemies, 2026-12-23: selftest_script.py)
from .selftest_script import t_scriptkind, TESTS as _SCRIPT_TESTS  # noqa: E402
TESTS += _SCRIPT_TESTS


def main(argv):
    gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)
    names = argv or TESTS
    fails = skipped = 0
    for n in names:
        t = time.time()
        try:
            msg = globals()["t_" + n]()
            skip = str(msg).startswith("SKIPPED")   # (it checked nothing: said, and not counted as passed)
            skipped += skip
            print("%s %-9s %5.1fs  %s" % ("SKIP" if skip else "PASS", n, time.time() - t, msg))
        except Exception as e:  # noqa: BLE001
            import traceback
            fails += 1
            print("FAIL %-9s %5.1fs  %s" % (n, time.time() - t, e))
            traceback.print_exc()
    if fails or skipped < len(names):
        print("%d of %d passed%s" % (len(names) - fails - skipped, len(names), ", %d skipped" % skipped if skipped else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
