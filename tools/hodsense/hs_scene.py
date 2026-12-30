"""hodsense part 6: loading and scene state, and wait_until. Reads only.

  hodsense.py scene [--watch S]                  one line: title/menu/loading/stage, stage manager state, timer,
                                                 room, frozen (paused/cutscene), result
  hodsense.py wait COND [--timeout S]            PASS when COND holds (exit 0), FAIL on timeout. COND is one of:
      stage (in a stage, players present, clock running) | loading | title | menu | page:N | presence:N |
      room-settled (the player's room changed and nothing moved for 0.5 s) | running (clock advancing) |
      frozen (clock stopped in a stage: paused, cutscene or a menu) | result | result-or-lobby | msgbox | no-msgbox |
      expr:PYTHON (a Python expression over the state dict s, e.g. "expr:s['elapsed'] > 5"; s['zoom'] is the
      camera zoom, e.g. press RS until "expr:(s['zoom'] or 0) >= 2.5" to zoom in)
  hodsense.py scene tree                         the scene task tree under the root [guess root]
  hodsense.py scene --selftest

Facts:
- presence u8 GameData+0x1013: 0 title, 2 main menu, 3 single player, 4 entering a stage, 5 in-stage places,
  6 chapter select, 7 lobby [code FAST_PLAY 2.2; data desync.py]
- stage manager *(0x8291D9C8): +0x04 state (0 about to start, 1 just started, 3 running, others between stages),
  +0x0C stage index, +0x4C result (-1 while the time-up HUD shows 0:00, before the result page: `wait result` does not count -1; the result page is kind result), +0x50 elapsed s, +0x60 penalty shown, +0x64 limit [game TIME_LIMIT §3]
- book page 34/35 = the loading page; 37 = the page after a stage [code FAST_PLAY 2.4-2.5]
- online, after a clear or Survival's end, the results pages 37 and then 38 come up on every PC while presence stays 4 (5 seen once),
  the manager is at state 0 and the result is above 0: kind result [game: oh_online_20261220-045342,
  fork_survival_arena_20261214-014057]. Offline (presence 3) page 37 is kind result, page 38 a menu
- message box: *(0x8291D8EC)+40 == -2 [code+proxy]
- online, a time-up skips the result page: the game goes straight back to the host lobby (presence 7,
  page 12, manager state 0, stage index -1, clock left at the limit, result -1) [game 2026-12-12 19:49
  mi_widemap_dlc_official WD2, both instances]. `wait result-or-lobby` is `result`, or the lobby with a stage behind it:
  this wait saw the stage first, or (the wait began in the lobby) the manager is not running and still holds a clock
  above 0 (only the game's first stage starts from 0: a lobby between two stages keeps the last clock, so start the
  wait once the stage is up, as after `wait stage` / `end_stage`). Online kits wait on it where offline kits wait on
  `result`.
- frozen: elapsed not advancing for 0.25 s while the manager runs [guess: pause, cutscene and menus all stop it?]
- room: the grid cell's room byte under the player's feet [code: cells high byte]
- scene tree: node +4 parent, +8 next sibling, +12 first child [code sub_825FC388]; root = *(GameData+52) [guess]
"""
import time

import hodsense as hs
import hs_gone
import hs_menu

STAGE_MGR = 0x8291D9C8
MGR_STATES = {0: "about to start", 1: "just started", 3: "running"}
SCENE_VT = {0x821E9EF4: "boot sequencer", 0x821E9E88: "logos", 0x821E9FE4: "title", 0x821E9EAC: "main menu scene",
            0x821E9F18: "single player sequence", 0x821E9ED0: "online sequence", 0x821E9E34: "stage task",
            0x821E05A4: "root"}   # [code FAST_PLAY 2.1]


