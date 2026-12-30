"""Placements anywhere in a level up to 4095 x 4095 cells (stage.py's 32-bit table; docs/research/OPENHOD_WIDE_PLACEMENTS.md):
the words, the table there and back, levels of at most 512 cells unchanged, and the engine's own reader
(src/hod/wideplace/wideplace.h of an OpenHoD source tree) on the files these tools write.

Run: py -3 -I tools/hodlib/test_wideplace.py [OPENHOD_SOURCE]
  OPENHOD_SOURCE: an OpenHoD source tree (default: recomps/hodfork/HarmonyRecomp-bigplace or HarmonyRecomp-sdk here); the
  engine part is skipped, and says so, without one that has the reader or without the toolchain's clang."""
import copy
import io
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import bossrooms, bossrules, build_package, chapterpack, enemypaths, musiczones, roomids, stage, toolcaps  # noqa: E402
from hodlib.stage import Enemy, Gimmick, SetFile, Spawner, g_px, g_word, x_px, x_word, y_px, y_word  # noqa: E402

FAILS = []


def ok(what, cond, got=None):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or got is None else "  got %r" % (got,)))
    if not cond:
        FAILS.append(what)


def raises(what, f, text=""):
    try:
        f()
    except ValueError as e:
        return ok(what, text in str(e), str(e))
    ok(what, False, "no ValueError")


# ------------------------------------------------------------------------------------------------ the words
ok("x: every pixel and facing there and back", all(
    x_px(x_word(p, f)) == p and x_word(p, f) & 1 == f for p in range(-0x4000, 0x10000) for f in (0, 1)))
ok("y: every pixel and gate there and back", all(
    y_px(y_word(p, g)) == p and y_word(p, g) & 0xC000 == g for p in range(-0x2000, 0x10000) for g in (0, 0x4000, 0x8000, 0xC000)))
ok("gimmick: every pixel there and back", all(g_px(g_word(p)) == p for p in range(-0x8000, 0x10000)))
ok("the words of today are today's", all(x_word(p, 1) == p << 1 | 1 for p in range(0x4000)) and
   all(y_word(p, 0xC000) == p | 0xC000 for p in range(0x2000)) and all(g_word(p) == p for p in range(0x8000)) and
   g_word(-32) == 0xFFE0)
ok("the words past them, as the design has them", [x_word(16384, 1), y_word(8192, 0x4000), g_word(32768)] ==
   [0x20000 + 32769, 0x14000, 0x18000])
ok("the highest words", [x_word(65535, 1), y_word(65535, 0xC000) | 0x2000, g_word(65535)] ==
   [stage.MAX_X_WORD, stage.MAX_Y_WORD, stage.MAX_G_WORD])
for f, lo in ((x_word, -0x4001), (y_word, -0x2001), (g_word, -0x8001)):
    raises("%s: past the level's last pixel" % f.__name__, lambda: f(65536), "outside")
    raises("%s: below the lowest" % f.__name__, lambda: f(lo), "outside")


# ------------------------------------------------------------------------------------------------ the table
def some(w, h, seed, n=40):
    """(a wide SetFile of a w x h cell level, its places in pixels as the table must have them)"""
    r, W, H = random.Random(seed), w * 16, h * 16
    edge = [0, 8191, 8192, 16383, 16384, 32767, 32768]
    xs, ys = ([v for v in edge + [m - 1] if v < m] for m in (W, H))
    at = [(x, y) for x in xs for y in ys] + [(r.randrange(W), r.randrange(H)) for _ in range(n)]
    sf, px = SetFile(wide=True), [[], [], [], []]
    gate = lambda i: (0, 0x4000, 0x8000, 0xC000)[i % 4]  # noqa: E731
    for i, (x, y) in enumerate(at):
        x2, y2 = at[-1 - i]
        sf.players.append((x_word(x, i & 1), y_word(y, gate(i))))
        sf.enemies.append(Enemy(x_word(x, i & 1), y_word(y, gate(i)), "zombi", i, bytes(range(8))))
        sf.spawners.append(Spawner(x, y_word(y, gate(i)), x2, y_word(y2), "zombi"))
        sf.gimmicks.append(Gimmick(g_word(x), g_word(y), "candle", b"\1\2\3\4" * (i % 5)))
        for k, v in enumerate(((x, y), (x, y, x2, y2), (x, y), (x, y))):
            px[k].append(v)
    sf.gimmicks.append(Gimmick(g_word(-32), g_word(-32), "Rock"))
    px[3].append((-32, -32))
    return sf, px


