"""harmonyrecomp.toml under ReXGlue v0.14 names (our fork; OPENHOD_LAUNCHER_SPEC.md §3.2) and v0.8 names (the stock
builds): the game, user and update folders and the window line are read from either, v0.14 first; the window line is
written as [ui] fullscreen on a fork or a v0.14 file and stays top-level on a v0.8 file. Fake game folders only.
  .venv/Scripts/python.exe -I tools/hodlib/test_gamepaths_v014.py"""
import json
import os
import shutil
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import gamepaths as gp  # noqa: E402
from hodlib import hodmod  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def game(root, name, toml=None, fork=False):
    """A fake game folder: harmonyrecomp.exe, optionally its toml and the fork stamp. -> exe path."""
    d = os.path.join(root, name)
    exe = os.path.join(d, "harmonyrecomp.exe")
    write(exe, "not a real exe")
    if toml is not None:
        write(os.path.join(d, "harmonyrecomp.toml"), toml)
    if fork:
        write(os.path.join(d, "hodfork.json"), '{"mod_host_api": 2}')
    return exe


def test_lookup():
    L = gp.config_lookup
    check(L(tomllib.loads('[title]\ngame_root = "G"\n'), "game_data_root") == "G", "lookup: [title] game_root")
    check(L(tomllib.loads('"title.game_root" = "G"\n'), "game_data_root") == "G", "lookup: quoted flat v0.14 key")
    check(L(tomllib.loads('title.game_root = "G"\n'), "game_data_root") == "G", "lookup: dotted v0.14 key")
    check(L(tomllib.loads('game_data_root = "O"\n'), "game_data_root") == "O", "lookup: v0.8 flat key")
    check(L(tomllib.loads('game_data_root = "O"\n[title]\ngame_root = "G"\n'), "game_data_root") == "G",
          "lookup: v0.14 wins over v0.8")
    check(L(tomllib.loads('[app]\nuser_root = "U"\n'), "user_data_root") == "U", "lookup: [app] user_root")
    check(L(tomllib.loads('[title]\nupdate_root = "P"\n'), "update_data_root") == "P", "lookup: [title] update_root")
    check(L(tomllib.loads('[ui]\nfullscreen = false\n'), "fullscreen") is False, "lookup: [ui] fullscreen")
    check(L(tomllib.loads('[kernel]\nlicense_mask = 1\n'), "game_data_root") is None, "lookup: missing -> None")
    check(L(tomllib.loads('[title.game_root]\nx = 1\n'), "game_data_root") is None, "lookup: a table is no value")
    T = gp._config_lookup_text
    check(T('[title]\ngame_root = "G"\n', "game_data_root") == "G", "text: [title] game_root")
    check(T('"title.game_root" = "G"\n', "game_data_root") == "G", "text: quoted v0.14 key")
    check(T('game_data_root = "O"\n', "game_data_root") == "O", "text: v0.8 key")
    check(T('[foo]\ngame_root = "X"\n', "game_data_root") is None, "text: game_root in another table")
    check(T('[foo]\ngame_data_root = "X"\n', "game_data_root") is None, "text: v0.8 key inside a table")