def state(sn, grid=None):
    if getattr(sn, "api", None) is not None:   # (OpenHoD with setup.api_access: hs_api.ApiSense, the game API's reads)
        s, unreadable = sn.scene_parts(grid)
        return _kind(s, unreadable)
    mem = sn.mem
    scr = hs_menu.screen(mem)
    s = dict(t=time.time(), presence=scr["presence"], where=scr["presence_name"], book=scr["book"], page=scr["type"],
             msgbox=scr["msgbox"], mgr_state=None, stage_index=None, elapsed=None, limit=None, result=None,
             players=0, room=None, px=None, py=None)
    mg = mem.u32(STAGE_MGR)
    if hs.is_ptr(mg):
        s.update(mgr_state=mem.u32(mg + 4), stage_index=mem.u32(mg + 0x0C), result=mem.s32(mg + 0x4C),
                 elapsed=mem.f32(mg + 0x50), penalty=mem.f32(mg + 0x60), limit=mem.f32(mg + 0x64))
    cam = mem.u32(hs.CAMERA)                          # (camera zoom: R3/RS cycles 1.0 -> 3.0 -> 0.68 -> 1.0)
    z = mem.f32(cam + 664) if hs.is_ptr(cam) else None
    s["zoom"] = z if z is not None and hs.fin(z) else None
    pl = hs.cm.players(sn.m)
    s["players"] = len(pl)
    if pl:
        e = pl[min(pl)][0]
        x, y = mem.f32(e + 0x8D4), hs.player_feet(mem, e)
        if hs.fin(x, y):
            s["px"], s["py"] = x, y
            if grid:
                s["room"] = grid.room(hs.cell(x), hs.cell(y - 1))
    return _kind(s, scr.get("unreadable"))


def _kind(s, unreadable):
    """state()'s kind rule, the same on both routes."""
    in_stage = s["presence"] in (4, 5) and s["players"] > 0
    page_up = s["book"] not in (None, "closed")       # (a closed book's slot can still hold the last page)
    boot = s["presence"] == 0 and s["book"] is None and not unreadable   # (no UI object yet: boot, not the title)
    # (online the presence stays 4, or 5, after a cleared stage: no player left, the stage's result set. First the book
    #  opens [loading], then the results pages come)
    ended = s["presence"] in (4, 5) and not s["players"] and s["mgr_state"] != 3 and (s["result"] or 0) > 0
    online_result = ended and page_up and s["page"] in (37, 38)
    entering = not s["players"] and (s["presence"] == 4 or (ended and s["page"] is None))
    loading = (page_up and s["page"] in (34, 35)) or (entering and not online_result) or \
        (in_stage and s["mgr_state"] not in (None, 3)) or boot
    s["kind"] = ("unreadable" if unreadable else "loading" if loading else "stage" if in_stage else
                 "title" if s["presence"] == 0 else "result" if online_result or
                 (page_up and s["page"] == 37) else "menu")
    return s


class Watcher:
    """Samples state(); adds 'running' (elapsed advanced since the last sample within 0.25 s) and 'frozen'."""

    def __init__(self, sn, grid=None, sleep=time.sleep, now=time.monotonic):
        self.sn, self.grid, self.sleep, self.now = sn, grid, sleep, now
        self.last_el, self.last_move, self.room0, self.pos, self.first = None, None, None, None, None
        self.room_changed_at = None
        self.seen_stage = False    # (result-or-lobby: a stage or its loading was sampled during this wait)

    def sample(self):
        s = state(self.sn, self.grid)
        t = self.now()
        self.seen_stage = self.seen_stage or s["presence"] in (4, 5)
        s["seen_stage"] = self.seen_stage
        el = s["elapsed"]
        if el is not None and hs.fin(el):
            if self.last_el is None:            # (first sample: only remember it; running needs a change)
                self.last_el, self.first = el, t
            elif el != self.last_el:
                self.last_move, self.last_el = t, el
        s["running"] = s["kind"] == "stage" and self.last_move is not None and t - self.last_move < 0.25
        since = self.last_move if self.last_move is not None else self.first
        s["frozen"] = s["kind"] == "stage" and not s["running"] and since is not None and t - since >= 0.25
        if self.room0 is None:
            self.room0 = s["room"]
        if s["room"] is not None and s["room"] != self.room0 and self.room_changed_at is None:
            self.room_changed_at = t
        p = (round(s["px"] or 0, 1), round(s["py"] or 0, 1))
        if p != self.pos:
            self.pos, self.pos_since = p, t
        s["room_settled"] = self.room_changed_at is not None and t - self.pos_since >= 0.5 and t - \
            self.room_changed_at >= 0.5
        return s


CONDS = ("stage", "loading", "title", "menu", "room-settled", "running", "frozen", "result", "result-or-lobby", "msgbox",
         "no-msgbox")
LOBBY = 7   # (presence: the online host/guest lobby)


