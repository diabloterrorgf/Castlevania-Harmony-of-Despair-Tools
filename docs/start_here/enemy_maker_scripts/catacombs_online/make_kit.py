r"""Catacombs online test kit (owed 279-282, 286-287): a copy of the tester's real "The Moonlight Within" chapter in
which the players start beside Cerberus's boss door instead of in the long start shaft (GT-2c, 3319d253: the shaft
could not be left by pad macros, so Cerberus was never reached).

Only the copy changes; the tester's file is read, never written. Changes, in both difficulties' set files:
  - the six player starts: inside Cerberus's boss room (room 24, past the left boss door at x 2256, which stays shut
    until the boss dies: GT-2c2 run 5, 2026-12-05), on its floor (y 1247 = one pixel above the floor at 1248) at
    x 2300..2380 px, facing right; Cerberus ("~CE0") is at 2536;
  - the strength floats' HP entries (sub_82240538: HP, attack, defence of ordinary enemies, then of bosses): ordinary
    HP x0.25, boss HP x0.04 (Cerberus's 2000-2500 HP -> about 80-100: a short fight; attack and defence unchanged);
  - one more Poison Worm ("~CE2", hanging from the corridor ceiling, y 1137) and Skeleton Bomber ("~CE1", on the
    floor) at the corridor's left end (x 1990 and 1930), so 286 has both kinds in sight of the start; appended after
    the chapter's own placements, so every earlier placement keeps its index.
The manifest title becomes "<title> (test start)" (a new pack hash, so its own uuid: it never replaces the original).
The editor project inside (editor/level.hodlevel.zip) is the original's, untouched.

usage (repo .venv python, -I):
  python -I make_kit.py [--src <.hodchapter>] [--out <.hodchapter>] [--check]
  default src: %USERPROFILE%\Downloads\Catacombs-mwld6cy6dcg6.hodchapter
  default out: work\catacombs_online_kit\Catacombs-test-start.hodchapter
  --check: read the copy back and check every change against the stage's collision (hit2) and the original"""
import json
import os
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
from hodlib import chapterpack, stage  # noqa: E402

SRC = os.path.join(os.path.expanduser("~"), "Downloads", "Catacombs-mwld6cy6dcg6.hodchapter")
SRC_MD5 = "65e5a3d4706d096132f83968658463a2"   # (both Downloads copies, checked 2026-12-05)
OUT = os.path.join(REPO, "work", "catacombs_online_kit", "Catacombs-test-start.hodchapter")

FLOOR_Y = 1247                     # px (the corridor floor's top row is 1248, as the corridor chests' y 1247)
CEILING_Y = 1137                   # px (row 1120 is rock, 1136 open: the worm hangs 1 px under, as Dana's placements)
STARTS_X = [2300 + 16 * k for k in range(6)]
BOSS_DOOR_X = 2256                 # (left boss door; the right one is at 2784)
BOSS_DOOR_RIGHT_X = 2784
CERBERUS = "~CE0"
WORM, BOMBER = "~CE2", "~CE1"      # (custom_enemies.json rows: 0 Cerberus, 1 Skeleton Bomber, 2 Poison Worm)
EXTRA = [(WORM, 1990, CEILING_Y), (BOMBER, 1930, FLOOR_Y)]
HP_ORDINARY, HP_BOSS = 0.25, 0.04
SETS = ("set", "set_hard")
SOLID = 3                          # (this stage's solid collision code)


def _set_name(stage_name, which):
    return "package/data/stage/%s_%s.dat" % (stage_name, which)


def patch_set(b):
    sf = stage.SetFile.parse(b)
    if not any(e.name == CERBERUS for e in sf.enemies):
        raise SystemExit("no %s (Cerberus) placement in the set file: not the expected chapter" % CERBERUS)
    sf.players = [((x << 1) | 1, FLOOR_Y) for x in STARTS_X][:len(sf.players) or 6]
    f = list(struct.unpack(">6f", sf.player_floats[:24]))
    f[0], f[3] = HP_ORDINARY, HP_BOSS
    sf.player_floats = struct.pack(">6f", *f) + sf.player_floats[24:]
    for name, x, y in EXTRA:
        sf.enemies.append(stage.Enemy(x << 1, y, name, 0, b"\0" * 8))
    return sf.serialize()


def build(src, out):
    with zipfile.ZipFile(src) as z:
        m = json.loads(z.read("manifest.json"))
        st = m["stage"]
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        tmp = out + ".tmp"
        with zipfile.ZipFile(tmp, "w") as w:
            for info in z.infolist():
                data = z.read(info.filename)
                if info.filename in (_set_name(st, s) for s in SETS):
                    data = patch_set(data)
                elif info.filename == "manifest.json":
                    m2 = dict(m, title=m["title"] + " (test start)")
                    data = json.dumps(m2, indent=1, ensure_ascii=False).encode("utf-8")
                w.writestr(info, data, compress_type=info.compress_type)
        os.replace(tmp, out)
    return out


