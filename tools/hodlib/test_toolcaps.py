"""Game-build caps (hodlib/toolcaps.py): the Wrex numbers stay, an OpenHoD build gets higher ones.
  py -3 -I tools/hodlib/test_toolcaps.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import enemyproxy, toolcaps  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


# ---- one target game for every tool (T-tools-nolimit-target)
from hodlib import customenemies, gamepaths, library, music, musicpack, tilemap  # noqa: E402
real_host, real_feature, real_paths = enemyproxy.fork_host, enemyproxy.fork_has_feature, dict(library.PATHS)
try:
    library.PATHS["exe"] = "wrex.exe"
    enemyproxy.fork_host = lambda exe: exe == "fork.exe"
    enemyproxy.fork_has_feature = lambda exe, name: exe == "fork.exe" and name not in (toolcaps.TABLES_FEATURE, "wide-placements", toolcaps.ANY_FEATURE)
    ok("the target is the editor's game (library.PATHS)", toolcaps.tool_exe() == "wrex.exe" and not toolcaps.is_openhod())
    ok("the older game: 32 stages, the mod's sound sizes", toolcaps.max_stages() == 32 and music.max_track() == music.music_room(music.heap_sizes()[-1]))
    ok("its name is not OpenHoD", "OpenHoD" != toolcaps.game_name() and toolcaps.game_name() in music.heap_note(250 << 20))
    toolcaps.follow(lambda: "fork.exe")
    ok("the Mod Loader's server names its own game, and every rule follows it", toolcaps.is_openhod() and tilemap.openhod_target()
       and customenemies.target_is_openhod() and toolcaps.limits() == toolcaps.FORK and toolcaps.max_stages() == 99 and toolcaps.game_name() == "OpenHoD")
    ok("OpenHoD: a 200 MB track needs no game mod, one past 256 MiB is refused by name", music.heap_note(200 << 20) == "" and
       "more than OpenHoD can hold" in music.heap_note(300 << 20) and music.max_track() == enemyproxy.GROW_BANK_MAX)
    ok("OpenHoD: a pack with a track past the mod's sizes is taken and marked -1", musicpack._need_or_refuse([{"title": "T", "bytes": 250 << 20}]) == -1)
    toolcaps.follow(lambda: 1 / 0)
    ok("a damaged Mod Loader setting: the editor's game", toolcaps.tool_exe() == "wrex.exe")
    toolcaps.follow(None)
    try:
        musicpack._need_or_refuse([{"title": "T", "bytes": 250 << 20}]); why = ""
    except musicpack.MusicPackError as e:
        why = str(e)
    ok("the older game refuses that pack", "more than" in why, why)
finally:
    toolcaps.follow(None)
    enemyproxy.fork_host, enemyproxy.fork_has_feature = real_host, real_feature
    library.PATHS.clear(); library.PATHS.update(real_paths)
import json, tempfile  # noqa: E401,E402
real_root, real_ov, real_valid = gamepaths.ROOT, gamepaths._override, gamepaths.valid_game_data
with tempfile.TemporaryDirectory() as tmp:
    try:
        gamepaths.ROOT = tmp
        gamepaths.valid_game_data = lambda p: False
        chosen, other = os.path.join(tmp, "chosen.exe"), os.path.join(tmp, "other.exe")
        for f in (chosen, other):
            open(f, "wb").close()
        with open(os.path.join(tmp, "openhod.json"), "w") as f:
            f.write("{}")
        os.makedirs(os.path.join(tmp, "tools", "modloader", "loader_data"))
        with open(os.path.join(tmp, "tools", "modloader", "loader_data", "config.json"), "w") as f:
            json.dump({"exe": chosen, "content_root": tmp}, f)
        gamepaths._override = lambda: {}
        ok("no paths.json: the editor follows the Mod Loader's choice", gamepaths.detect()["exe"] == chosen and gamepaths.detect()["content_root"] == tmp)
        gamepaths._override = lambda: {"exe": other}
        ok("paths.json wins", gamepaths.detect()["exe"] == other)
    finally:
        gamepaths.ROOT, gamepaths._override, gamepaths.valid_game_data = real_root, real_ov, real_valid

# (a library track's size note is made when the track is read, for the target game: it is not kept from the import)
grow = music.grow_room
try:
    music.grow_room = lambda: 0
    old = music.heap_note(30_000_000)
    ok("older game: a 30 MB track needs the mod, whatever its file says", music.track_warning("", 30_000_000) == old != "")
    ok("older game: a note saved at the import is not said twice", music.track_warning(old + " Also: no preview", 30_000_000) == old + " Also: no preview")
    music.grow_room = lambda: 256 << 20
    ok("OpenHoD: the saved note goes, the rest stays", music.track_warning(old, 30_000_000) == "" and
       music.track_warning(old + " Also: no preview", 30_000_000) == "no preview" and music.track_warning("clipped", 5) == "clipped")
    for big in (45_000_000, 190_000_000, 400_000_000):
        music.grow_room = lambda: 0
        note = music.heap_note(big, "BGM_U_X")
        music.grow_room = lambda: 1 << 30
        ok("OpenHoD: the older game's note for %d bytes is known again" % big, note and music.track_warning(note, big) == "", note)
finally:
    music.grow_room = grow

toolcaps.tool_exe = lambda: None   # (this PC's own game does not matter here)
ok("no exe: Wrex numbers", toolcaps.limits(None) == toolcaps.WREX and (
    toolcaps.WREX["music_zones"], toolcaps.WREX["patrol_links"], toolcaps.WREX["stage_shapes"], toolcaps.WREX["cell_shapes"]) == (64, 512, 255, 0))
ok("a missing exe: Wrex", toolcaps.limits("C:/does/not/exist.exe") == toolcaps.WREX)
real = enemyproxy.fork_host
try:
    enemyproxy.fork_host = lambda exe: exe == "fork.exe"
    ok("a fork host: the fork caps", toolcaps.limits("fork.exe") == toolcaps.FORK)
    ok("another exe: Wrex", toolcaps.limits("wrex.exe") == toolcaps.WREX)
    ok("the fork lifts every cap that mirrors a proxy table",
       toolcaps.FORK["music_zones"] > toolcaps.WREX["music_zones"] and toolcaps.FORK["chest_pools"] > toolcaps.WREX["chest_pools"])
    ok("the fork's patrol caps stay inside its source tables (1024 paths, 4096 rows) and its pictures in two digits",
       toolcaps.FORK["patrol_paths"] <= 1024 and toolcaps.FORK["patrol_links"] <= 4096 and toolcaps.FORK["own_wall_pictures"] <= 100)
    ok("every Wrex key has a fork value", set(toolcaps.WREX) == set(toolcaps.FORK))
    from hodlib import kinds
    ok("stage shapes: the proxy's u8 slot, OpenHoD's kind-file cap",
       toolcaps.WREX["stage_shapes"] == kinds.MAX_STAGE_SHAPES and toolcaps.FORK["stage_shapes"] == kinds.MAX_STAGE_SHAPES_OPENHOD)
    feats, enemyproxy.fork_features = enemyproxy.fork_features, lambda exe: {"level-tables"} if exe == "fork.exe" else set()
    free = toolcaps.limits("fork.exe")
    ok("a build with level-tables: no count, the 16-bit numbers", free == dict(toolcaps.FORK, **toolcaps.TABLES) and
       free["boss_rows"] is None and free["gate_id"] == 65535 and free["stage_shapes"] == kinds.MAX_STAGE_SHAPES_TABLES)
    enemyproxy.fork_features = lambda exe: {"wide-placements"} if exe == "fork.exe" else set()
    big = toolcaps.limits("fork.exe")
    from hodlib import stage, tilemap
    ok("a build with wide-placements: 4095 cells a side, 2048 x 2048 in all; 512 x 512 without it",
       big == dict(toolcaps.FORK, **toolcaps.WIDE) and (big["level_side"], big["level_cells"]) == (tilemap.MAX_CELLS, 4194304) and
       (toolcaps.FORK["level_side"], toolcaps.WREX["level_side"], toolcaps.FORK["level_cells"]) == (stage.WIDE_OVER, 512, 262144))
    ok("every tables key is a cap", set(toolcaps.TABLES) <= set(toolcaps.FORK))
    ok("over(): None is no cap", not toolcaps.over(10 ** 9, None) and toolcaps.over(3, 2) and not toolcaps.over(2, 2))
    enemyproxy.fork_features = feats
    toolcaps.tool_exe = lambda: "fork.exe"
    ok("no exe given: the tools' own game (tool_exe)", toolcaps.limits() == toolcaps.FORK)
    ok("limit() reads one", toolcaps.limit("music_zones", "fork.exe") == toolcaps.FORK["music_zones"])
    got = toolcaps.limits("fork.exe"); got["music_zones"] = 1
    ok("limits() hands out a copy", toolcaps.FORK["music_zones"] != 1)
    # (the editor builds for tool_exe, the Mod Loader installs into its own game: another one with other rules is refused)
    ok("other_game: the same rules, or a game not known, is let through", toolcaps.other_game("fork.exe") is None and
       toolcaps.other_game(None) is None and toolcaps.other_game("") is None)
    why = toolcaps.other_game("wrex.exe") or ""
    ok("other_game: a switch to the older game is named, both games in it", "OpenHoD (fork.exe)" in why and "wrex.exe" in why and
       "not OpenHoD" in why, why)
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "editor"))
    import server
    from types import SimpleNamespace
    here = {"content_root": "x", "exe": "wrex.exe"}
    stub = SimpleNamespace(_need_game_closed=lambda: None, config=lambda: here, marketplace=lambda c: server.library.CONTENT)
    try:
        server._install_in(stub, {"id": ""}, "x")
        got = "let through"
    except ValueError as e:
        got = str(e)
    ok("the editor's Install refuses a level built for another game than the Mod Loader's", "wrex.exe" in got and "fork.exe" in got, got)
    here["exe"] = "fork.exe"
    try:
        server._install_in(stub, {"id": ""}, "x")
        got = "let through"
    except ValueError as e:
        got = str(e)
    ok("and goes on with the same game", got == "save the level first", got)
    toolcaps.tool_exe = lambda: "wrex.exe"
    ok("other_game: and the other way round", "OpenHoD (fork.exe)" in (toolcaps.other_game("fork.exe") or ""))
    toolcaps.tool_exe = lambda: "fork.exe"
    feats, enemyproxy.fork_features = enemyproxy.fork_features, lambda exe: {"chapters-99"} if exe == "fork.exe" else set()
    enemyproxy.fork_host = lambda exe: exe in ("fork.exe", "older.exe")
    ok("other_game: two OpenHoD builds with other features", toolcaps.other_game("older.exe") is not None)
    enemyproxy.fork_features = feats
    enemyproxy.fork_host = lambda exe: 1 / 0
    ok("a failing check: Wrex", toolcaps.limits("fork.exe") == toolcaps.WREX)
finally:
    enemyproxy.fork_host = real
bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
