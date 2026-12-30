"""Offline test: the Mod Loader's Linux half (OPENHOD_LAUNCHER_SPEC.md 2.4, T-recomp-fork-launcher-platforms), run on
Windows with a stand-in: os.name and sys.platform say Linux, and winreg, msvcrt, WinDLL and windll are gone, so any
Windows call left on the way raises. Paths stay Windows' own and no process is started. On a real Linux it runs as it is, without the
stand-in (then /proc, permissions and the sockets are the system's).

  py -3 -I tools/modloader/test_linux_start.py"""
import asyncio  # noqa: F401  (these look at the system once, as they are imported: before the stand-in)
import ctypes
import ctypes.wintypes  # noqa: F401
import http.server  # noqa: F401
import json
import multiprocessing  # noqa: F401
import os
import pathlib  # noqa: F401
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.request  # noqa: F401
import webbrowser  # noqa: F401
import zipfile  # noqa: F401

import numpy  # noqa: F401
import PIL.Image  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
FAILS = []


def check(cond, what, got=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or got == "" else "  got: %r" % (got,)))
    if not cond:
        FAILS.append(what)


# ---- the stand-in
WINDLL, REAL_NAME = getattr(ctypes, "WinDLL", None), os.name
LOCKED = []
if REAL_NAME == "nt":
    import _winapi  # noqa: F401
    os.name, sys.platform = "posix", "linux"
    os.geteuid = lambda: 0
    del ctypes.WinDLL, ctypes.windll
    sys.modules["winreg"] = sys.modules["msvcrt"] = None   # (an import of either raises ImportError)
    sys.modules["fcntl"] = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_UN=8, flock=lambda fd, how: LOCKED.append(how))
    import platform
    platform.machine = lambda: "x86_64"

from hodlib import buildtarget, enemyproxy, gamepaths, openhodapi as oa  # noqa: E402
from modloader import forkinstall, forkonline, gamesettings, instances, modloader as ml, steamapi  # noqa: E402

WORK = tempfile.mkdtemp(prefix="hodlnx")
real_unix = oa.unix_socket


def unix_socket(path, listen=False):
    if REAL_NAME != "nt":
        return real_unix(path, listen)
    ctypes.WinDLL = WINDLL   # (this Python has no AF_UNIX: the sockets are Windows' own, made through ctypes)
    try:
        return real_unix(path, listen)
    finally:
        del ctypes.WinDLL


def accept(listener):
    if REAL_NAME != "nt":
        return listener.accept()[0]
    ws = WINDLL("ws2_32")
    ws.accept.restype = ctypes.c_size_t
    return socket.socket(1, socket.SOCK_STREAM, 0, fileno=ws.accept(ctypes.c_size_t(listener.fileno()), None, None))


oa.unix_socket = unix_socket
MODE = [0o40700]
if REAL_NAME == "nt":   # (Windows folders have no owner and mode: what openhodapi asks of the socket's folder)
    oa.os = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os)})
    oa.os.lstat = lambda p: (os.stat(p), types.SimpleNamespace(st_uid=0, st_mode=MODE[0]))[1]


def wait(fn, s=5.0):
    end = time.time() + s
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.02)
    return False