def _md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(src, out):
    bad = []
    chapterpack.read_manifest(out)   # (raises for anything the Mod Loader would refuse)
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        m = json.loads(b.read("manifest.json"))
        st = m["stage"]
        if not m["title"].endswith(" (test start)"):
            bad.append("title %r" % m["title"])
        if sorted(a.namelist()) != sorted(b.namelist()):
            bad.append("file list differs")
        changed = {_set_name(st, s) for s in SETS} | {"manifest.json"}
        for n in a.namelist():
            if n not in changed and a.read(n) != b.read(n):
                bad.append("%s changed" % n)
        hit = stage.Hit2.parse(b.read("package/data/stage/%s_hit.hit2" % st))
        cell = lambda x, y: hit.cells[y // 16][x // 16]
        for s in SETS:
            old, new = stage.SetFile.parse(a.read(_set_name(st, s))), stage.SetFile.parse(b.read(_set_name(st, s)))
            if len(new.players) != len(old.players):
                bad.append("%s: player count" % s)
            for x2, y in new.players:
                x = x2 >> 1
                if not (x2 & 1) or not BOSS_DOOR_X + 32 <= x < BOSS_DOOR_RIGHT_X - 32:
                    bad.append("%s: start %d not facing right / not between the boss doors" % (s, x))
                cer_room = cell(2536, 1246) >> 8
                if cell(x, y) & 0xFF or (cell(x, y + 1) & 0xFF) != SOLID or cell(x, y) >> 8 != cer_room:
                    bad.append("%s: start (%d, %d) not standing on the boss room floor (room %d)" % (s, x, y, cer_room))
            fo, fn = struct.unpack(">6f", old.player_floats[:24]), struct.unpack(">6f", new.player_floats[:24])
            if fn[0] != HP_ORDINARY or abs(fn[3] - HP_BOSS) > 1e-6 or (fn[1], fn[2], fn[4], fn[5]) != (fo[1], fo[2], fo[4], fo[5]):
                bad.append("%s: strength floats %s (was %s)" % (s, fn, fo))
            if new.enemies[:len(old.enemies)] != old.enemies or len(new.enemies) != len(old.enemies) + len(EXTRA):
                bad.append("%s: the chapter's own placements changed" % s)
            for e, (name, x, y) in zip(new.enemies[len(old.enemies):], EXTRA):
                if (e.name, e.x >> 1, e.y) != (name, x, y) or e.flags:
                    bad.append("%s: extra %s" % (s, e))
                if cell(x, y) & 0xFF:
                    bad.append("%s: extra %s inside rock" % (s, name))
            if (cell(1990, CEILING_Y - 16) & 0xFF) != SOLID or (cell(1930, FLOOR_Y + 1) & 0xFF) != SOLID:
                bad.append("%s: worm not under the ceiling / bomber not on the floor" % s)
            if old.gimmicks != new.gimmicks or old.spawners != new.spawners or old.trailer != new.trailer:
                bad.append("%s: gimmicks/spawners changed" % s)
            cer = [e for e in new.enemies if e.name == CERBERUS]
            print("%s: starts x %s y %d; floats %s; Cerberus at %s; +%s" % (
                s, [p[0] >> 1 for p in new.players], FLOOR_Y, ["%.2f" % v for v in fn],
                [(e.x >> 1, e.y) for e in cer], ", ".join("%s (%d, %d)" % t for t in EXTRA)))
    for x in bad:
        print("  BAD:", x)
    print("check", "passed" if not bad else "FAILED")
    return 0 if not bad else 1


def main():
    args = sys.argv[1:]
    get = lambda k, d: args[args.index(k) + 1] if k in args else d
    src, out = get("--src", SRC), get("--out", OUT)
    if not os.path.isfile(src):
        raise SystemExit("source chapter not found: %s (pass --src)" % src)
    if os.path.exists(out) and os.path.samefile(src, out):
        raise SystemExit("--out is the source chapter: never written")
    md5 = _md5(src)
    if md5 != SRC_MD5:
        print("note: source md5 %s is not the tester's 2026-11-26 file (%s): starts may need a new spot" % (md5, SRC_MD5))
    build(src, out)
    print("wrote", out, "md5", _md5(out))
    return check(src, out) if "--check" in args else 0


if __name__ == "__main__":
    sys.exit(main())