def lobby_after_stage(s):
    """In the online lobby with a stage behind it (an online time-up: no result page, see the module facts)."""
    if s["presence"] != LOBBY:
        return False
    if s.get("seen_stage"):
        return True
    el = s["elapsed"]
    return s["mgr_state"] not in (None, 3) and el is not None and hs.fin(el) and el > 0


def check(cond, s):
    c = cond.lower()
    if c.startswith("expr:"):
        try:
            return bool(eval(cond[5:], {"__builtins__": {}}, {"s": s}))   # (a local test tool: the caller's text)
        except Exception:  # noqa: BLE001
            return False                                                  # (e.g. elapsed None at the title)
    if s["kind"] == "unreadable":
        return False
    if c.startswith("page:"):
        return s["page"] == int(c[5:])
    if c.startswith("presence:"):
        return s["presence"] == int(c[9:])
    return {"stage": s["kind"] == "stage" and s.get("running"), "loading": s["kind"] == "loading",
            "title": s["kind"] == "title", "menu": s["kind"] == "menu" and s["book"] == "open",
            "room-settled": s.get("room_settled"), "running": s.get("running"), "frozen": s.get("frozen"),
            "result": s["kind"] == "result" or (s["result"] not in (None, 0, -1)),
            "result-or-lobby": s["kind"] == "result" or (s["result"] not in (None, 0, -1)) or lobby_after_stage(s),
            "msgbox": s["msgbox"],
            "no-msgbox": not s["msgbox"]}[c]


def wait_until(sn, cond, timeout=30.0, grid=None, hz=20, sleep=time.sleep, now=time.monotonic, on_change=None):
    """(True, state) when cond holds, (False, last state) at the timeout."""
    c = cond.lower()
    if not (c.startswith(("expr:", "page:", "presence:")) or c in CONDS):
        raise SystemExit("wait: unknown condition %r (known: %s, page:N, presence:N, expr:...)" % (
            cond, ", ".join(CONDS)))
    w = Watcher(sn, grid, sleep, now)
    end, last = now() + timeout, None
    while True:
        hs_gone.poll()   # (a kit run whose game crashed: the wait ends now, not at its timeout)
        s = w.sample()
        if on_change and (s["kind"], s["page"], s["presence"], s.get("frozen")) != last:
            last = (s["kind"], s["page"], s["presence"], s.get("frozen"))
            on_change(s)
        if check(cond, s):
            return True, s
        if now() >= end:
            return False, s
        sleep(1.0 / hz)


def map_header(sn):
    """Whether the running stage's map header can be read (what a step needs to read the map: `read cells`, shots, nav)."""
    if getattr(sn, "api", None) is None:
        st = sn.mem.u32(hs.STAGE)
        hd = sn.mem.u32(st + 16) if hs.is_ptr(st) else 0
        d = sn.mem.raw(hd + 4, 4) if hs.is_ptr(hd) else None
        return bool(d) and any(d[:2]) and any(d[2:4])
    from hs_api import ApiGap
    try:
        return bool((sn._need18("stage.cells", {"y": 0}) or {}).get("w"))
    except ApiGap:   # (an older OpenHoD build has no such read: no step can use it either)
        return True
    except RuntimeError:   # (OpenHoD: "unavailable: map header" while the stage loads)
        return False


STAGE_LIMIT = 180.0   # (s without a running stage, the time it loads not counted: hs_menu.LoadClock)


def wait_playable(sense, limit=STAGE_LIMIT, stall=hs_menu.LoadClock.STALL, sleep=time.sleep, now=time.monotonic):
    """Until a stage really runs: players in it, its clock moving, its map header readable. -> (state, seconds waited).
    sense(): the game's Sense, asked until it answers (the game may not serve its API yet). The limit counts only while
    nothing loads, so a slow PC's load is no fault; a load with nothing new for `stall` s hangs. RuntimeError says what
    was there instead; GameGone when the game crashed."""
    clock, sn, w, why, t0 = hs_menu.LoadClock(now, limit, stall), None, None, "", now()
    while True:
        hs_gone.poll()
        loading, sign = False, None
        try:
            if sn is None:
                sn = sense()
                w = Watcher(sn, None, sleep, now)
            s = w.sample()
            loading = s["kind"] == "loading"
            sign = (s["presence"], s["page"], s["mgr_state"], s["players"])
            if loading and getattr(sn, "api", None) is None:   # (the files still to load, a bit for each loaded one)
                mg = sn.mem.u32(STAGE_MGR)
                sign += (sn.mem.u32(mg + 0x30), sn.mem.u32(mg + 0x48)) if hs.is_ptr(mg) else ()
            why = fmt(s)
            if check("stage", s):
                if map_header(sn):
                    return s, now() - t0
                why += ", map header not readable"
        except hs_gone.GameGone:
            raise
        except (OSError, RuntimeError) as e:
            why = "%s: %s" % (type(e).__name__, e)
        if clock.over(loading, sign):
            raise RuntimeError("no running stage after %s: %s" % (clock.text(), why))
        g = hs_gone.ACTIVE[0]
        if g is not None and g.ended():
            raise RuntimeError("the game closed before its stage ran (last seen: %s)" % why)
        sleep(0.05)