def test_launch_values(root):
    exe = game(root, "v14", '[kernel]\nlicense_mask = 1\n\n[title]\ngame_root = "data"\n\n[app]\nuser_root = "C:/U"\n')
    d = os.path.dirname(exe)
    got = gp.launch_values(exe, "game_data_root")
    check([c["path"] for c in got] == [os.path.join(d, "data")], "launch_values: [title] game_root, relative")
    got = gp.launch_values(exe, "user_data_root")
    check([c["path"] for c in got] == [os.path.normpath("C:/U")], "launch_values: [app] user_root")
    exe8 = game(root, "v08", 'game_data_root = "gd"\n')
    got = gp.launch_values(exe8, "game_data_root")
    check([c["path"] for c in got] == [os.path.join(os.path.dirname(exe8), "gd")], "launch_values: v0.8 still works")
    exe_bad = game(root, "bad", '[title]\ngame_root = "data"\nnot toml at all\n')
    got = gp.launch_values(exe_bad, "game_data_root")
    check([c["path"] for c in got] == [os.path.join(os.path.dirname(exe_bad), "data")],
          "launch_values: invalid file, simple look finds [title] game_root")
    exe_s = game(root, "script")
    write(os.path.join(os.path.dirname(exe_s), "run.cmd"), 'harmonyrecomp.exe --title.game_root="D:\\Game Data"\n')
    got = gp.launch_values(exe_s, "game_data_root")
    check([c["path"] for c in got] == [os.path.normpath("D:\\Game Data")], "launch_values: --title.game_root in a script")
    write(os.path.join(os.path.dirname(exe_s), "run.cmd"), 'harmonyrecomp.exe --game_data_root="D:\\Old"\n')
    got = gp.launch_values(exe_s, "game_data_root")
    check([c["path"] for c in got] == [os.path.normpath("D:\\Old")], "launch_values: --game_data_root in a script")
    exe_b = game(root, "Games [XBLA]", "")
    write(os.path.join(os.path.dirname(exe_b), "run.cmd"), 'harmonyrecomp.exe --game_data_root="D:\\Old"\n')
    got = gp.launch_values(exe_b, "game_data_root")
    check([c["path"] for c in got] == [os.path.normpath("D:\\Old")], "launch_values: a script in a folder with square brackets")
    read, real = [], os.listdir
    os.listdir = lambda d=".": read.append(os.path.normcase(str(d))) or real(d)
    try:
        for _ in range(3):
            gp.launch_values(exe_b, "game_data_root")
        mine = [d for d in read if d.startswith(os.path.normcase(root))]   # (above it lies %TEMP%, which other programs change)
        check(not mine, "launch_values: folders that didn't change are not read again (%s)" % mine)
        write(os.path.join(os.path.dirname(exe_b), "a.bat"), 'harmonyrecomp.exe --game_data_root="D:\\New"\n')
        got = gp.launch_values(exe_b, "game_data_root")
        check([c["path"] for c in got] == [os.path.normpath("D:\\New"), os.path.normpath("D:\\Old")], "launch_values: a new script counts at once (%s)" % got)
        check(os.path.normcase(os.path.dirname(exe_b)) in read, "launch_values: its folder was read again")
    finally:
        os.listdir = real


def test_save_location(root):
    exe = game(root, "sl_install", '[harmony]\nsave_location = "install"\n', fork=True)
    d = os.path.dirname(exe)
    check(gp.save_location_root(exe) == [{"path": os.path.join(d, "user"), "why": "harmonyrecomp.toml save_location"}],
          "save_location: install = <exe>\\user")
    paths = [c["path"] for c in gp.content_candidates(exe)]
    check(os.path.join(d, "user") in paths, "save_location: a content candidate (valid folders sort first)")
    exe = game(root, "sl_rel", '[harmony]\nsave_location = "saves"\n', fork=True)
    check([c["path"] for c in gp.save_location_root(exe)] == [os.path.join(os.path.dirname(exe), "saves")],
          "save_location: relative folder")
    exe = game(root, "sl_doc", '[harmony]\nsave_location = "documents"\n', fork=True)
    check(gp.save_location_root(exe) == [], "save_location: documents = the default folders")
    exe = game(root, "sl_app", '[app]\nuser_root = "C:/Mine"\n\n[harmony]\nsave_location = "install"\n', fork=True)
    paths = [c["path"] for c in gp.content_candidates(exe)]
    check(paths.index(os.path.normpath("C:/Mine")) < paths.index(os.path.join(os.path.dirname(exe), "user")),
          "save_location: [app] user_root comes first")


def test_loader_choice(root):
    """The Mod Loader's game: an OpenHoD that never ran has no content folder yet and is taken all the same."""
    keep = os.environ.get("HOD_LOADER_DATA")
    os.environ["HOD_LOADER_DATA"] = os.path.join(root, "loader_choice")
    os.makedirs(os.environ["HOD_LOADER_DATA"])
    try:
        for name, fork, made, taken in (("lc_new", True, False, True), ("lc_ran", True, True, True), ("lc_other", False, False, False)):
            exe = game(root, name, fork=fork)
            content = os.path.join(root, name + "_content")
            if made:
                os.makedirs(content)
            with open(os.path.join(os.environ["HOD_LOADER_DATA"], "config.json"), "w", encoding="utf-8") as f:
                json.dump({"exe": exe, "content_root": content}, f)
            check(gp._loader_choice() == ({"exe": exe, "content_root": content} if taken else {}), "loader choice: %s" % name)
    finally:
        os.environ.pop("HOD_LOADER_DATA")
        if keep is not None:
            os.environ["HOD_LOADER_DATA"] = keep


