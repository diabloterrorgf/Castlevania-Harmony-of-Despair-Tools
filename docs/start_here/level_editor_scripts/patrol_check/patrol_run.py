"""The enemy patrol paths game check (ENEMY_PATROL_PATHS.md): ONE launch of patrol_level.json (mklevel.py) through my
editor server's Play (gate_check/server_nomnk.py: no mnk mode), a ViGEm pad, the player and every enemy read about
every 5 ms (x, y, velocity, facing, state +0xF3A4, dying +466, the first sprite's animation), frames grabbed.
The player first stands still at x 248 (the pathed enemies should walk their paths, the control Skeleton should not),
then walks right in stages so each enemy sees the player (it should leave its path and fight as usual).
Closes only the game PID it found started. Run with py -3.12 (vgamepad):  patrol_run.py <port>"""
import ctypes
import json
import os
import queue
import sys
import threading
import time

import vgamepad as vg
from PIL import Image

sys.path.insert(0, r"C:\Users\<you>\Desktop\HoD Map Editor\tools")
sys.path.insert(0, r"C:\Users\<you>\Desktop\HoD Map Editor\docs\start_here\level_editor_scripts")
import cxbase  # noqa: E402
import play_chapter as pc  # noqa: E402
from fastgrab import Grabber  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patrol_run_mem import Mem  # noqa: E402

cxbase.URL = "http://127.0.0.1:%s" % sys.argv[1]
WORK = os.path.join(os.environ["TEMP"], "patrol_check")
OUT = os.path.join(WORK, "run")
os.makedirs(OUT, exist_ok=True)
k32 = ctypes.windll.kernel32
STEPS = [
    ("mark", "idle"), ("wait", 14.0),            # player far: every pathed enemy on its path? the control stands?
    ("mark", "near_imp"), ("walk", 450, 6), ("wait", 6.0),
    ("mark", "at_skel"), ("walk", 640, 6), ("wait", 6.0),
    ("mark", "at_paxe"), ("walk", 950, 6), ("wait", 5.0),
    ("mark", "at_axe"), ("walk", 1150, 6), ("wait", 5.0),
    ("mark", "at_majo"), ("walk", 1500, 8), ("wait", 5.0),
    ("mark", "at_pskl"), ("walk", 1750, 6), ("wait", 5.0),
    ("mark", "at_mino"), ("walk", 2000, 6), ("wait", 5.0),
    ("mark", "at_eye"), ("walk", 2250, 6), ("wait", 5.0),
    ("mark", "at_gaibon"), ("walk", 2600, 6), ("wait", 5.0),
    ("mark", "back"), ("left", 1700, 10), ("wait", 8.0),   # (resume: back on the path once the fight is over?)
    ("mark", "end"), ("wait", 0.5),
]