def table_px(b):
    """A file's table as [players, spawners, enemies, gimmicks] pixel tuples, read by the design alone."""
    off = struct.unpack_from(">I", b, 0x2C)[0]
    assert b[0x28:0x2C] == b[off:off + 4] == b"WPL1" and off % 4 == 0
    size, *n = struct.unpack_from(">5I", b, off + 4)
    out, at = [], off + 24
    for c, k in zip(n, (2, 4, 2, 2)):
        out.append([struct.unpack_from(">%di" % k, b, at + 4 * k * i) for i in range(c)])
        at += 4 * k * c
    assert at == off + size == len(b)
    return out


FILES = {}
for w, h in ((513, 12), (2000, 1000), (4095, 4095)):
    sf, px = some(w, h, w)
    b = FILES[w, h] = sf.serialize()
    ok("%d x %d: the table has every place" % (w, h), table_px(b) == px)
    back = SetFile.parse(b)
    ok("%d x %d: read back, the words are the same" % (w, h), back == sf)
    ok("%d x %d: written again, the same bytes" % (w, h), back.serialize() == b)
    old = SetFile.parse(b[:0x28] + b"\0" * 8 + b[0x30:struct.unpack_from(">I", b, 0x2C)[0]])
    near = lambda p, top: min(p, top)  # noqa: E731
    ok("%d x %d: the old records have the nearest place, the facing, the gate and the rest" % (w, h),
       [(x_px(e.x), y_px(e.y), e.x & 1, e.y & 0xC000, e.name, e.flags, e.params) for e in old.enemies] ==
       [(near(x, 16383), near(y, 8191), e.x & 1, e.y & 0xC000, e.name, e.flags, e.params) for (x, y), e in zip(px[2], sf.enemies)] and
       [(s.x1, y_px(s.y1), s.x2, y_px(s.y2), s.y1 & 0xC000) for s in old.spawners] ==
       [(near(a, 32767), near(c, 8191), near(d, 32767), near(e, 8191), s.y1 & 0xC000) for (a, c, d, e), s in zip(px[1], sf.spawners)] and
       [(g_px(g.x), g_px(g.y), g.params) for g in old.gimmicks] ==
       [(near(x, 32767), near(y, 32767), g.params) for (x, y), g in zip(px[3], sf.gimmicks)])

sf, _ = some(600, 600, 5)
for trailer, delta in ((b"", 0), (b"abc", 0), (b"abcde", 2), (b"12345678", -8), (b"", 7)):
    sf.trailer, sf.size_delta = trailer, delta
    b = sf.serialize()
    back = SetFile.parse(b)
    ok("a trailer of %d bytes and a size %+d: places kept, written again the same" % (len(trailer), delta),
       back.gimmicks == sf.gimmicks and back.serialize() == b and back.trailer.startswith(trailer))
sf.trailer, sf.size_delta = b"", 0
good = sf.serialize()
off = struct.unpack_from(">I", good, 0x2C)[0]


def bent(at, v):
    b = bytearray(good)
    struct.pack_into(">I", b, at, v)
    return bytes(b)


for what, b in (("offset not aligned", bent(0x2C, off + 2)), ("offset inside the old list", bent(0x2C, 0x40)),
                ("another format", bent(off, 0x57504C32)), ("size", bent(off + 4, 24)), ("count", bent(off + 8, 1)),
                ("gimmick count", bent(off + 20, 1)), ("cut short", good[:-4])):
    raises("a damaged table is refused: " + what, lambda: SetFile.parse(b), "damaged set file")
one = SetFile(players=[(10, 10)], enemies=[Enemy(x_word(20000), 5, "zombi")])
raises("a word past 16 bits without the table", one.serialize, "an enemy")
raises("a word no placement has", SetFile(wide=True, players=[(0x40000, 1)]).serialize, "a player start")