def test_window(root):
    # The fork: a migrated file ([kernel] ...) gets [ui] fullscreen; a stale v0.8 line goes.
    exe = game(root, "fork", '# mine\r\nfullscreen = true\r\n\r\n[kernel]\r\nlicense_mask = 1\r\n', fork=True)
    p = gp.game_config_path(exe)
    check(gp.window_support(exe) and gp.remembers_window(exe), "fork: window supported and remembered")
    check(gp.window_mode(exe) == "fullscreen", "fork: v0.8 line read before migration")
    gp.set_window_mode(exe, "windowed")
    t = read(p)
    data = tomllib.loads(t)
    check(data.get("ui") == {"fullscreen": False} and "fullscreen" not in data, "fork: [ui] fullscreen = false, v0.8 line gone")
    check(data.get("kernel") == {"license_mask": 1} and "# mine" in t, "fork: other lines kept")
    check("\r\n" in t and "\n" not in t.replace("\r\n", ""), "fork: CRLF kept")
    check(gp.window_mode(exe) == "windowed", "fork: read back windowed")
    gp.set_window_mode(exe, "fullscreen")
    data = tomllib.loads(read(p))
    check(data.get("ui") == {"fullscreen": True}, "fork: [ui] line replaced, not doubled")
    gp.set_window_mode(exe, None)
    data = tomllib.loads(read(p))
    check("fullscreen" not in data.get("ui", {}) and gp.window_mode(exe) is None, "fork: None takes the line out")
    # The fork without a file: one made for the window, gone again with it.
    exe = game(root, "fork_new", fork=True)
    p = gp.game_config_path(exe)
    gp.set_window_mode(exe, "windowed")
    check(tomllib.loads(read(p)).get("ui") == {"fullscreen": False}, "fork: new file with [ui] fullscreen")
    gp.set_window_mode(exe, None)
    check(not os.path.exists(p), "fork: file made only for the window goes again")
    # An existing [ui] table with other settings: the line goes into it.
    exe = game(root, "fork_ui", '[ui]\nwindow_width = 1280\n\n[gpu]\nvsync = true\n', fork=True)
    gp.set_window_mode(exe, "fullscreen")
    data = tomllib.loads(read(gp.game_config_path(exe)))
    check(data["ui"] == {"fullscreen": True, "window_width": 1280} and data["gpu"] == {"vsync": True},
          "fork: into the existing [ui] table")
    # A flat "ui.fullscreen" line is replaced, not doubled.
    exe = game(root, "fork_flat", '"ui.fullscreen" = true\n', fork=True)
    gp.set_window_mode(exe, "windowed")
    data = tomllib.loads(read(gp.game_config_path(exe)))
    check(data.get("ui") == {"fullscreen": False} and "ui.fullscreen" not in data, "fork: flat ui.fullscreen replaced")
    # A stock v0.8 build: the top-level line, as before.
    exe = game(root, "stock", '# x\nlicense_mask = 1\n\n[netplay]\nenabled = false\n')
    gp.set_window_mode(exe, "windowed")
    data = tomllib.loads(read(gp.game_config_path(exe)))
    check(data.get("fullscreen") is False and "ui" not in data, "stock: top-level fullscreen")
    check(gp.window_mode(exe) == "windowed", "stock: read back")
    # No stamp, but a v0.14 layout ([ui] table): v0.14 names.
    exe = game(root, "v14_nostamp", '[ui]\nfullscreen = true\n')
    gp.set_window_mode(exe, "windowed")
    data = tomllib.loads(read(gp.game_config_path(exe)))
    check(data == {"ui": {"fullscreen": False}}, "v0.14 layout without stamp: [ui] fullscreen")
    # A layout that can't take [ui] (dotted ui.x keys at top level define the table already): refused, unchanged.
    before = 'ui.window_width = 1280\n'
    exe = game(root, "fork_dotted", before, fork=True)
    try:
        gp.set_window_mode(exe, "windowed")
        ok = False
    except OSError:
        ok = True
    check(ok and read(gp.game_config_path(exe)) == before, "fork: unsafe layout refused, file unchanged")


def test_family(root):
    exe = game(root, "fam_fork", fork=True)
    check(gp.build_family(exe) == "harmonyrecomp", "family: a fork without the dlc marker is harmonyrecomp")
    exe = game(root, "fam_plain")
    check(gp.build_family(exe) is None, "family: an exe without markers or stamp is unknown")
    write(os.path.join(root, "fam_w", "harmonyrecomp.exe"), "x [dlc] dlc_packages.txt missing next to the exe x")
    check(gp.build_family(os.path.join(root, "fam_w", "harmonyrecomp.exe")) == "harmonyrecomp", "family: stock marker kept")


def test_hodmod(root):
    exe = game(root, "hm", '[title]\ngame_root = "gamedata"\n')
    gd = os.path.join(os.path.dirname(exe), "gamedata")
    write(os.path.join(gd, "default.xex"), "x")
    check(os.path.normcase(hodmod.exe_game_data(exe) or "") == os.path.normcase(gd), "hodmod: [title] game_root")


def main():
    root = tempfile.mkdtemp(prefix="gp_v014_")
    try:
        test_lookup()
        test_launch_values(root)
        test_save_location(root)
        test_loader_choice(root)
        test_window(root)
        test_family(root)
        test_hodmod(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
