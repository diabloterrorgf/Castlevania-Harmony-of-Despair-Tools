"""Behaviour-engine stage test (HOD_PROXY_START_HERE.md 8.5 + part 5). Run only with the user's OK and the test lock held.

  python -I bh_stage.py run [seconds=30]   fresh copy recomps/wrexxial/game_bhstage of game (never game_fresh_v060),
                                           the dev proxy in it (Play's fast start places enemyproxy.PROXY: pointed at
                                           the dev DLL for this run), the demo mod "evdemo" (logs its events), Play's
                                           fast start into Chapter 1; waits in the stage, then prints the log lines
  python -I bh_stage.py key <name> [n]     presses a key into the game window (play_chapter.press: start, back,
                                           space, w, s, ...)
  python -I bh_stage.py shot <file>        a screenshot of the game window
  python -I bh_stage.py log                the behaviour lines of the copy's hodproxy.log
  python -I bh_stage.py close              closes the copy's game by its PID (never other processes)
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
SRC = os.path.join(ROOT, "recomps", "wrexxial", "game")
COPY = os.path.join(ROOT, "recomps", "wrexxial", "game_bhstage")
DLL = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "proxy", "dxgi.dll")
EXE = os.path.join(COPY, "harmonyrecomp.exe")
LOG = os.path.join(COPY, "hodmods", "hodproxy.log")
PIDF = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "bh_stage.pid")

DEMO = r"""
local frames, ticks, timers = 0, 0, 0
local function say(...) hod.log('info', 'EV', ...) end
hod.on('stage_start', function()
  frames, ticks = 0, 0
  say('stage_start')
  hod.every(1, function() timers = timers + 1 say('timer', timers, 'ticks', ticks, 'frames', frames) end)
end)
hod.on('frame', function(p, dt)
  frames = frames + 1
  if frames <= 3 then say('frame', frames, 'dt', dt, 'player', p) end
end)
hod.on('tick', function() ticks = ticks + 1 end)
local pframes, pticks = 0, 0
hod.on('frame', function(p, dt)
  pframes = pframes + 1
  if pframes <= 2 then say('player frame', hod.debug.dump(p), 'dt', dt) end
end, {filter = {player = true}})
hod.on('tick', function(p) pticks = pticks + 1 end, {filter = {player = true}})
hod.every(5, function() say('per-player', 'frames', pframes, 'ticks', pticks) end)
local objs = {spawn = {}, remove = {}, death = {}}
for _, ev in ipairs({'spawn', 'remove', 'death'}) do
  hod.on(ev, function(h)
    local k = hod.debug.dump(h):match('^<(%a+)') or '?'
    objs[ev][k] = (objs[ev][k] or 0) + 1
    if ev == 'death' then say('death', hod.debug.dump(h)) end
  end)
end
hod.on('revive', function(h) say('revive', hod.debug.dump(h)) end)
local function counts(t) local s = '' for k, v in pairs(t) do s = s .. k .. '=' .. v .. ' ' end return s end
hod.every(5, function() say('objects', 'spawn', counts(objs.spawn), 'remove', counts(objs.remove), 'death', counts(objs.death)) end)
local nh, nhit, nmp, natk = 0, 0, 0, 0
hod.on('hurt', function(t, s, amount, el, st)
  nh = nh + 1
  if nh <= 5 then say('hurt', hod.debug.dump(t), 'from', hod.debug.dump(s), 'amount', amount, 'el', el, 'st', st) end
end)
hod.on('hit', function(a, t, lost, el)
  nhit = nhit + 1
  if nhit <= 8 then say('hit', hod.debug.dump(a), '->', hod.debug.dump(t), 'lost', lost, 'el', el) end
end)
hod.on('mp_gain', function(p, amount, src)
  nmp = nmp + 1
  if src ~= hod.mp_sources.curse or nmp <= 2 then say('mp_gain', amount, 'src', src) end
end)
hod.on('attack', function(p, hit)
  natk = natk + 1
  if natk <= 3 then say('attack', hod.debug.dump(p), hod.debug.dump(hit)) end
end)
hod.every(5, function() say('counts', 'hurt', nh, 'hit', nhit, 'mp_gain', nmp, 'attack', natk) end)
local inputs, lastheld = 0, -1
hod.on('input', function(p, held, pressed, released)
  inputs = inputs + 1
  if held ~= lastheld then say('input', 'held', held, 'pressed', pressed, 'released', released) lastheld = held end
end)
hod.on('stage_end', function() say('stage_end', 'frames', frames, 'ticks', ticks, 'timers', timers) end)
"""


def log_lines():
    if not os.path.exists(LOG):
        return []
    text = open(LOG, encoding="utf-8", errors="replace").read()
    return [l for l in text.splitlines() if "behaviour" in l or l.startswith("evdemo:") or "fastplay" in l]


def game_pid():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-Process harmonyrecomp -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq '%s' }).Id" % EXE],
                         capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def run(secs):
    if game_pid():
        sys.exit("the copy's game is running: close it first")
    if os.path.exists(COPY):
        shutil.rmtree(COPY)
    shutil.copytree(SRC, COPY, ignore=shutil.ignore_patterns("logs", "hodproxy.log"))
    shutil.copy2(DLL, os.path.join(COPY, "dxgi.dll"))
    data = os.path.join(COPY, "bh_data")
    mod = os.path.join(data, "behaviour", "evdemo")
    os.makedirs(mod)
    open(os.path.join(mod, "behaviour.txt"), "w", newline="\n").write("api 1\nlua main\n")
    open(os.path.join(mod, "main.lua"), "w", newline="\n").write(DEMO)
    env = os.path.join(COPY, "bh_env.json")
    json.dump({"HOD_BEHAVIOUR": "evdemo", "HOD_FEATURE_DATA": data}, open(env, "w"))
    from hodlib import enemyproxy
    enemyproxy.PROXY = DLL   # (Play's fast start puts this next to the game: the dev build for this run only)
    import play_chapter
    sys.argv = ["play_chapter.py", "--number", "1", "--exe", EXE, "--start-env", env,
                "--launch", json.dumps([EXE, "--user_data_root=" + os.path.join(COPY, "user")])]
    t0 = time.time()
    try:
        play_chapter.main()
    finally:
        pid = game_pid()
        if pid:
            open(PIDF, "w").write(str(pid))
        print("game pid", pid, "after %.1f s" % (time.time() - t0))
    time.sleep(secs)
    print("\n".join(log_lines()))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "log"
    if cmd == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    elif cmd == "key":
        import play_chapter
        play_chapter.use_build_keys(EXE)
        hwnd = play_chapter.find_window()
        if not hwnd:
            sys.exit("no game window")
        print("sent", play_chapter.press(hwnd, sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1, gap=1.0))
    elif cmd == "shot":
        import play_chapter
        from PIL import ImageGrab
        import ctypes
        from ctypes import wintypes
        hwnd = play_chapter.find_window()
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
        img = ImageGrab.grab((r.left, r.top, r.right, r.bottom), all_screens=True)
        img = img.resize((img.width // 2, img.height // 2))
        img.save(sys.argv[2])
        print("saved", sys.argv[2])
    elif cmd == "log":
        print("\n".join(log_lines()))
    elif cmd == "close":
        pid = game_pid()
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        print("closed", pid)


if __name__ == "__main__":
    main()