# ------------------------------------------------------------------------------------------------ the builder
layer = {"players": [[801, 1119]], "player_floats": "", "enemies": [{"x": 2240, "y": 1119, "name": "zombi", "params": "0" * 16}],
         "spawners": [{"x1": 5, "y1": 6, "x2": 70, "y2": 80, "name": "zombi", "params": "0" * 16}],
         "gimmicks": [{"x": 0xFFE0, "y": 9, "name": "moveFloor", "params": struct.pack(">7i", 0, 0, 1, 50, 0, -16, 5).hex()}]}
b = build_package.make_set(layer)
ok("a level of at most 512 cells: no table, the header's words 0", not stage.has_wide_table(b) and b[0x28:0x40] == b"\0" * 24 and
   not SetFile.parse(b).wide and SetFile.parse(b).serialize() == b)
raises("a wide level: a floor's point left of it", lambda: build_package.make_set(layer, wide=True), "moveFloor")
for name, words, at, bad in (("+moveFloor2", (0, 0, 1, -50, 0, 65535, 65535), (0xFFE0, 5), False), ("moveFloor", (0, 0, 1, 50, 0), (0, 0), False),
                             ("moveFloor", (0, 0, 1, 50, 0, 5, 65536), (0, 0), True), ("magnetHook", (40000, 50000), (g_word(40000), 5), False),
                             ("magnetHook", (40000, 50000), (0xFFE0, 5), True), ("magnetHook", (5, -1), (5, 5), True), ("candle", (-5, -5), (0xFFE0, 5), False)):
    g = [{"name": name, "x": at[0], "y": at[1], "params": struct.pack(">%di" % len(words), *words).hex()}]
    f = lambda: build_package.check_half_points(g)  # noqa: E731
    raises("refused: %s %r at %r" % (name, words, at), f, name) if bad else ok("taken: %s %r at %r" % (name, words, at), f() is None)
