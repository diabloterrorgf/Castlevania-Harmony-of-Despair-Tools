"""Linux only: the Mod Loader starts a program and talks to it as it does with OpenHoD (OPENHOD_LAUNCHER_SPEC.md 3.1, 3.3).
The program is a stand-in for the game with the fork's own control channel in it (src/online/game/pipe.cpp and
src/hod/platform/localstream.cpp), compiled here with clang++. No game is started.

  python3 -I tools/modloader/test_linux_start_game.py [FORK_CHECKOUT]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
if not sys.platform.startswith("linux"):
    sys.exit("this runs on Linux only (test_linux_start.py runs everywhere)")
from hodlib import gamepaths, openhodapi as oa, procs  # noqa: E402
from modloader import forkinstall, gamesettings, hodmods, modloader as ml  # noqa: E402

FORK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(TOOLS), "recomps", "hodfork", "HarmonyRecomp-sdk")
GAME = r"""
#include <cstdio>
#include <cstdlib>
#include <string>
#include <unistd.h>
#include "online/game/pipe.h"
namespace p = online::game::pipe;
static std::string env(const char* n) { const char* v = getenv(n); return v ? v : ""; }
int main(int argc, char** argv) {
  std::string out = "{\"args\": [", tokens;
  for (int i = 0; i < argc; i++) out += (i ? ", " : "") + p::Quote(argv[i]);
  char buf[4096];
  if (const std::string fd = env("HOD_API_TOKEN_PIPE"); !fd.empty())
    for (ssize_t n; (n = read(atoi(fd.c_str()), buf, sizeof buf)) > 0;) tokens.append(buf, n);
  char cwd[4096];
  out += "], \"cwd\": " + p::Quote(getcwd(cwd, sizeof cwd)) + ", \"tokens\": " + p::Quote(tokens) + ", \"launcher\": " +
         p::Quote(env("HOD_LAUNCHER")) + ", \"id\": " + p::Quote(env("HOD_LAUNCH_ID")) + ", \"session\": " +
         (getsid(0) == getpid() ? "true" : "false") + "}";
  const std::string to = std::string(argv[0]) + ".started";
  if (FILE* f = fopen((to + ".tmp").c_str(), "wb")) { fputs(out.c_str(), f); fclose(f); rename((to + ".tmp").c_str(), to.c_str()); }
  p::Config c;
  c.address = hod::platform::local::AddressOf("hodfork", 1);
  c.launch_id = env("HOD_LAUNCH_ID");
  c.state = [] { return std::string("{\"online\": {\"mode\": \"ip-host\", \"join\": \"1.2.3.4:47661#KEY\"}}"); };
  bool left = false;
  c.on_leave = [&] { left = true; };
  std::string error;
  if (!p::Start(c, &error)) { fprintf(stderr, "%s\n", error.c_str()); return 3; }
  for (int i = 0; i < 1200 && !left; i++) usleep(50000);
  p::Stop();
  return left ? 0 : 4;
}
"""
FAILS = []


def check(cond, what, got=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else "  got: %r" % (got,)))
    if not cond:
        FAILS.append(what)


def wait(fn, s=10.0):
    end = time.time() + s
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.05)
    return False


def main(tmp):
    src = os.path.join(FORK, "src")
    build = os.path.join(tmp, "a build")
    os.makedirs(build)
    with open(os.path.join(tmp, "game.cpp"), "w") as f:
        f.write(GAME)
    exe = os.path.join(build, "harmonyrecomp")
    subprocess.run(["clang++", "-std=c++23", "-O1", "-I" + src, "-I" + os.path.join(src, "hod"), os.path.join(tmp, "game.cpp"),
                    os.path.join(src, "online", "game", "pipe.cpp"), os.path.join(src, "hod", "platform", "localstream.cpp"),
                    "-lpthread", "-o", exe], check=True)
    os.chmod(exe, 0o644)   # (as out of a zip)
    with open(os.path.join(build, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump({"openhod": 1, "version": "0.7.0", "platform": "linux-x64", "mod_host_api": 1, "game_api": [1, 31],
                   "features": ["direct-play"]}, f)
    data = os.path.join(tmp, "data")
    for d in ("stage", "sound"):
        os.makedirs(os.path.join(data, "data", d))
    os.environ["XDG_DATA_HOME"] = os.path.join(tmp, "share")
    os.environ["XDG_RUNTIME_DIR"] = os.path.join(tmp, "run")
    os.makedirs(os.environ["XDG_RUNTIME_DIR"], 0o700)
    exe = forkinstall.install(build, os.path.join(tmp, "My Games", "OpenHoD"), data)["exe"]
    content = gamesettings.effective_save_folder(exe)
    check(content == os.path.join(tmp, "share", "harmonyrecomp"), "the save folder", content)
    os.makedirs(os.path.join(content, "0000000000000000", gamepaths.TITLE_ID, "00000002"))
    os.makedirs(os.path.join(tmp, "mods"))
    ml.DATA = os.path.join(tmp, "loader_data")
    ml._store("config.json", {"exe": exe, "content_root": content})
    ml.HODMODS = hodmods.Mods(os.path.join(tmp, "mods"), ml.DATA, ml._load, ml._store, ml.game_data_dir,
                              lambda c: ml.marketplace(c), lambda c: ml.save_folders(c))
    check(not ml.game_running(), "no game runs yet")
    ml.FORK_ONLINE.pending = {"mode": "ip-host", "name": "A", "port": 47661, "upnp": False}
    ml.launch_game()
    note = exe + ".started"
    check(wait(lambda: os.path.isfile(note)), "the program started")
    s = json.load(open(note, encoding="utf-8"))
    check(s["cwd"] == os.path.dirname(exe) and s["session"] and s["launcher"] == "1" and len(s["id"]) >= 16,
          "its folder, a session of its own, the launcher's variables", s)
    check("--title.game_root=" + os.path.join(os.path.dirname(exe), "assets") in s["args"] and "--hod.online=ip-host" in s["args"],
          "its command line", s["args"])
    check(set(json.loads(s["tokens"])) >= {"read", "control"}, "the API tokens came through the inherited pipe")
    check(ml.game_running() and procs.exe_pids(exe)[0], "the Mod Loader sees it run (by /proc)")
    folder = os.path.join(tmp, "run", "openhod")
    check(oa.address("hodfork", 1) == ("socket", os.path.join(folder, "hodfork-1.sock")), "both name the same socket")
    client = ml.FORK_ONLINE.games[1]["client"]
    check(wait(lambda: client.view()["online"].get("join")), "hello taken: the online state arrives", client.view())
    check(os.stat(folder).st_mode & 0o777 == 0o700, "the socket's folder is this user's alone", oct(os.stat(folder).st_mode))
    ml.FORK_ONLINE.leave(1)
    check(wait(lambda: not ml.game_running()), "leave ends it")
    check(wait(lambda: ml._GAME_EXIT.get("code") == 0), "its exit code is seen", dict(ml._GAME_EXIT))


WORK = tempfile.mkdtemp(prefix="hodlnxg")
try:
    main(WORK)
finally:
    shutil.rmtree(WORK, ignore_errors=True)
print("test_linux_start_game: %s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
sys.stdout.flush()
os._exit(1 if FAILS else 0)