def build(folder, pid, program):
    os.makedirs(folder)
    with open(os.path.join(folder, program), "wb") as f:
        f.write(b"\x7fELF" + folder.encode())
    with open(os.path.join(folder, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump({"openhod": 1, "version": "0.7.0", "platform": pid, "exe_sha256": folder}, f)
    return folder


def test_install_and_command():
    check(buildtarget.host() == "linux-x64" and buildtarget.exe_name() == "OpenHoD", "this PC is linux-x64")
    check(buildtarget.is_program("/g/OpenHoD") and not buildtarget.is_program("/g/OPENHOD")
          and not buildtarget.is_program("/g/OpenHoD.exe"), "the game program's name, with its case")
    b = build(os.path.join(WORK, "b"), "linux-x64", "OpenHoD")
    data = os.path.join(WORK, "data")
    os.makedirs(os.path.join(data, "data", "stage"))
    r = forkinstall.install(b, os.path.join(WORK, "game"), data)
    exe = r["exe"]
    check(os.path.basename(exe) == "OpenHoD" and os.path.isfile(exe), "a linux-x64 build installs", r)
    check(not os.path.exists(os.path.join(WORK, "game", "steam_api64.dll"))
          and os.path.isfile(os.path.join(WORK, "game", "steam_appid.txt")), "Steam's app id in it, no Windows Steam library")
    so = os.path.join(WORK, "libsteam_api.so")
    with open(so, "wb") as f:
        f.write(b"\x7fELF valve")
    note = forkinstall.ship_steam(os.path.join(WORK, "game"), so)
    check("libsteam_api.so" in note and "placed" in note and os.path.isfile(os.path.join(WORK, "game", "libsteam_api.so")),
          "Valve's libsteam_api.so goes beside the game", note)
    note = forkinstall.ship_steam(os.path.join(WORK, "game"), os.path.join(WORK, "none.so"))
    check("kept" in note or "placed" in note, "none here: the copy's own stays", note)
    w = build(os.path.join(WORK, "w"), "windows-x64", "OpenHoD.exe")
    try:
        forkinstall.install(w, os.path.join(WORK, "game2"), data)
        check(False, "a Windows build is refused")
    except forkinstall.InstallError as e:
        check("Windows" in str(e) and "Linux" in str(e), "a Windows build is refused, with both names", str(e))
    from hodlib import openhodplace
    check(openhodplace.chosen(exe) == exe and openhodplace.chosen(os.path.dirname(exe)) == exe, "Settings takes it, and its folder")
    for bad, word in ((w, "Windows"), (b, "no game files")):
        try:
            openhodplace.chosen(bad)
            check(False, "the first window refuses " + os.path.basename(bad))
        except openhodplace.PlaceError as e:
            check(word in str(e), "the first window refuses %s and says why" % os.path.basename(bad), str(e))
    from hodlib import hodmod
    i = hodmod.identify(exe)
    check(i["family"] is None and i["build"] is None and len(i["sha256"]) == 64,
          "game mods can be checked against it (as OpenHoD's Windows program: no family, no build)", i)
    b2 = build(os.path.join(WORK, "b2"), "linux-x64", "OpenHoD")
    forkinstall.apply_update(exe, b2)
    check(open(exe, "rb").read().endswith(b2.encode()), "an update puts the new program in")
    assets = os.path.join(WORK, "game", "assets")
    cmd = gamepaths.launch_command({"exe": exe, "game_data": assets, "content_root": "C"})
    check(cmd == [exe, "--title.game_root=" + assets, "--title.update_root=" + assets],
          "the start's command line is Windows' own (3.1)", cmd)
    folder = os.path.join(WORK, "i2")
    check(instances.start_cmd(cmd, folder)[3:5] == ["--app.user_root=" + os.path.join(folder, "user"),
                                                    "--app.config_file=" + os.path.join(folder, "OpenHoD.toml")],
          "instance 2 has its own folder and settings file")
    env = {}
    instances.launcher_env(env)
    check(env.get("HOD_LAUNCHER") == "1" and env.get("HOD_LAUNCH_ID"), "the launcher's variables", env)
    gamesettings.write(exe, {"harmony.save_location": "documents"})
    for xdg, want in (("X", "X"), ("", os.path.join(os.path.expanduser("~"), ".local", "share"))):
        os.environ["XDG_DATA_HOME"] = xdg
        check(gamesettings.effective_save_folder(exe) == os.path.join(want, "OpenHoD Saves")
              == gamepaths.default_content_roots()[0], "the save folder with XDG_DATA_HOME=%r" % xdg)
    os.environ.pop("XDG_DATA_HOME")


def test_modules_and_helpers():
    """The names of module libraries and helper programs, and which system a start's modules and scripts are made for."""
    from hodlib import aotcache, charmodules, enemyclone, enemymodule, luacheck, moduleclone, modulelib, moduletarget, playermodule
    check(moduletarget.HOST == modulelib.HOST == "linux-x64" and moduletarget.tag("hodfork", "linux-x64") == "hodfork"
          and moduletarget.tag("hodfork", "android-arm64") == "hodfork-android-arm64", "modules are built for this PC")
    gp, pe, lib = enemyproxy.module_paths("DLL_Ab123")
    check((gp, pe, lib) == ("dll/enemy/dll_ab123.dll", "dll_ab123.dll", "libharmonyrecomp_DLL_Ab123.so"), "a clone's library name", lib)
    sc = playermodule.seat_constants(12)
    check(sc["library"] == "libharmonyrecomp_dlltest12.so"
          and sc["modules_line"].endswith("|modules/libharmonyrecomp_dlltest12.so"), "a seat's library and its line", sc["modules_line"])
    line = charmodules.modules_line("data/player/dllhsimon.dll", charmodules.ANY)
    check(line.endswith("|modules/libharmonyrecomp_dllhsimon.so|any"),
          "a player image's line", line)
    check(moduleclone.modules_line("DLL_PWorm").endswith("|modules/libharmonyrecomp_DLL_PWorm.so"), "a kit module's line")
    for p in ("dojutsu",):
        check("Linux" in enemymodule.available(p) and enemymodule.profile(p)["missing"], "%s has no Linux build: said, no error" % p)
    if "hodfork" in enemymodule.PROFILES:
        p = enemymodule.profile("hodfork")
        check(p["runtime_dll"] == "librexkernel.so" and p["build_dir"].endswith("linux-amd64-release")
              and os.path.basename(p["codegen"]) == "rexglue", "OpenHoD's modules come from the Linux build tree", p["codegen"])
    check(aotcache.host_target() == "x86_64-linux", "scripts are compiled for Linux")
    root = os.path.join(WORK, "tools_root")
    for rel in ("wamr/hodwasmprep", "wamr/wamrc", "luacheck/hodluac"):
        p = os.path.join(root, "tools", "bin", *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").close()
    t = aotcache.find_tools(root)
    check(t and os.path.basename(t[1][0]) == "wamrc" and os.path.basename(luacheck.exe(root) or "") == "hodluac"
          and os.path.basename(enemyclone.HODXEX) == "hodxex", "the helper programs without .exe are found", t)


def test_windows_only_parts():
    check(instances.audio_devices() == [] and steamapi.client_status() == {"running": False, "signed_in": False}, "no device list, nothing about Steam")
    for mode in ("steam-host", "steam-join"):
        check(forkonline.choice({"mode": mode, "join": "1" * 17})["mode"] == mode, mode + " is offered")
    was, sys.platform = sys.platform, "darwin"
    try:
        forkonline.choice({"mode": "steam-host"})
        check(False, "Steam is refused on a Mac")
    except forkonline.ChoiceError as e:
        check("direct code" in str(e), "Steam is refused on a Mac, with what works")
    finally:
        sys.platform = was
    check(forkonline.choice({"mode": "ip-host", "name": "A"})["mode"] == "ip-host", "direct IP is offered")
    LOCKED.clear()
    old, ml.DATA = ml.DATA, WORK
    try:
        lock = next(v for v in vars(ml).values() if hasattr(v, "_depth") and hasattr(v, "__enter__"))
        with lock:
            pass
        check(LOCKED[:1] == [6] or REAL_NAME != "nt", "the Mod Loader's lock is flock's", LOCKED)
    finally:
        ml.DATA = old
    ran = []
    real, subprocess.Popen = subprocess.Popen, lambda cmd, **k: ran.append(cmd)
    try:
        ml.open_folder(WORK)
    finally:
        subprocess.Popen = real
    check(ran == [["xdg-open", os.path.abspath(WORK)]], "a folder opens with xdg-open", ran)


def serve(listener, launch_id, got):
    """The game's end of the link: the first line must be this start's hello, else it closes (F7)."""
    s = accept(listener)
    f = s.makefile("rwb")
    line = json.loads(f.readline())
    got.append(line)
    if line != {"hello": launch_id}:
        f.close()
        s.close()
        return
    f.write(json.dumps({"online": {"mode": "ip-host", "join": "j"}}).encode() + b"\n")
    f.flush()
    got.append(json.loads(f.readline()))
    f.close()
    s.close()


def test_link():
    os.environ["XDG_RUNTIME_DIR"] = WORK
    os.makedirs(os.path.join(WORK, "openhod"), 0o700)   # (as the game makes it)
    path = os.path.join(WORK, "openhod", "hodfork-1.sock")
    check(oa.address("hodfork", 1) == ("socket", path), "the link's address", oa.address("hodfork", 1))
    alive, got = [True], []
    c = forkonline.PipeClient(1, "id1", lambda: alive[0]).start()   # (the game isn't up yet: it retries)
    time.sleep(0.2)
    listener = unix_socket(path, listen=True)
    threading.Thread(target=serve, args=(listener, "id1", got), daemon=True).start()
    check(wait(lambda: c.view()["online"].get("join") == "j"), "hello taken, the online state arrives", c.view())
    check(c.send({"leave": True}) and wait(lambda: len(got) == 2) and got[1] == {"leave": True}, "a message goes back", got)
    alive[0] = False
    check(wait(lambda: c.view()["ended"]), "the link ends with the game")
    alive[0], bad = True, []
    threading.Thread(target=serve, args=(listener, "other", bad), daemon=True).start()
    c = forkonline.PipeClient(1, "id1", lambda: alive[0]).start()
    check(wait(lambda: bad) and wait(lambda: not c.view()["connected"]) and not c.view()["online"],
          "a refused hello: no link", c.view())
    alive[0] = False
    wait(lambda: c.view()["ended"])
    alive[0], MODE[0] = True, 0o40755
    os.chmod(os.path.join(WORK, "openhod"), 0o755)
    c = forkonline.PipeClient(1, "id1", lambda: alive[0]).start()
    check(wait(lambda: "not this user's alone" in c.view()["error"]),
          "a socket folder others can use: nothing is sent, the reason is shown", c.view())
    alive[0], MODE[0] = False, 0o40700
    listener.close()


def test_tokens():
    seen = {}

    def start(cmd, env=None, **kw):
        fd = int(env[oa.TOKEN_ENV])
        seen.update(fds=kw.get("pass_fds"), fd=fd, dup=os.dup(fd))
        return "proc"
    proc, tokens = oa.start_with_tokens(["g"], env={"HOD_LAUNCH_ID": "x"}, start=start)
    with open(seen["dup"], "rb") as f:
        sent = json.loads(f.read())
    check(proc == "proc" and seen["fds"] == (seen["fd"],) and sent == tokens, "the API tokens go through an inherited pipe", seen)


class Game:
    """A started game that keeps running."""
    pid = 4242

    def poll(self):
        return None

    def wait(self):
        time.sleep(3600)


def test_whole_start():
    """Play and Start Instance 2 through the Mod Loader's own start, no part of it replaced but the process."""
    from hodlib import procs
    from modloader import hodmods
    broke = []
    threading.excepthook = lambda a: broke.append("%s: %s" % (a.exc_type.__name__, a.exc_value))
    game = os.path.join(WORK, "whole")
    exe = os.path.join(build(game, "linux-x64", "OpenHoD"), "OpenHoD")
    with open(os.path.join(game, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump({"openhod": 1, "version": "0.7.0", "platform": "linux-x64", "mod_host_api": 1, "game_api": [1, 31],
                   "features": ["direct-play"]}, f)
    for d in ("stage", "sound"):
        os.makedirs(os.path.join(game, "assets", "data", d))
    gamesettings.write(exe, {"harmony.save_location": "documents"})   # ("$XDG_DATA_HOME/OpenHoD Saves" here)
    os.environ["XDG_DATA_HOME"] = os.path.join(WORK, "share")
    content = os.path.join(WORK, "share", "OpenHoD Saves")
    os.makedirs(os.path.join(content, "0000000000000000", gamepaths.TITLE_ID, "00000002"))
    os.makedirs(os.path.join(WORK, "mods"))
    ml.DATA = os.path.join(WORK, "loader_data")
    cfg = {"exe": exe, "content_root": content}
    ml._store("config.json", cfg)
    ml.HODMODS = hodmods.Mods(os.path.join(WORK, "mods"), ml.DATA, ml._load, ml._store, ml.game_data_dir,
                              lambda c: ml.marketplace(c), lambda c: ml.save_folders(c))
    ran, real = [], procs.start_detached

    def start(cmd, cwd=None, env=None, **kw):
        ran.append((cmd, cwd, env, kw))
        if oa.TOKEN_ENV in env:
            os.dup(int(env[oa.TOKEN_ENV]))   # (the game's own end of the token pipe)
        return Game()
    procs.start_detached = start
    running = ml.game_running
    links, subprocess.run = [], lambda cmd, **kw: broke.append("ran %r" % (cmd,))   # (no cmd.exe on Linux)
    if REAL_NAME == "nt":   # (a symbolic link needs a right on Windows that this test doesn't ask for)
        os.symlink = lambda src, dst, target_is_directory=False: links.append((src, dst))
    try:
        r = ml.launch_game()
        check(len(ran) == 1 and r.get("state") == "starting", "Play starts the game", r)
        cmd, cwd, env, kw = ran[0]
        log = os.path.join(ml.DATA, "game_logs", "1")
        check(cmd == [exe, "--title.game_root=" + os.path.join(game, "assets"), "--title.update_root=" + os.path.join(game, "assets"),
                      "--app.log_root=" + log, "--log.file_name=" + os.path.join(log, "OpenHoD.log")] and cwd == game,
              "its whole command line and folder", (cmd, cwd))
        check(env["HOD_LAUNCHER"] == "1" and env["HOD_LAUNCH_ID"] and kw.get("pass_fds") == (int(env[oa.TOKEN_ENV]),),
              "launcher variables, launch id, token pipe", kw)
        ml.game_running = lambda: True
        ml.launch_instance(2)
        cmd2, _, env2, _ = ran[1]
        own = os.path.join(ml.DATA, "instances", "2")
        check(cmd2[0] == exe and "--app.user_root=" + os.path.join(own, "user") in cmd2
              and "--app.config_file=" + os.path.join(own, "OpenHoD.toml") in cmd2, "instance 2: its own folders", cmd2)
        shared = os.path.join(content, "0000000000000000")
        link = os.path.join(own, "user", "0000000000000000")
        check(links == [(shared, link)] or os.path.realpath(link) == os.path.realpath(shared), "its link to the DLC", links)
        procs.processes = lambda: [(1, "openhod")]
        from hodlib import modstores
        check(modstores.game_running(), "a running game is seen before saves are copied")
        check(env2["HOD_INSTANCE"] == "2" and env2["HOD_LAUNCH_ID"] != env["HOD_LAUNCH_ID"], "and its own launch id")
        time.sleep(3)   # (the watchers' first look at the game)
        check(not broke, "no watcher broke", broke)
    finally:
        procs.start_detached, ml.game_running = real, running


try:
    test_install_and_command()
    test_modules_and_helpers()
    test_windows_only_parts()
    test_link()
    test_tokens()
    test_whole_start()
finally:
    shutil.rmtree(WORK, ignore_errors=True)
print("test_linux_start: %s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
sys.stdout.flush()
os._exit(1 if FAILS else 0)   # (daemon threads and the stand-in: no interpreter clean-up)