q = copy.deepcopy(layer)
q["gimmicks"] = []
b = build_package.make_set(q, wide=True)
ok("a wide level writes the table", stage.has_wide_table(b) and table_px(b)[2] == [(1120, 1119)])
FEATURES = []
saved = toolcaps.has_feature
toolcaps.has_feature = lambda name, exe=None: name in FEATURES
try:
    ok("only a level over 512 cells a side is wide", [stage.is_wide(*s) for s in ((512, 512), (513, 12), (16, 513))] == [False, True, True])

    # -------------------------------------------------------------------------------------------- a chapter package
    def pack(data, name="stage31_00_set.dat"):
        f = io.BytesIO()
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("package/data/stage/" + name, data)
            z.writestr("package/data/stage/stage31_00_hit.hit2", b"*HT*")
        return zipfile.ZipFile(f)
    plain = build_package.make_set(q)
    ok("a package with the table is found (Normal, Hard or Survival)", all(chapterpack.wide_places(pack(b, n)) for n in (
        "stage31_00_set.dat", "stage31_00_set_hard.dat", "survival_set.dat")) and not chapterpack.wide_places(pack(plain)))

    # -------------------------------------------------------------------------------------------- rows bound by place
    far = {"x": x_word(65000, 1), "y": y_word(60000, 0x4000)}
    ok("boss rules: a far placement's row", bossrules.clean_rows([dict(far, kind="tag", name="zombi")]) == [dict(far, kind="tag", name="zombi")])
    ok("boss rules: past the words, none", not bossrules.clean_rows([dict(far, kind="tag", name="zombi", x=0x40000)]) and
       not bossrules.clean_rows([dict(far, kind="tag", name="zombi", y=0x80000)]))
    ok("boss rules: the gated placement is named with its pixel", "at (" in "".join(bossrules.gated_needs(
        {"normal": {"enemies": [dict(far, name="zombi", boss_need=True)]}})) and ", 60000)" in "".join(bossrules.gated_needs(
            {"normal": {"enemies": [dict(far, name="zombi", boss_need=True)]}})))
    door = bossrooms.DOOR_NAMES[0] if isinstance(bossrooms.DOOR_NAMES, (list, tuple)) else sorted(bossrooms.DOOR_NAMES)[0]
    ok("boss rooms: far doors and enemies, a negative door as ever", bossrooms._marks(
        [{"x": g_word(40000), "y": g_word(-32), "name": door}, {"x": -32, "y": 5, "name": door}], True) ==
        [{"x": 0x10000 + 40000, "y": 0xFFE0, "name": door}, {"x": 0xFFE0, "y": 5, "name": door}] and
        bossrooms._marks([dict(far, name="zombi")], False) == [dict(far, name="zombi")] and
        not bossrooms._marks([{"x": 0x20000, "y": 5, "name": door}], True))
    rooms = np.ones((4095, 4095), np.uint8)   # (rooms of 2 x 2 cells at each far placement)
    spots = {2: (40000, 50000), 3: (20000, 9000), 4: (33000, 30000)}
    for n, (x, y) in spots.items():
        rooms[y // 16 - 1:y // 16 + 1, x // 16 - 1:x // 16 + 1] = n
    at = lambda n, fx, fy: {"x": fx(spots[n][0]), "y": fy(spots[n][1])}  # noqa: E731
    sp = {"x1": spots[4][0], "y1": y_word(spots[4][1], 0x8000), "x2": spots[4][0] + 4, "y2": y_word(spots[4][1] + 4), "name": "zombi"}
    marks = roomids.special_rooms({"normal": {"enemies": [dict(at(3, x_word, y_word), name="@c1")], "spawners": [sp],
                                              "gimmicks": [dict(at(2, g_word, g_word), name="enemySwitch")]}}, rooms)
    ok("room numbers: a far switch, enemy and spawner mark their own rooms", set(marks) == {2, 3, 4}, marks)
    path = {"id": 1, "points": [[64000, 60000], [64200, 60000]]}
    proj = {"normal": {"paths": [path], "enemies": [dict(far, name="axe_am", path=1)]}}
    data = enemypaths.project_data(proj)
    ok("patrol paths: a far enemy keeps its path", bool(data) and data["links"][0]["x"] == far["x"] and data["links"][0]["y"] == far["y"] and
       enemypaths.clean_data(data) == data, data)
    ok("patrol paths: a far walker stands on its path", not any("walks" in s for s in enemypaths.problems(proj)), enemypaths.problems(proj))

    # -------------------------------------------------------------------------------------------- music zones
    Z = {"x": 100, "y": 100, "w": 50, "h": 50, "cue": "BGM_DLC01_05"}
    F = dict(Z, x=60000, y=65486)
    raises("a far zone on a build without the feature: the level isn't built", lambda: musiczones.clean_zones([F], strict=True), "outside the stage")
    ok("kept when read", musiczones.clean_zones([F]) == [F])
    ok("left out alone for such a build", musiczones.fork_text(musiczones.within({"a": [Z, F], "b": [F]}, musiczones.max_px())) ==
       musiczones.fork_text({"a": [Z]}))
    FEATURES.append(stage.WIDE_FEATURE)
    ok("with it, taken to the last pixel", musiczones.clean_zones([F], strict=True) == [F] and
       musiczones.fork_text(musiczones.within({"a": [F]}, musiczones.max_px())).endswith("a 60000 65486 50 50 BGM_DLC01_05\n"))
    raises("and no further", lambda: musiczones.clean_zones([dict(F, h=51)], strict=True), "outside the stage")
finally:
    toolcaps.has_feature = saved

# ------------------------------------------------------------------------------------------------ the engine's own reader
READER = r"""
#include <cstdio>
#include <vector>
#include "wideplace/wideplace.h"
using namespace hod;
int main(int argc, char** argv) {
  for (int f = 1; f < argc; ++f) {
    std::vector<uint8_t> m(0x10000);
    FILE* in = std::fopen(argv[f], "rb");
    if (!in) return 1;
    uint8_t buf[4096];
    for (size_t n; (n = std::fread(buf, 1, sizeof buf, in));) m.insert(m.end(), buf, buf + n);
    std::fclose(in);
    uint8_t* b = m.data();
    const auto t = wideplace::TableOf(b, 0x10000);
    std::printf("{\"on\": %d, \"why\": \"%s\", \"px\": [[", t.on, wideplace::Text(t.why));
    for (uint32_t i = 0; i < t.n_players; ++i) std::printf("%s[%d, %d]", i ? "," : "", t.Player(b, i, 0, -9), t.Player(b, i, 1, -9));
    std::printf("], [");
    for (uint32_t i = 0; i < t.n_pools; ++i)
      std::printf("%s[%d, %d, %d, %d]", i ? "," : "", t.Pool(b, i, 0, -9), t.Pool(b, i, 1, -9), t.Pool(b, i, 2, -9), t.Pool(b, i, 3, -9));
    std::printf("], [");
    for (uint32_t i = 0; i < t.n_enemies; ++i) std::printf("%s[%d, %d]", i ? "," : "", t.Enemy(b, i, 0, -9), t.Enemy(b, i, 1, -9));
    std::printf("], [");
    for (uint32_t i = 0; i < t.n_gimmicks; ++i) std::printf("%s[%d, %d]", i ? "," : "", t.Gimmick(b, i, 0, -9), t.Gimmick(b, i, 1, -9));
    std::printf("]]}\n");
  }
  // the rows' words: every one the tools write, a checksum of what the engine makes of them
  uint64_t sum = 0;
  for (uint32_t w = 0; w <= levelrules::mem::kRowYMax; ++w) {
    if (w <= levelrules::mem::kRowXMax) sum = sum * 31 + static_cast<uint32_t>(levelrules::mem::RowX(w));
    sum = sum * 31 + static_cast<uint32_t>(levelrules::mem::RowY(w));
    if (w <= levelrules::mem::kRowGimmickMax) sum = sum * 31 + static_cast<uint32_t>(levelrules::mem::RowGimmick(w));
  }
  std::printf("%llu\n", static_cast<unsigned long long>(sum));
}
"""


def engine(src):
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src))))
    clang = next((c for r in (ROOT, repo) for c in [os.path.join(r, "toolchain", "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")]
                  if os.path.isfile(c)), None)
    if not clang:
        return print("skip the engine's reader: no clang in toolchain")
    with tempfile.TemporaryDirectory() as tmp:
        cpp, exe = os.path.join(tmp, "read.cpp"), os.path.join(tmp, "read.exe")
        with open(cpp, "w") as f:
            f.write(READER)
        r = subprocess.run([clang, "-std=c++20", "-O1", "-D_CRT_SECURE_NO_WARNINGS", "-I", os.path.join(src, "src", "hod"), cpp, "-o", exe], capture_output=True, text=True)
        if r.returncode:
            return ok("the engine's reader compiles", False, r.stderr[-1500:])
        files = dict(FILES)
        files["plain"], files["bad"] = plain, bent(off + 8, 1)
        names = []
        for k, data in files.items():
            names.append(os.path.join(tmp, "%s.dat" % (k if isinstance(k, str) else "%dx%d" % k)))
            with open(names[-1], "wb") as f:
                f.write(data)
        *lines, words = subprocess.run([exe] + names, capture_output=True, text=True, check=True).stdout.splitlines()
        got = dict(zip(files, map(json.loads, lines)))
        for k in FILES:
            ok("%d x %d: the engine reads every place the tools wrote" % k,
               got[k]["on"] == 1 and got[k]["px"] == [[list(p) for p in lay] for lay in some(*k, k[0])[1]], got[k]["why"])
        ok("a plain file: the engine finds no table", got["plain"]["on"] == 0 and not got["plain"]["why"])
        ok("a bent table: the engine keeps the old list, and says why", got["bad"]["on"] == 0 and "counts" in got["bad"]["why"], got["bad"])
        s = 0
        for w in range(stage.MAX_Y_WORD + 1):
            if w <= stage.MAX_X_WORD:
                s = (s * 31 + (x_px(w) & 0xFFFFFFFF)) & (1 << 64) - 1
            s = (s * 31 + (y_px(w) & 0xFFFFFFFF)) & (1 << 64) - 1
            if w <= stage.MAX_G_WORD:
                s = (s * 31 + (g_px(w) & 0xFFFFFFFF)) & (1 << 64) - 1
        ok("every word of a row means the same place to the engine and the tools", str(s) == words, (s, words))


trees = sys.argv[1:] or [os.path.join(ROOT, "recomps", "hodfork", d) for d in ("HarmonyRecomp-bigplace", "HarmonyRecomp-sdk")]
tree = next((t for t in trees if os.path.isfile(os.path.join(t, "src", "hod", "wideplace", "wideplace.h"))), None)
engine(tree) if tree else print("skip the engine's reader: no OpenHoD source tree with src/hod/wideplace")

print("\n%s" % ("FAILED: %d" % len(FAILS) if FAILS else "all ok"))
sys.exit(1 if FAILS else 0)
