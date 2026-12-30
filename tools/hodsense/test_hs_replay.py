"""Offline test: Game-sense's replay driver (hs_replay.py; T-sense-replay-menu) on the OpenHoD game API (API 17:
replay.state, menu.replays, menu.screen's page state, ui.notices). A fake game answers the reads the way the fork's
handlers shape them (src/hod/api/api_ext.cpp Api_replay_state / Api_menu_replays / Api_ui_notices) and moves on pad
presses the way the game's pages do (sub_8241E600 the results page, sub_82430328 / sub_8242FEB0 the replay page,
sub_823DDC70 the question box with its opening time). The driver must save to a slot from the results page (and
overwrite), open the Replay list from the main menu, load and play a slot, see a refused load as load state -1 with the
notice, and fail cleanly on an empty slot or a wrong list, all without one memory read.

    py -3 -I tools/hodsense/test_hs_replay.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))   # (tools: hodlib)

import hs_api  # noqa: E402
import hs_replay  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


STATE_NO = {"start": 0, "list": 1, "scan": 4, "deleting": 6, "writing": 8, "reading": 10, "loading": 12,
            "ask_load": 14, "closing": 15, "ask_leave": 17, "ask_save": 20, "ask_overwrite": 23, "ask_delete": 26,
            "error": 29, "play": 31, "leave": 32}
ASK_MSG = {"ask_load": 0x100260, "ask_save": 0x10010B, "ask_overwrite": 0x10025B, "ask_delete": 0x10023F,
           "ask_leave": 0x100191}


class FakeGame:
    """Pages: 38 results (state 0; X opens 46 when the replay can be saved, A goes to 39), 39 main menu (row 3 opens
    45), 45 the Replay list (LB/RB swap lists, A loads), 46 the save page of list 0 (A saves, B leaves), 35 the replay's
    load page, then the stage (presence 4). Waits: the list scan 1.5 s, a write 2 s, a read + load 2 s; a question box
    ignores presses for its first 0.5 s."""

    def __init__(self):
        self.t = 0.0
        self.presence, self.page = 3, 38
        self.results_state = 0
        self.main_cur = 0
        self.rs = dict(mode=1, errors=0, stream_end=4096, stream_pos=4096, finished=True, save_state=0, load_state=0,
                       header=dict(stream_len=4096, version=0x10001, chapter=7, hard=0, character=0x120,
                                   profile=dict(character=0x20, chapter=7, hard=0, equip=[0] * 15)), chunk=None)
        self.slots = {}           # slot -> entry dict (+ "refuse": the load refuses it)
        self.rp = None            # the replay page's model
        self.notes = []
        self.calls, self.presses = [], []
        self.stage_at = None
        self.loads = 2.0          # s the replay's stage loads
        self.read_s = 2.0         # s the file read + load takes after the yes
        self.result = 1           # the stage's result (1 cleared, -1 time-up)
        self.mgr = None           # the stage manager's state while no loading page shows

    # -- an openhodapi.Client's batch
    def batch(self, calls):
        self.tick()
        return [{"ok": self.answer(n, a)} for n, a in calls]

    def answer(self, name, args):
        self.calls.append(name)
        if name == "menu.screen":
            st = self.results_state if self.page == 38 else STATE_NO[self.rp["s"]] if self.page in (45, 46, 47) else None
            cur = self.main_cur if self.page == 39 else self.rp["cur"][self.rp["list"]] if self.page in (45, 46, 47) else None
            pg = None if self.page is None else dict(type=self.page, next=self.page, done=0, cursor=cur, state=st)
            return dict(presence=self.presence, in_stage=self.presence == 4, msgbox=False,
                        book="closed" if self.page is None else "open", page=pg, sysmenu=None)
        if name == "menu.replays":
            if self.page not in (45, 46, 47):
                return None
            r = self.rp
            ln = r["list"]
            dlg = dict(message=ASK_MSG[r["s"]], kind=2) if r["s"] in ASK_MSG else \
                dict(message=0x10022D, kind=3) if r["s"] == "error" else None
            rows = []
            for row in range(20):
                e = self.slots.get(ln * 100 + row + 1) if r["s"] not in ("start", "scan") or r["scanned"] else None
                rows.append(dict(row=row, slot=ln * 100 + row + 1, present=bool(e), status=(e or {}).get("status", 0),
                                 chapter=(e or {}).get("chapter", 0), character=(e or {}).get("character", 0),
                                 hard=False, time=0))
            return dict(type=self.page, variant=r["variant"], state=STATE_NO[r["s"]], state_name=r["s"], list=ln,
                        top=0, cursor=r["cur"][ln], slot=ln * 100 + r["cur"][ln] + 1, saved=r["saved"], answer=0,
                        error_code=0, error_message=0x10022D if r["s"] == "error" else 0, dialog=dlg, rows=rows)
        if name == "replay.state":
            return dict(self.rs)
        if name == "stage.manager":
            return dict(state=1 if self.page == 35 else self.mgr, result=self.result)
        if name == "ui.notices":
            since = (args or {}).get("since", 0)
            return dict(seq=len(self.notes), notices=[dict(seq=i + 1, text=t, age=0.0) for i, t in enumerate(self.notes)
                                                      if i + 1 > since])
        raise AssertionError("unexpected call " + name)

    def tick(self):
        r = self.rp
        if r and r["until"] is not None and self.t >= r["until"]:
            r["until"] = None
            if r["s"] == "scan":
                r["s"], r["scanned"] = "list", True
            elif r["s"] == "writing":
                self.slots[r["list"] * 100 + r["cur"][r["list"]] + 1] = dict(chapter=7, character=0x20, status=0)
                r["saved"], r["s"], r["until"] = True, "scan", self.t + 1.5
            elif r["s"] == "loading":
                e = self.slots[r["list"] * 100 + r["cur"][r["list"]] + 1]
                if e.get("refuse"):
                    self.rs["load_state"] = -1
                    self.notes.append("This replay needs content that is not installed or is turned off: a character")
                    r["s"] = "error"
                else:
                    self.rs["load_state"] = 1
                    r["s"] = "play"
                    self.page, self.rp, self.stage_at = 35, None, self.t + self.loads
        if self.stage_at is not None and self.t >= self.stage_at:
            self.page, self.presence, self.stage_at = None, 4, None
            self.rs.update(mode=2)

    def open_page(self, page, variant, list_):
        self.page = page
        self.rp = dict(variant=variant, list=list_, cur=[0, 0], s="scan", until=self.t + 1.5, scanned=False,
                       saved=False, opened=0.0)

    def ask(self, name):
        self.rp["s"], self.rp["opened"] = name, self.t

    # -- the pad
    def press(self, btn):
        self.t += 1.0      # (hodsense.menu_press spaces presses >= 1 s)
        self.presses.append(btn)
        self.tick()
        p, r = self.page, self.rp
        if p == 38:
            if btn == "X" and self.results_state == 0 and not self.rs["errors"] and self.rs["finished"] and self.result == 1:
                self.open_page(46, 1, 0)
            elif btn == "A":
                self.page = 39
        elif p == 39:
            if btn in ("U", "D"):
                self.main_cur = max(0, min(8, self.main_cur + (1 if btn == "D" else -1)))
            elif btn == "A" and self.main_cur == 3:
                self.open_page(45, 0, 0)
        elif p in (45, 46, 47):
            s = r["s"]
            if s in ASK_MSG:
                if self.t - r["opened"] < 0.5:
                    return    # (the box's opening time: the press is dropped)
                if btn == "A":
                    r["s"], r["until"] = {"ask_load": "loading", "ask_save": "writing", "ask_overwrite": "writing",
                                          "ask_leave": "leave", "ask_delete": "deleting"}[s], \
                        self.t + (self.read_s if s == "ask_load" else 2.0)
                    if r["s"] == "leave":
                        self.page, self.rp = 38, None
                elif btn == "B":
                    r["s"] = "list"
            elif s == "error":
                if btn == "B":
                    r["s"] = "list"
            elif s == "list":
                ln = r["list"]
                if btn in ("U", "D"):
                    r["cur"][ln] = max(0, min(19, r["cur"][ln] + (1 if btn == "D" else -1)))
                elif btn in ("LB", "RB") and p == 45:
                    r["list"] ^= 1
                elif btn == "A":
                    e = self.slots.get(ln * 100 + r["cur"][ln] + 1)
                    if p == 45:
                        if e and e.get("status", 0) == 0:
                            self.ask("ask_load")
                        else:
                            r["s"] = "error"
                    else:
                        self.ask("ask_overwrite" if e else "ask_save")
                elif btn == "B":
                    if p == 45:
                        self.page, self.rp = 39, None
                    elif r["saved"]:
                        self.page, self.rp, self.results_state = 38, None, 0
                    else:
                        self.ask("ask_leave")

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


def driver(g):
    sn = hs_api.ApiSense(g)
    return hs_replay.ReplayDriver(sn, g.press, sleep=g.sleep, now=g.now, log=lambda *a: None), sn


def main():
    import argparse   # (the CLI: every pressing command needs --hold, hodsense.cmd_replay's menu_press)
    ap = argparse.ArgumentParser()
    hs_replay.add_parser(ap.add_subparsers(dest="cmd"))
    for argv in (["replay", "save", "--slot", "3"], ["replay", "load", "--slot", "1", "--expect", "refused"],
                 ["replay", "open"]):
        a = ap.parse_args(argv)
        check(a.hold == 100 and a.what == argv[1], "CLI %s parses with hold %s" % (" ".join(argv), getattr(a, "hold", None)))
    check(hs_replay.place(1) == (0, 0) and hs_replay.place(20) == (0, 19) and hs_replay.place(101) == (1, 0) and
          hs_replay.place(120) == (1, 19), "slot numbers: list * 100 + row + 1")
    for bad in (0, 21, 100, 121):
        try:
            hs_replay.place(bad)
            check(False, "slot %d refused" % bad)
        except ValueError:
            check(True, "slot %d refused" % bad)

    # R1: save from the results page into slot 3 (empty): X, cursor to row 2, A, A (the first yes can be dropped), B
    g = FakeGame()
    d, sn = driver(g)
    ok, why, info = d.save(3)
    check(ok and 3 in g.slots and info["asked"] == "ask_save" and not info["overwrote"] and info["left_to"] == 38,
          "save slot 3 from the results page: %s %s" % (why, info))
    check(g.presses[0] == "X" and g.presses.count("D") == 2 and g.presses[-1] == "B", "presses %s" % g.presses)

    # R2: the same slot again: overwrite asked and answered
    g.results_state = 0
    ok, why, info = d.save(3)
    check(ok and info["asked"] == "ask_overwrite" and info["overwrote"], "overwrite slot 3: %s" % why)

    # R3: a slot of the other list from the list-0 save page fails before any A
    g.open_page(46, 1, 0)
    n = len(g.presses)
    ok, why, _ = d.save(105)
    check(not ok and "list 1" in why and "A" not in g.presses[n:], "slot 105 on page 46: %s" % why)

    # R4: a replay that can't be saved (error flags): no press at all
    g2 = FakeGame()
    g2.rs["errors"] = 2
    d2, _ = driver(g2)
    ok, why, _ = d2.save(1)
    check(not ok and not g2.presses and "can't be saved" in why, "errors: refused before a press: %s" % why)

    # R4b: a stage that was not cleared (time-up, quit): no press, the reason said; an unreadable result is no reason
    for res, word in ((-1, "result -1"), (-2, "result -2")):
        g2 = FakeGame()
        g2.result = res
        d2, _ = driver(g2)
        ok, why, _ = d2.save(1)
        check(not ok and not g2.presses and "not cleared" in why and word in why, "a stage not cleared: %s" % why)
    g2 = FakeGame()
    g2.result = None
    d2, _ = driver(g2)
    ok, why, _ = d2.save(1)
    check(g2.presses[:1] == ["X"], "no result to read: X is tried")

    # R4c: loads so quick that the replay page is gone at the first read after the yes (0: in the press itself)
    for t in (0.0, 0.05):
        gq = FakeGame()
        gq.slots[1] = dict(chapter=7, character=0x20, status=0)
        gq.page, gq.read_s = 39, t
        dq, _ = driver(gq)
        ok, why, info = dq.load(1)
        check(ok and info["result"] == "play" and gq.presses[-2:] == ["A", "A"], "a load done in %.2f s plays: %s" % (t, why))

    # R5: load slot 3 from the main menu: row 3, A, the list, row 2, A, A, the stage in replay mode
    g.page, g.rp, g.main_cur = 39, None, 0
    ok, why, info = d.load(3)
    check(ok and info["result"] == "play" and info["replay"]["mode"] == 2 and g.presence == 4 and
          info["load_state"] == 1, "load slot 3 plays: %s" % why)

    # R6: a refused load (content not installed): load state -1, the notice, back on the list after B
    g3 = FakeGame()
    g3.slots[102] = dict(chapter=40, character=0x20, status=0, refuse=True)
    g3.slots[1] = dict(chapter=7, character=1, status=0)
    g3.page = 39
    d3, _ = driver(g3)
    ok, why, info = d3.load(102, expect="refused")
    check(ok and info["result"] == "refused" and info["load_state"] == -1 and info["error_message"] == 0x10022D and
          any("not installed" in x["text"] for x in info["notices"]) and g3.rp["s"] == "list" and g3.rp["list"] == 1,
          "load 102 refused: %s" % why)
    check("RB" in g3.presses or "LB" in g3.presses, "the second list by LB/RB: %s" % g3.presses)

    # R7: an empty slot fails before A; R8: a playing slot with expect refused fails
    ok, why, _ = d3.load(4)
    check(not ok and "empty" in why, "empty slot 4: %s" % why)
    ok, why, info = d3.load(1, expect="refused")
    check(not ok and info.get("result") == "play", "slot 1 plays when refused was expected: %s" % why)

    # R9: not on the main menu or the list: a clear failure, no press
    g4 = FakeGame()
    g4.page = 40
    d4, _ = driver(g4)
    ok, why, _ = d4.load(1)
    check(not ok and not g4.presses and "main menu" in why, "load from page 40: %s" % why)

    # R10: a stage that loads for five minutes is waited for; one that never comes fails after the limit, as one whose
    # load hangs does after LoadClock's
    g5 = FakeGame()
    g5.slots[1] = dict(chapter=7, character=1, status=0)
    g5.page, g5.loads = 39, 300.0
    d5, _ = driver(g5)
    ok, why, _ = d5.load(1)
    check(ok and g5.t > 300.0, "a replay whose stage loads for 300 s plays: %s" % why)
    g5 = FakeGame()
    g5.slots[1] = dict(chapter=7, character=1, status=0)
    g5.page, g5.loads = 39, float("inf")
    d5, _ = driver(g5)
    ok, why, _ = d5.load(1)
    stall = hs_replay.hs_menu.LoadClock.STALL
    check(not ok and "nothing new" in why and stall < g5.t < stall + 30.0, "a load that hangs fails: %s" % why)
    g5 = FakeGame()
    g5.slots[1] = dict(chapter=7, character=1, status=0)
    g5.page, g5.loads = 39, 0.0
    real = g5.tick

    def gone():     # (the loading page goes, and no stage comes)
        real()
        if g5.presence == 4:
            g5.presence, g5.mgr = 3, 0
            g5.rs.update(mode=1)
    g5.tick = gone
    d5, _ = driver(g5)
    ok, why, _ = d5.load(1)
    check(not ok and "in 90 s" in why, "no stage and no load: 90 s: %s" % why)

    # every read went through the game API
    try:
        sn.mem.u32(0x8291D9C0)
        check(False, "sn.mem raises")
    except hs_api.ApiGap:
        check(True, "sn.mem raises (no memory route)")
    check(set(g.calls) <= {"menu.screen", "menu.replays", "replay.state", "ui.notices", "stage.manager"}, "only API 17 reads: %s"
          % sorted(set(g.calls)))

    rc = hs_replay.replay_chapter
    check(rc({"header": {"chapter": 300, "profile": {"chapter": 1}}}) == 300 and
          rc({"header": {"chapter": 7, "profile": {"chapter": 7}}}) == 7 and rc({}) is None and rc(None) is None,
          "a chapter past 255: the header's number, not the profile's byte")

    print("test_hs_replay: %d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