# (PATROL_LEVEL=stairs: mkstairs.py's level, three flights with a Skeleton and an Axe Knight on each)
STAIRS_STEPS = [
    ("mark", "idle"), ("wait", 25.0),            # player far left: each walker crosses its flight on its path
    ("mark", "at_A"), ("walk", 400, 6), ("wait", 6.0),
    ("mark", "past_A"), ("walk", 880, 8), ("wait", 4.0),
    ("mark", "at_B"), ("walk", 960, 6), ("wait", 6.0),
    ("mark", "past_B"), ("walk", 1440, 8), ("wait", 4.0),
    ("mark", "at_C"), ("walk", 1520, 6), ("wait", 6.0),
    ("mark", "end"), ("wait", 0.5),
]
# (PATROL_LEVEL=copies / flyers / bosses: mkphase2.py's levels, ENEMY_PATROL_PATHS.md §8)
PHASE2_STEPS = {
    "copies": [("mark", "idle"), ("wait", 14.0),
               ("mark", "at_succ"), ("walk", 620, 6), ("wait", 5.0),
               ("mark", "at_ext"), ("walk", 1000, 6), ("wait", 6.0),
               ("mark", "at_rep"), ("walk", 1420, 6), ("wait", 6.0),
               ("mark", "at_zom"), ("walk", 1820, 6), ("wait", 5.0),
               ("mark", "at_rnp"), ("walk", 2220, 6), ("wait", 5.0),
               ("mark", "back"), ("left", 1450, 10), ("wait", 10.0),   # (ext and rep far again: back on the path?)
               ("mark", "end"), ("wait", 0.5)],
    "flyers": [("mark", "idle"), ("wait", 16.0),
               ("mark", "at_fu_he"), ("walk", 450, 6), ("wait", 5.0),
               ("mark", "at_harpy"), ("walk", 850, 6), ("wait", 5.0),
               ("mark", "at_kets"), ("walk", 1150, 6), ("wait", 5.0),
               ("mark", "at_sf_bor"), ("walk", 1350, 6), ("wait", 5.0),
               ("mark", "at_eye"), ("walk", 1700, 6), ("wait", 5.0),
               ("mark", "at_bigbat"), ("walk", 1950, 6), ("wait", 5.0),
               ("mark", "at_crow"), ("walk", 2100, 6), ("wait", 5.0),
               ("mark", "at_medu"), ("walk", 2400, 6), ("wait", 5.0),
               ("mark", "end"), ("wait", 0.5)],
    "control": [("mark", "idle"), ("wait", 16.0),
                ("mark", "at_fu_he"), ("walk", 450, 6), ("wait", 5.0),
                ("mark", "at_harpy"), ("walk", 850, 6), ("wait", 5.0),
                ("mark", "at_kets"), ("walk", 1150, 6), ("wait", 5.0),
                ("mark", "at_eye"), ("walk", 1700, 6), ("wait", 5.0),
                ("mark", "at_gaibon"), ("walk", 2150, 8), ("wait", 6.0),
                ("mark", "end"), ("wait", 0.5)],
    "gaibon": [("mark", "idle"), ("wait", 12.0),
               ("mark", "at_gaibon"), ("walk", 1300, 10), ("wait", 10.0),
               ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=cap: mkcap.py's 70 Skeletons on 70 paths, ENEMY_PATROL_PATHS.md §9; PATROL_DIFF=hard for Hard)
    "cap": [("mark", "idle"), ("wait", 20.0), ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=p302: mkpath302.py's scripted bats of the test mod zz-path-enemy, owed 302: hod.enemy_path)
    "p302": [("mark", "idle"), ("wait", 25.0), ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=grasha: mkgrasha.py's Glasya Labolas: hops along its path, fights, loses the player, goes back)
    "grasha": [("mark", "idle"), ("wait", 30.0),
               ("mark", "near"), ("walk", 560, 10), ("wait", 6.0),
               ("mark", "away"), ("left", 200, 12), ("wait", 30.0),
               ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=h303: mk303.py's `extend` copy that chases, then hands back with `move path`, owed 303)
    "h303": [("mark", "idle"), ("wait", 8.0),
             ("mark", "at_ext"), ("walk", 1100, 10), ("wait", 4.0),
             ("mark", "away"), ("left", 260, 12), ("wait", 25.0),
             ("mark", "end"), ("wait", 0.5)],
    "bosses": [("mark", "idle"), ("wait", 20.0),
               ("mark", "at_grasha"), ("walk", 650, 6), ("wait", 8.0),
               ("mark", "at_sakyu"), ("walk", 1400, 10), ("wait", 8.0),
               ("mark", "at_gaibon"), ("walk", 2150, 10), ("wait", 6.0),
               ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=vfly / vwalk: mkview.py's slide check, every enemy in view while the player stands at x 60)
    "vfly": [("mark", "view"), ("wait", 30.0), ("mark", "end"), ("wait", 0.5)],
    "vwalk": [("mark", "view"), ("wait", 30.0), ("mark", "end"), ("wait", 0.5)],
    # (PATROL_LEVEL=h303 PATROL_STEPS=h303b: then to x 900, out of its 220 px chase range, so the frames show its walk)
    "h303b": [("mark", "idle"), ("wait", 8.0),
              ("mark", "at_ext"), ("walk", 1100, 10), ("wait", 4.0),
              ("mark", "away"), ("left", 260, 12), ("wait", 12.0),
              ("mark", "view"), ("walk", 900, 10), ("wait", 12.0),
              ("mark", "end"), ("wait", 0.5)],
}
LEVEL = os.environ.get("PATROL_LEVEL", "patrol")
if LEVEL == "stairs":
    STEPS = STAIRS_STEPS
    OUT = os.path.join(WORK, "run_stairs")
    os.makedirs(OUT, exist_ok=True)
elif LEVEL in PHASE2_STEPS:
    STEPS = PHASE2_STEPS[os.environ.get("PATROL_STEPS", LEVEL)]
    OUT = os.path.join(WORK, "run_" + os.environ.get("PATROL_STEPS", LEVEL) + ("_hard" if os.environ.get("PATROL_DIFF") == "hard" else ""))
    os.makedirs(OUT, exist_ok=True)

CROP = tuple(int(v) for v in os.environ["PATROL_CROP"].split(",")) if os.environ.get("PATROL_CROP") else None


def saver(q):
    while True:
        it = q.get()
        if it is None:
            return
        name, a = it
        if CROP:   # (PATROL_CROP=x0,y0,x1,y1: that part of the window at full size, for the slide checks)
            Image.fromarray(a).crop(CROP).save(os.path.join(OUT, name), quality=85)
            continue
        Image.fromarray(a).resize((a.shape[1] // 2, a.shape[0] // 2)).save(os.path.join(OUT, name), quality=75)


def main():
    if cxbase.game_pids():
        raise SystemExit("a harmonyrecomp is already running (not mine): not launching")
    proj = json.load(open(os.path.join(WORK, LEVEL + "_level.json" if LEVEL in PHASE2_STEPS or LEVEL == "stairs"
                                       else "patrol_level.json"), encoding="utf-8"))
    pad = vg.VX360Gamepad()
    time.sleep(1.0)
    pid, rows, log = None, [], []
    q = queue.Queue(maxsize=600)
    th = threading.Thread(target=saver, args=(q,), daemon=True)
    th.start()

    def say(*a):
        s = " ".join(str(x) for x in a)
        print(s, flush=True)
        log.append(s)
    try:
        r = cxbase.export(proj)
        say("export:", json.dumps(r)[:600])
        if not r.get("ok"):
            raise SystemExit("export failed")
        stage = r["result"]["stage"]
        t0 = time.time()
        pr = cxbase.api("/api/play?stage=%s&difficulty=%s" % (stage, os.environ.get("PATROL_DIFF", "normal")), {})
        say("play:", json.dumps(pr)[:800])
        if not pr.get("ok"):
            raise SystemExit("play refused")
        for _ in range(240):
            pids = cxbase.game_pids()
            if pids:
                pid = pids[0]
                break
            time.sleep(0.5)
        say("game pid", pid, "after %.1f s" % (time.time() - t0))
        if not pid:
            raise SystemExit("no game")
        m = Mem(pid)
        o, last, still = None, None, 0
        while time.time() - t0 < 150:
            o = m.player()
            s = m.pstate(o) if o else None
            if s:
                if last and abs(s["oy"] - last["oy"]) < 0.01 and abs(s["ox"] - last["ox"]) < 0.01:
                    still += 1
                else:
                    still = 0
                last = s
                if still > 80:
                    break
            time.sleep(0.01)
        say("player", hex(o) if o else None, last, "at %.1f s" % (time.time() - t0))
        if not o:
            raise SystemExit("no player")
        say("enemies at start:", json.dumps(m.enemies()))
        hwnd = pc.find_window()
        pc.focus(hwnd)
        time.sleep(0.5)
        g = Grabber(hwnd)
        Image.fromarray(g.grab()).save(os.path.join(OUT, "first.png"))
        label, si, k = "start", 0, 0
        step_t0 = time.perf_counter()

        def stick(x, y):
            pad.left_joystick_float(x_value_float=x, y_value_float=y)
            pad.update()
        t_start = time.perf_counter()
        while si < len(STEPS) and time.perf_counter() - t_start < 300:
            now = time.perf_counter()
            o2 = m.player() or o
            s = m.pstate(o2)
            if s is None:
                time.sleep(0.005)
                continue
            st = STEPS[si]
            s.update(t=round(now - t_start, 3), label=label, step=si)
            if k % 4 == 0:
                s["en"] = m.enemies()
            rows.append(s)
            if k % 12 == 0:
                try:
                    q.put_nowait(("%05d_%07.2f_%s.jpg" % (k, now - t_start, label), g.grab()))
                except queue.Full:
                    pass
            k += 1
            kind, el = st[0], now - step_t0

            def nxt():
                nonlocal si, step_t0
                stick(0, 0)
                si += 1
                step_t0 = time.perf_counter()
            if kind == "mark":
                label = st[1]
                say("mark", label, "at", s["ox"], s["oy"], "enemies", json.dumps(m.enemies()))
                nxt()
            elif kind == "walk":
                stick(1.0, 0)
                if s["ox"] >= st[1] or el > st[2]:
                    say("walk to", st[1], "ended at", s["ox"], s["oy"], "timeout" if s["ox"] < st[1] else "")
                    nxt()
            elif kind == "left":
                stick(-1.0, 0)
                if s["ox"] <= st[1] or el > st[2]:
                    say("left to", st[1], "ended at", s["ox"], s["oy"], "timeout" if s["ox"] > st[1] else "")
                    nxt()
            elif kind == "wait":
                if el > st[1]:
                    nxt()
            time.sleep(0.004)
        stick(0, 0)
        Image.fromarray(g.grab()).save(os.path.join(OUT, "last.png"))
        g.close()
    finally:
        if pid:
            cxbase.kill_pid(pid)
        try:
            pad.reset()
            pad.update()
        except Exception:  # noqa: BLE001
            pass
        del pad
        q.put(None)
        th.join(60)
        with open(os.path.join(OUT, "rows.jsonl"), "w") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        with open(os.path.join(OUT, "log.txt"), "w") as fh:
            fh.write("\n".join(log) + "\n")
        print("rows", len(rows), "->", OUT, flush=True)


main()