def fmt(s):
    out = "%s presence=%d(%s) book=%s page=%s" % (s["kind"], s["presence"], s["where"], s["book"], s["page"])
    if s["mgr_state"] is not None:
        out += " mgr=%s stage#%s" % (MGR_STATES.get(s["mgr_state"], s["mgr_state"]), s["stage_index"])
    if s["elapsed"] is not None and hs.fin(s["elapsed"]):
        out += " clock %.2f/%.0f s" % (s["elapsed"], s["limit"] if hs.fin(s["limit"]) else -1)
    if s.get("frozen"):
        out += " FROZEN"
    if s["result"]:
        out += " result=%d" % s["result"]
    if s["room"] is not None:
        out += " room %d" % s["room"]
    if s["msgbox"]:
        out += " MSGBOX"
    if lobby_after_stage(s):
        out += " LOBBY-AFTER-STAGE"
    return out


def tree(mem, root=None, depth=0, out=None, limit=200):
    out = [] if out is None else out
    if root is None:
        root = mem.u32(hs.GAME_STATE + 52)
    node = root
    while hs.is_ptr(node) and len(out) < limit:
        vt = mem.u32(node)
        out.append("%s%08X %s" % ("  " * depth, node, SCENE_VT.get(vt, "vt %08X" % vt)))
        ch = mem.u32(node + 12)
        if hs.is_ptr(ch) and depth < 8:
            tree(mem, ch, depth + 1, out, limit)
        node = mem.u32(node + 8)
        if depth == 0:
            break
    return out


def cmd(args, sn):
    grid = None
    try:
        grid = True if hasattr(sn, "api") else hs.get_grid(args, sn)   # (OpenHoD: stage.room_at, no map needed)
    except Exception:  # noqa: BLE001  (no stage: no rooms)
        pass
    if args.cmd == "wait":
        ok, s = wait_until(sn, args.cond, args.timeout, grid, on_change=lambda s: print("  " + fmt(s), flush=True))
        print("%s wait %s: %s" % ("PASS" if ok else "FAIL", args.cond, fmt(s)))
        return 0 if ok else 1
    if args.what == "tree":
        print("\n".join(tree(sn.mem)) or "no scene tree at *(GameData+52) [guess root]")
        return 0
    w = Watcher(sn, grid)
    end, last = time.monotonic() + args.watch, None
    while True:
        s = w.sample()
        line = fmt(s)
        if line != last:
            print(line, flush=True)
            last = line
        if time.monotonic() >= end:
            return 0
        time.sleep(0.05)


def selftest():
    m, a = hs.synth()
    m.blocks[hs.GAME_STATE] = bytes(0x2000)
    sim = hs_menu.SimMenu(m)
    sn = hs.Sense(m)
    s = state(sn)
    assert s["kind"] == "title", s
    ui_p = sn.mem.u32(hs_menu.UI_PTR)
    m.put(hs_menu.UI_PTR, ">I", 0)                  # boot: presence 0 but no UI object yet = loading, not title
    s = state(sn)
    assert s["kind"] == "loading" and not check("title", s) and check("loading", s), s
    ok, _ = wait_until(sn, "title", 0.3, sleep=lambda d: None, now=iter(i * 0.1 for i in range(100)).__next__)
    assert not ok
    m.put(hs_menu.UI_PTR, ">I", ui_p)
    assert state(sn)["kind"] == "title"
    assert s["zoom"] == 1.0 and check("expr:(s['zoom'] or 0) < 2.5", s), s     # (synth's camera: zoom 1.0)
    cam = sn.mem.u32(hs.CAMERA)
    m.put(cam + 664, ">f", 3.0)
    assert check("expr:(s['zoom'] or 0) >= 2.5", state(sn))
    m.put(cam + 664, ">f", 1.0)
    sim.open(39)
    assert state(sn)["kind"] == "menu"
    mg = 0x52000000
    m.blocks[mg] = bytes(0x110)
    m.put(STAGE_MGR, ">I", mg)
    m.put(hs.GAME_STATE + 0x1013, ">B", 4)
    m.put(sim.ui + 916, ">B", 3)
    m.put(mg + 4, ">I", 1)
    assert state(sn)["kind"] == "loading"
    m.put(mg + 4, ">I", 3)
    m.put(mg + 0x64, ">f", 1800.0)
    t = [0.0]

    def sleep(d):     # the clock runs 1.0 s, stops (pause) from 1.0 to 2.0 s, then runs again
        t[0] += d
        if t[0] < 1.0 or t[0] > 2.0:
            m.put(mg + 0x50, ">f", t[0])
    ok, st = wait_until(sn, "stage", 5, sleep=sleep, now=lambda: t[0])
    assert ok and st["running"], st
    ok, st = wait_until(sn, "frozen", 5, sleep=sleep, now=lambda: t[0])
    assert ok and 1.2 <= t[0] <= 2.0, (t[0], st)
    ok, st = wait_until(sn, "expr:s['elapsed'] > 2.5", 5, sleep=sleep, now=lambda: t[0])
    assert ok, st
    ok, st = wait_until(sn, "title", 0.5, sleep=sleep, now=lambda: t[0])
    assert not ok
    # room change: walk the synthetic player from room 1 (x < 512) into room 2 and stop
    g = hs.Grid.from_memory(sn.mem)
    w = Watcher(sn, g, sleep, lambda: t[0])
    w.sample()
    m.put(a["P"] + 0x8D4, ">f", 600.0)
    for _ in range(12):
        sleep(0.05)
        s = w.sample()
    assert s["room"] == 2 and s["room_settled"], s
    root = 0x53000000
    m.blocks[root] = bytes(0x100)
    m.put(hs.GAME_STATE + 52, ">I", root)
    m.put(root, ">I", 0x821E05A4)
    m.put(root + 12, ">I", root + 0x40)
    m.put(root + 0x40, ">I", 0x821E9EF4)
    assert tree(sn.mem) == ["53000000 root", "  53000040 boot sequencer"], tree(sn.mem)
    # result-or-lobby: online time-up goes straight to the lobby (WD2 2026-12-12: presence 7, mgr 0, clock 67.62/68,
    # result -1); plain `result` must stay FAIL there, result-or-lobby PASS
    m.put(mg + 4, ">I", 3)
    m.put(hs.GAME_STATE + 0x1013, ">B", 4)

    def to_lobby(d):          # the stage runs 1 s, then the game is back in the lobby with the clock kept
        t[0] += d
        if t[0] >= 4.0:
            m.put(hs.GAME_STATE + 0x1013, ">B", 7)
            m.put(mg + 4, ">I", 0)
            m.put(mg + 0x0C, ">I", 0xFFFFFFFF)
            m.put(mg + 0x4C, ">i", -1)
    t[0] = 3.0
    ok, st = wait_until(sn, "result", 3, sleep=to_lobby, now=lambda: t[0])
    assert not ok and st["presence"] == 7, st
    m.put(hs.GAME_STATE + 0x1013, ">B", 4)
    m.put(mg + 4, ">I", 3)
    t[0] = 3.0
    ok, st = wait_until(sn, "result-or-lobby", 3, sleep=to_lobby, now=lambda: t[0])
    assert ok and st["presence"] == 7 and st["seen_stage"] and 4.0 <= t[0] < 4.2, (t[0], st)
    assert "LOBBY-AFTER-STAGE" in fmt(st), fmt(st)
    # begun in that lobby (the stage already over): the kept clock counts; a lobby before any stage (clock 0) does not
    ok, st = wait_until(sn, "result-or-lobby", 0.2, sleep=to_lobby, now=lambda: t[0])
    assert ok and not st["seen_stage"], st
    m.put(mg + 0x50, ">f", 0.0)
    ok, st = wait_until(sn, "result-or-lobby", 0.2, sleep=to_lobby, now=lambda: t[0])
    assert not ok, st
    m.put(mg + 0x4C, ">i", 0)
    print("scene: ok (title, menu, loading, stage running, frozen, expr, room-settled, result-or-lobby, tree)")
    return 0
