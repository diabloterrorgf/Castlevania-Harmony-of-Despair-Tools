"""Offline test: Game-sense's menu driver on the OpenHoD game API (API 9 menu.screen / menu.char_select;
T-sense-fork-char-select-menu). A fake game answers the two reads the way the fork's handlers shape them
(src/hod/api/api_ext.cpp Api_menu_screen / Api_menu_char_select) and moves on pad presses; the driver must reach
Character Select from the title, pick a row by UUID through `select --uuid`'s lookup, open the colour page and commit,
and leave a stage through the START system menu, all without one memory read (sn.mem raises on any use). The online
lobby (pages 12/13): `lobby chars --uuid U --pick` opens the right column through menu.screen's page "column"
(lobby-column build; T-sense-fork-uuid-online-charm) and picks the row by UUID; a build without "column" fails cleanly.

    py -3 -I tools/hodsense/test_hs_menu_api.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))   # (tools: hodlib)

import hs_api  # noqa: E402
import hs_menu  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class FakeGame:
    """The menus as the API reads them. Pages: title (presence 0, book closed) -START-> 39 (main) -A row 0-> 40
    (single player) -A row 0-> 30 (Character Select); 30: U/D wrap, A opens the colour page (state 1), A commits
    (back to 40); B goes up. A stage: presence 4, START opens the system menu (6 rows; sys_rows 7: Quit Stage above the exit row,
    passed over while `guest`; no_dlc: the build without Download Content, 6 rows with Quit Stage, the main menu without 6 and 7;
    no_boards: without Leaderboards too, 5 rows, the main menu without 2), A on the last row raises the message box, A there goes to the title."""

    ROWS = 14   # 11 official + 3 mod characters (one not loaded)

    def __init__(self):
        self.t, self.presence, self.page, self.book = 0.0, 0, None, "closed"
        self.cur = {39: 0, 40: 0, 30: 0}
        self.top, self.state, self.committed, self.colour = 0, 0, None, 0
        self.sys_open, self.sys_cur, self.msgbox = False, 0, False
        self.sys_rows, self.guest, self.quits = 6, False, 0
        self.no_dlc, self.no_boards, self.replay = False, False, False
        self.calls, self.presses = [], []
        self.looks, self.entry, self.drop = None, 0, 0   # (looks: None = a build before API 29; drop: presses to lose in the picker)
        self.rows = [dict(row=i, uuid=None if i < 11 else "aaaaaaaa-0000-4000-8000-%012d" % i,
                          name=hs_menu.CHARACTERS[i] if i < 11 else "Mod %d" % i, official=i < 11, loaded=i < 13,
                          run=i + 1 if i < 13 else None) for i in range(self.ROWS)]

    # -- an openhodapi.Client's batch: one {"ok": value} reply per call, as the fork answers
    def batch(self, calls):
        return [{"ok": v} for v in self.answers(calls)]

    def answers(self, calls):
        out = []
        for name, _ in calls:
            self.calls.append(name)
            if name == "menu.screen":
                pg = None
                if self.page is not None:
                    pg = dict(type=self.page, next=self.page, done=0,
                              cursor=self.cur.get(self.page) if self.page in (39, 40, 30) else None)
                sm = dict(open=self.sys_open, cursor=self.sys_cur, rows=self.sys_rows) if self.presence == 4 else None
                out.append(dict(presence=self.presence, in_stage=self.presence == 4, msgbox=self.msgbox,
                                book=self.book if self.page is not None or self.presence else None, page=pg,
                                sysmenu=sm))
            elif name == "menu.char_select":
                if self.page != 30:
                    out.append(None)
                    continue
                c = self.cur[30]
                out.append(dict(cursor=c, top=self.top, count=self.ROWS, colour=self.colour,
                                state=["list", "colour"][self.state], state_raw=self.state, identity=False,
                                rows=self.rows, visible=[(self.top + k) % self.ROWS for k in range(3)], notice=None))
                if self.looks is not None:
                    opened = bool(self.state)
                    out[-1].update(entry=self.entry if opened else None, look=self.look() if opened else None,
                                   entries=[dict(colour=i) for i in range(8)] +
                                           [dict(look=u, name="Look") for u in self.looks] if opened else None)
            elif name == "game.build":
                out.append(dict(build="x", features=["quit-stage"] + (["no-download-content"] if self.no_dlc else []) +
                                (["no-leaderboards"] if self.no_boards else [])))
            elif name == "players":
                out.append([{"h": "p:1:1"}] if self.presence == 4 else [])
            else:
                out.append(None)
        return out

    def quit_row(self):
        if self.no_dlc:
            return None if self.replay else 3 if self.no_boards else 4
        return 5 if self.sys_rows == 7 else None

    def look(self):
        return self.looks[self.entry - 8] if self.looks and self.entry >= 8 else None

    # -- the pad
    def press(self, b):
        self.presses.append(b)
        if self.looks is not None and self.page == 30 and self.state and b in ("U", "D", "L", "R"):
            if self.drop:
                self.drop -= 1
                return
            n, e = 8 + len(self.looks), self.entry   # (looks_picker.cpp Step, without the wrap)
            if b in ("L", "R"):
                e = max(0, min(n - 1, e + (1 if b == "R" else -1)))
            elif b == "U":
                e = e - 8 if e >= 8 else e
            elif e // 8 < (n - 1) // 8:
                e = min(e + 8, n - 1)
            self.entry, self.colour = e, e if e < 8 else 0   # (these looks' base colour is 0)
            return
        if self.msgbox:
            if b == "A":
                self.msgbox, self.presence, self.page, self.book, self.sys_open = False, 0, None, "closed", False
            return
        if self.presence == 4:
            if not self.sys_open:
                self.sys_open = b == "START"
            elif b in ("U", "D"):
                for _ in range(2 if self.guest else 1):
                    self.sys_cur = (self.sys_cur + (1 if b == "D" else -1)) % self.sys_rows
                    if self.sys_cur != self.quit_row():
                        break
            elif b == "B":
                self.sys_open = False
            elif b == "A":
                if self.sys_cur == self.sys_rows - 1:
                    self.msgbox = True
                elif self.sys_cur == self.quit_row():
                    self.quits, self.sys_open = self.quits + 1, False
                elif self.sys_cur == 0:
                    self.sys_open = False
            return
        if self.page is None:
            if b == "START":
                self.page, self.book, self.presence = 39, "open", 2
            return
        p = self.page
        if b in ("U", "D"):
            n = {39: 9, 40: 5, 30: self.ROWS}[p]
            if p == 30 and self.state:
                return
            self.cur[p] = (self.cur[p] + (1 if b == "D" else -1)) % n
            if p == 39 and self.no_dlc and self.cur[p] in (6, 7):
                self.cur[p] = 8 if b == "D" else 5
            if p == 39 and self.no_boards and self.cur[p] == 2:
                self.cur[p] = 3 if b == "D" else 1
            if p == 30:
                c = self.cur[30]
                if c < self.top or c > self.top + 2:
                    self.top = c if b == "U" else (c - 1) % self.ROWS
        elif b in ("L", "R") and p == 30 and self.state:
            self.colour = (self.colour + (1 if b == "R" else -1)) % 8
        elif b == "A":
            if p == 39 and self.cur[39] == 0:
                self.page, self.presence = 40, 3
            elif p == 40 and self.cur[40] == 0:
                self.page = 30
            elif p == 30 and self.state == 0:
                self.state = 1
            elif p == 30:
                self.committed, self.state, self.page = self.rows[self.cur[30]], 0, 40
        elif b == "B":
            if p == 30 and self.state:
                self.state = 0
            else:
                self.page = {30: 40, 40: 39}.get(p, p)

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


class LobbyGame(FakeGame):
    """The guest's online lobby (page 13, left rows 3): A on row 0 opens the right column (state 1, its cursor on row 2
    so the driver has to press U); U/D move the column's cursor (rows 3, clamped); A on column row 0 opens Character
    Select (30), whose commit comes back with the column open on row 0 and the left cursor on 0 (82411980, 82407260,
    824057E0); B closes the column. Left rows as 824077B8 / 82405AD0: U/D over 0, 1, 3; A on 1 is Ready, which puts
    the cursor on 2 and stops U/D; then B takes it back, and A does too for the guest (13) and starts the host's (12)
    stage. lobby=12: the host's. column=False: an older build whose menu.screen has no page "column"."""

    def __init__(self, column=True, lobby=13, ready_works=True):
        super().__init__()
        self.lobby, self.ready, self.left, self.ready_works = lobby, False, False, ready_works
        self.page, self.book, self.presence, self.has_column = lobby, "open", 3, column
        self.cur[lobby], self.col_state, self.col_cur = 1, 0, 2

    def answers(self, calls):
        out = super().answers(calls)
        for (name, _), v in zip(calls, out):
            if name == "menu.screen" and self.page == self.lobby and isinstance(v, dict) and v.get("page"):
                v["page"]["cursor"] = self.cur[self.lobby] if self.col_state != 1 else 0
                v["page"]["column"] = dict(state=self.col_state, cursor=self.col_cur) if self.has_column else None
        return out

    def press(self, b):
        if self.page != self.lobby:
            was = self.page
            super().press(b)
            if was == 30 and self.page == 40:   # (a commit from the lobby's Character Select goes back to the lobby)
                self.page, self.col_state, self.col_cur, self.cur[self.lobby] = self.lobby, 1, 0, 0
            return
        self.presses.append(b)
        if self.col_state == 2:
            return
        if self.col_state:
            if b in ("U", "D"):
                self.col_cur = max(0, min(2, self.col_cur + (1 if b == "D" else -1)))
            elif b == "B":
                self.col_state = 0
            elif b == "A" and self.col_cur == 0:
                self.page = 30
            return
        if self.ready:
            if b == "A" and self.lobby == 12:
                self.presence, self.page, self.book = 4, None, "closed"
            elif b in ("A", "B"):
                self.ready, self.cur[self.lobby] = False, 1
        elif b in ("U", "D"):
            rows = (0, 1, 3)
            self.cur[self.lobby] = rows[(rows.index(self.cur[self.lobby]) + (1 if b == "D" else -1)) % 3]
        elif b == "A" and self.cur[self.lobby] == 0:
            self.col_state, self.col_cur = 1, 2
        elif b == "A" and self.cur[self.lobby] == 1 and self.ready_works:
            self.ready, self.cur[self.lobby] = True, 2
        elif b == "A" and self.cur[self.lobby] == 3:
            self.left, self.col_state = True, 2


class OnlineGame(FakeGame):
    """The online start as API 22 reads it: main menu -> Multiplayer (2) -> Match Setup (3) -> Create a Team (7, its
    form's values) -> the team lobby (14). Chapters: list positions 0-3 = 1, 2, 22, 5. hard: the save has Hard."""

    CH = (1, 2, 22, 5)
    N = {39: 9, 2: 3, 3: 3, 7: 6, 14: 3}

    def __init__(self, hard=True, api=22, team_rows=True, surv=(), short=False):
        super().__init__()
        self.short = short   # (OpenHoD 1.0.0: no Custom Match on page 3, no Private Slots and Country on the form; the numbers stay)
        self.surv = surv   # (Survival: the list positions it plays besides 0; none: the cursor steps over the row Chapter)
        self.hard, self.api = hard, api
        self.cur.update({2: 2, 3: 1, 7: 0, 14: 0})
        self.form = dict(players=6, hard=False, hard_offered=hard, chapter_pos=0)
        self.mode, self.question, self.wheel, self.finalized, self.created = None, 0, None, 0, None

    def answers(self, calls):
        out = super().answers(calls)
        for i, (name, a) in enumerate(calls):
            v = out[i]
            if name == "menu.screen":
                if v.get("page"):
                    v["page"].update(cursor=self.cur.get(self.page), state=self.question if self.page == 14 else None)
                    if self.page == 14 and self.question:
                        v["page"]["cursor"] = None
                    if self.page == 7:
                        v["page"]["form"] = dict(self.form, chapter=self.CH[self.form["chapter_pos"]])
                v["lobby"] = dict(mode=self.mode, hard=False)
                v["wheel"] = self.wheel
                if self.api < 22:
                    for x in (v["page"] or {}, v):
                        for k in ("form", "lobby", "wheel"):
                            x.pop(k, None)
            elif name == "stage.list":
                out[i] = [dict(chapter=c, stage="s%d" % c) for c in self.CH]
            elif name == "save.cleared":
                out[i] = int(self.hard)
        return out

    def press(self, b):
        p = self.page
        if p not in (39, 2, 3, 7, 14) or (p == 39 and b not in "UDA"):
            return super().press(b)
        self.presses.append(b)
        c = self.cur[p]
        if b in ("U", "D"):
            self.cur[p] = (c + (1 if b == "D" else -1)) % self.N[p]
            while self.short and self.cur[p] in {3: (1,), 7: (1, 2)}.get(p, ()):
                self.cur[p] += 1 if b == "D" else -1
            if p == 7 and self.cur[p] == 4 and self.mode == "survival" and not self.surv:
                self.cur[p] += 1 if b == "D" else -1
        elif b in ("L", "R") and p == 7:
            d = 1 if b == "R" else -1
            if c == 4:
                self.form["chapter_pos"] = (self.form["chapter_pos"] + d) % len(self.CH)
                while self.mode == "survival" and self.form["chapter_pos"] not in (0,) + tuple(self.surv):
                    self.form["chapter_pos"] = (self.form["chapter_pos"] + d) % len(self.CH)
            elif c == 3 and self.form["hard_offered"]:
                self.form["hard"] = not self.form["hard"]
        elif b == "A":
            if p == 39:
                self.page = {1: 2}.get(c, 39)
            elif p == 2 and c < 2:
                self.page, self.mode = 3, ("coop", "survival")[c]
            elif p == 3 and c == 2:
                self.page = 7
            elif p == 7 and c == 5:
                self.page, self.created = 14, dict(self.form)
            elif p == 14 and c == 1:
                self.finalized += 1
                if self.finalized == 3:
                    self.presence, self.page, self.book = 4, None, "closed"
            elif p == 14:
                self.question = 1
        elif b == "B":
            self.page = {2: 39, 3: 2, 7: 3}.get(p, p)


def online():
    """`lobby create` / `lobby start` and the chat wheel on API 22, with the learned menus file, no memory read."""
    def driver(**k):
        g = OnlineGame(**k)
        return g, hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, sense=hs_api.ApiSense(g))
    g, d = driver()
    ok, why = d.online_start("create", "coop", chapter=22, difficulty="hard")
    check(ok and g.created == dict(players=6, hard=True, hard_offered=True, chapter_pos=2),
          "lobby create --chapter 22 --difficulty hard from the title: %s" % why)
    check(d.hard_unlock_old is None, "no Hard unlock byte to put back")
    for start in (0, 2):   # (the page and the form with fewer rows, the cursor on either row of the page)
        for mode, chapter in (("coop", 22), ("survival", None)):
            g, d = driver(short=True)
            g.cur[3] = start
            ok, why = d.online_start("create", mode, chapter=chapter, difficulty="hard")
            check(ok and g.created["hard"] and g.created["chapter_pos"] == (2 if chapter else 0), "fewer rows, %s: %s" % (mode, why))
    g, d = driver()
    d.online_start("create", "coop", chapter=22, difficulty="hard")
    ok, why = d.lobby_start()
    check(ok and g.presence == 4, "lobby start to the stage: %s" % why)
    g, d = driver()
    ok, why = d.online_start("create", "survival")
    check(ok and d.is_survival() and g.created["chapter_pos"] == 0, "Survival: %s" % why)
    ok, why = driver()[1].online_start("create", "survival", chapter=1)
    check(ok, "Survival without the row, chapter 1: that is what it plays: %s" % why)
    g2, d2 = driver()
    ok, why = d2.online_start("create", "survival", chapter=22)
    check(not ok and g2.created is None and "Survival layout" in why, "Survival without the row, a level: no team made: %s" % why)
    for chapter, pos in ((22, 2), (5, 3)):
        g2, d2 = driver(surv=(2, 3))
        ok, why = d2.online_start("create", "survival", chapter=chapter, difficulty="hard")
        check(ok and g2.created["chapter_pos"] == pos and g2.created["hard"], "Survival, chapter %d of the game's own choice: %s" % (chapter, why))
    g2, d2 = driver(surv=(3,))
    ok, why = d2.online_start("create", "survival", chapter=22)
    check(not ok and g2.created is None and "Survival layout" in why, "Survival, a level without a layout: no team made: %s" % why)
    g.question = 1
    ok, why = d.lobby_start()
    check(not ok and "cursor unknown" in why and not g.finalized, "the lobby's question open: no A pressed: %s" % why)
    g, d = driver()
    ok, why = d.online_start("create", chapter=9)
    check(not ok and g.created is None and "not in the stage list" in why, "an unknown chapter: no team made: %s" % why)
    g, d = driver()
    g.CH = tuple(range(1, 32)) + tuple(range(33, 301))
    ok, why = d.online_start("create", chapter=300)
    check(ok and g.created["chapter_pos"] == 298, "chapter 300, the 299th of a long list: stepped all the way: %s" % why)
    g, d = driver(hard=False)
    for role in ("create", "quick"):
        ok, why = d.online_start(role, difficulty="hard")
        check(not ok and g.created is None and "Hard is locked" in why, "%s: Hard locked in the save: %s" % (role, why))
    g, d = driver(api=21)
    ok, why = d.online_start("create", chapter=22)
    check(not ok and g.created is None and "API 22" in why, "an older build: no team on an unread chapter: %s" % why)
    g, d = driver()
    g.presence, g.page, g.book, g.wheel = 4, None, "closed", dict(open=True, selection=7, closing=False)
    s = d.read()
    check(s["type"] == "chat" and s["cursor"] == 7, "the chat wheel open: %s" % hs_menu.fmt_screen(s))
    g.wheel = dict(open=False, selection=None, closing=False)
    check(d.read()["type"] is None, "the chat wheel closed")


def after_pick(want):
    """`lobby start` and `lobby ready` right after `lobby chars --pick`: the right column is still open."""
    def driver(**k):
        g = LobbyGame(**k)
        return g, hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={},
                                 sense=hs_api.ApiSense(g))
    g, d = driver(lobby=12)
    ok, why = d.lobby_chars(pick=True, uuid=want)
    check(ok and g.page == 12 and g.col_state == 1, "host: the pick leaves the column open (%s)" % why)
    ok, why = d.lobby_start()
    check(ok and g.presence == 4 and not g.left, "host: lobby start closes the column, Ready, Start: %s" % why)
    g, d = driver()
    d.lobby_chars(pick=True, uuid=want)
    ok, why = d.lobby_ready()
    check(ok and g.ready and g.page == 13 and not g.left, "guest: lobby ready after a pick: %s" % why)
    n = len(g.presses)
    ok, why = d.lobby_ready()
    check(ok and g.ready and len(g.presses) == n and "already" in why, "guest: Ready again presses nothing: %s" % why)
    g, d = driver()
    ok, why = d.lobby_chars(pick=True, uuid=want, colour=2)
    check(ok and g.committed and g.colour == 2, "a pick in colour 2: %s" % why)
    ok, why = d.lobby_chars(uuid=want, colour=2)
    check(not ok and "--pick" in why, "--colour without --pick is refused: %s" % why)
    looks = ["bbbbbbbb-0000-4000-8000-%012d" % i for i in range(19)]   # (entries 8-26: a short last row)
    for first, drop in ((0, 0), (7, 0), (26, 0), (3, 2)):
        for i in (0, 7, 10, 18):
            g, d = driver()
            g.looks, g.entry, g.drop = looks, first, drop
            ok, why = d.lobby_chars(pick=True, uuid=want, look=looks[i].upper())
            check(ok and g.committed and g.look() == looks[i], "look %d from entry %d, %d presses lost: %s" % (i, first, drop, why))
    g, d = driver()
    g.looks, g.entry = looks, 20
    ok, why = d.lobby_chars(pick=True, uuid=want, colour=6)
    check(ok and g.committed and g.entry == 6, "a colour from a look's row: %s" % why)
    g, d = driver()
    g.looks = looks[:2]
    ok, why = d.lobby_chars(pick=True, uuid=want, look=looks[5])
    check(not ok and not g.committed and "not in the picker" in why, "a look that isn't offered: %s" % why)
    g, d = driver()
    ok, why = d.lobby_chars(pick=True, uuid=want, look=looks[0])
    check(not ok and not g.committed, "a build before API 29: refused: %s" % why)
    ok, why = d.lobby_chars(uuid=want, look=looks[0])
    check(not ok and "--look" in why, "--look without --pick is refused: %s" % why)
    g, d = driver()
    g.cur[13] = 3
    ok, why = d.lobby_ready()
    check(ok and g.ready and not g.left, "guest: from the last row up to Ready: %s" % why)
    g, d = driver(ready_works=False)
    ok, why = d.lobby_ready()
    check(not ok and g.presses.count("A") == 1, "Ready refused: FAIL after one A: %s" % why)
    for lobby in (12, 13):
        g, d = driver(lobby=lobby)
        g.col_state = 2
        ok, why = d.lobby_start() if lobby == 12 else d.lobby_ready()
        check(not ok and "question" in why and not g.presses, "page %d, a question open: no press: %s" % (lobby, why))


class NoMem:
    def __getattr__(self, name):
        raise AssertionError("a memory read on the API route: %s" % name)


class LoadingGame(FakeGame):
    """The stage start page (34) for `page` s, the stage manager in state 1 for `load` s, then the stage (None: never).
    (page < load: a build whose loading page closes itself at 30 s)"""

    def __init__(self, page, load):
        super().__init__()
        self.page, self.book, self.presence = 34, "open", 3
        self.shows, self.load = page, load

    def answers(self, calls):
        if self.t >= self.shows:
            self.page = None
        on = self.load is not None and self.t < self.load
        if self.load is not None and not on:
            self.page, self.presence = None, 4
        out = super().answers(calls)
        return [dict(state=1 if on else 0) if n == "stage.manager" else v for (n, _), v in zip(calls, out)]


def slow_stage():
    """wait_stage: a stage that loads longer than the limit is waited for, one that never comes is not."""
    def wait(page, load, timeout=30.0):
        g = LoadingGame(page, load)
        d = hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={},
                           sense=hs_api.ApiSense(g))
        return d.wait_stage(timeout)["presence"] == 4, g.t, d.waited
    for page, load in ((10, 10), (200, 200), (30, 200)):
        ok, t, txt = wait(page, load)
        check(ok and load <= t < load + 1, "a stage that loads %d s (page %d s): %s" % (load, page, txt))
    ok, t, txt = wait(0, None)
    check(not ok and 30 <= t < 31, "no stage and no load: %s" % txt)
    ok, t, txt = wait(20, None)
    check(not ok and 49 <= t < 51, "the loading page closes without a stage: %s" % txt)
    stall = hs_menu.LoadClock.STALL
    ok, t, txt = wait(1e9, 1e9)
    check(not ok and stall <= t < stall + 1 and "nothing new" in txt, "a load that hangs: %s" % txt)


class BoxGame(FakeGame):
    """FakeGame with the main menu's own box (B on 39: text 609; A there -> the title, B closes it, no cursor meanwhile)
    and B from 3 to 2 at once, from 2 to the wait page 16 at once, which goes on to 39 after `wait16` s and takes no
    press (the game: 824095F0, 82410FD8; learn_20261206-191429 LK1). shows: the build has page 39's state (T-fork-api-main-menu-box). lose: how many presses the game drops."""

    def __init__(self, shows, page=39, wait16=0.6):
        super().__init__()
        self.shows, self.wait16, self.box, self.leave, self.lose = shows, wait16, False, None, 0
        self.page, self.book, self.presence = page, "open", 2
        self.cur.update({2: 0, 3: 0})

    def answers(self, calls):
        if self.leave and self.t >= self.leave[1]:
            self.page, self.leave = self.leave[0], None
        out = super().answers(calls)
        for (n, _), v in zip(calls, out):
            if n == "menu.screen" and v["page"]:
                if self.shows and self.page == 39:
                    v["page"]["state"] = 3 if self.box else 0
                    v["page"]["box"] = dict(text=609, kind=2, next=5) if self.box else None
        return out

    def press(self, b):
        self.t += 1.0
        if self.leave and self.t >= self.leave[1]:
            self.page, self.leave = self.leave[0], None
        if self.lose:
            self.lose -= 1
            self.presses.append(b)
        elif self.box:
            self.presses.append(b)
            if b == "A":
                self.box, self.page, self.presence, self.book = False, None, 0, "closed"
            elif b == "B":
                self.box = False
        elif self.leave:
            self.presses.append(b)
        elif b == "B" and self.page in (39, 2, 3):
            self.presses.append(b)
            if self.page == 39:
                self.box = True
            elif self.page == 3:
                self.page = 2
            else:
                self.page, self.leave = 16, (39, self.t + self.wait16)
        else:
            super().press(b)


def exit_box():
    """The main menu's own exit box (T-sense-main-menu-exit-box), on a build that shows it and on one that doesn't."""
    def drv(g):
        return hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None,
                              learned={"_edges": {"3": {"B": 2}}}, sense=hs_api.ApiSense(g))
    for shows in (True, False):
        tag = "shown" if shows else "not shown"
        for wait in (0.35, 0.56, 0.75, 2.5):   # (online_chars GP1: three B from page 3, the third on the main menu)
            g = BoxGame(shows, 3, wait)
            ok, why = drv(g).back(to="main")
            check(ok and g.page == 39 and not g.box and g.presses == ["B", "B"], "%s, page 16 for %s s: back --to main from 3 "
                  "is two B: %s %s" % (tag, wait, g.presses, why))
            ok, why = drv(g).goto("character")
            check(ok and g.page == 30, "%s: goto character after it: %s" % (tag, why))
        for page in (2, 3):
            for target, end in (("main", 39), ("single", 40), ("character", 30), ("title", None)):
                g = BoxGame(shows, page)
                ok, why = drv(g).goto(target)
                check(ok and g.page == end and not g.box, "%s: goto %s from page %d: %s %s" % (tag, target, page, g.presses, why))
        g = BoxGame(shows, 2, 60.0)   # (a wait page that stays: no B on it)
        ok, why = drv(g).back(to="main")
        check(not ok and g.presses == ["B"] and "goes on by itself" in why, "%s: no B on page 16: %s" % (tag, why))
        g = BoxGame(shows)
        ok, why = drv(g).back()
        check(not ok and not g.presses and "top page" in why, "%s: back on the main menu presses nothing: %s" % (tag, why))
        for lose in (0, 1, 2, 3):
            g = BoxGame(shows)
            g.box, g.lose = True, lose
            ok, why = drv(g).goto("character")
            check(ok and g.page == 30 and not g.box, "%s, %d presses lost: goto closes an open box first: %s" % (tag, lose, why))
            for page in (39, 3):
                g = BoxGame(shows, page)
                g.lose = lose if page == 39 else 0
                ok, why = drv(g).goto("title")
                check(ok and g.presence == 0 and g.page is None, "%s, %d lost: goto title from page %d: %s %s" % (
                    tag, lose, page, g.presses, why))
        g = BoxGame(shows)   # (the A on the exit box is lost: pressed again)
        press = g.press

        def lose_a(b, g=g, press=press):
            g.lose = int(b == "A" and "A" not in g.presses)
            press(b)
        g.press = lose_a
        ok, why = drv(g).goto("title")
        check(ok and g.page is None and g.presses.count("A") == 2, "%s: goto title, the A lost once: %s %s" % (
            tag, g.presses, why))
    g = BoxGame(True)
    g.box = True
    d = drv(g)
    check(d.read()["msgbox"] and "MESSAGE BOX OPEN" in hs_menu.fmt_screen(d.read()), "an open box reads as msgbox")
    ok, why = d.back(to="main")
    check(ok and not g.box and g.presses == ["B"], "back --to main closes an open box: %s %s" % (g.presses, why))
    g = BoxGame(True, 14)   # (a page with no known way up: a lobby is never left by a blind B)
    ok, why = drv(g).goto("title")
    check(not ok and why.startswith(hs_menu.NO_MENU_TITLE) and not g.presses, "goto title from the lobby: refused: %s" % why)


def row_past_names():
    """Memory route: Settings (page 56) has 5 learned rows, OpenHoD's Graphics row is the 6th (run hunt_menus_20261223-052045: IndexError)."""
    at = {"type": 56, "page": 0x51000000, "cursor": 0}
    pressed = []

    def press(btn):
        pressed.append(btn)
        if btn == "D" and at["type"] == 56:
            at["cursor"] += 1
        elif btn == "A":
            at.update(type=64, page=0x51010000, cursor=None)
    t = [0.0]
    d = hs_menu.Driver(NoMem(), press, sleep=lambda s: t.__setitem__(0, t[0] + s), now=lambda: t[0], log=lambda *a: None, learned={})
    d.read = lambda: dict(presence=2, presence_name="main menu", book="open", name="page", handler=0, done=1, msgbox=False, sub=None, extra={}, row=None, unreadable=False,
                          cursor_off=68, cursor_src="", rows=["row %d" % i for i in range(5)] if at["type"] == 56 else None, **at)
    ok, why = d.select(row=5)
    check(ok and "row 5 None selected" in why and pressed == ["D"] * 5 + ["A"] and at["type"] == 64, "select a row past the names a page is known by: %s" % why[:60])
    at.update(type=56, page=0x51000000, cursor=0)
    ok, why = d.select(row=2)
    check(ok and "row 2 'row 2' selected" in why, "a known row keeps its name: %s" % why[:40])


def main():
    g = FakeGame()
    sense = hs_api.ApiSense(g)   # (the real ApiSense: its batch goes to the fake "client")
    d = hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={}, sense=sense)
    s = d.read()
    check(d.where(s) == "title" and s.get("api"), "the title reads as title through menu.screen: %s" % hs_menu.fmt_screen(s))
    ok, why = d.goto("character")
    check(ok and g.page == 30, "goto character from the title: %s" % why)
    s = d.read()
    check(s["type"] == 30 and len(s["rows"]) == 14 and s["rows"][0] == "Soma" and s["select"][13]["loaded"] is False,
          "Character Select rows by name, loaded state per row")
    want = g.rows[13]["uuid"]
    row = [i for i, r in enumerate(s["select"]) if r["uuid"] == want][0]
    ok, why = d.select(row=row)
    check(ok and g.committed and g.committed["uuid"] == want and g.page == 40,
          "select the not-loaded mod row by UUID: colour page then commit (%s)" % why)
    check(g.presses.count("U") <= 2 or g.presses.count("D") >= 13, "the cursor moved to row 13")
    ok, why = d.goto("character")
    ok2, why2 = d.select("Charlotte")
    check(ok and ok2 and g.committed["name"] == "Charlotte", "select by name: %s / %s" % (why, why2))
    # a stage: the START system menu to Exit Game, the message box, the title
    g.presence, g.page, g.book = 4, None, "closed"
    ok, why = d.goto("system")
    check(ok and g.sys_open, "goto system in a stage: %s" % why)
    ok, why = d.select("Exit Game")
    check(g.msgbox, "select Exit Game opens the message box: %s %s" % (ok, why))
    # a build with Quit Stage: seven rows; the exit row by its old and its new name, Quit Stage by name, a guest's skip
    for guest, name in ((False, "Exit Game"), (False, "Return to Titlescreen"), (False, "Quit Stage"),
                        (True, "Exit Game"), (True, "Quit Stage")):
        g.sys_rows, g.guest, g.quits, g.msgbox, g.sys_cur, g.sys_open = 7, guest, 0, False, 0, True
        ok, why = d.select(name)
        if name != "Quit Stage":
            check(ok and g.msgbox and not g.quits, "seven rows, guest %s, %s: %s" % (guest, name, why))
        elif guest:
            check(not ok and why.startswith("skipped") and not g.quits, "a guest can't reach Quit Stage: %s" % why)
        else:
            check(ok and g.quits == 1 and not g.sys_open, "Quit Stage closes the menu, no box: %s" % why)
    # a build without Download Content: six rows with Quit Stage (an online guest's skip), five in a replay
    n_build = g.calls.count("game.build")
    check(n_build == 1, "the build's features are asked once per client: %d" % n_build)
    h = FakeGame()
    h.no_dlc, h.presence, h.book = True, 4, "closed"
    dh = hs_menu.Driver(NoMem(), h.press, sleep=h.sleep, now=h.now, log=lambda *a: None, learned={},
                        sense=hs_api.ApiSense(h))
    for replay, guest, name in ((False, False, "Exit Game"), (False, False, "Quit Stage"), (False, True, "Exit Game"),
                                (False, True, "Quit Stage"), (True, False, "Exit Game")):
        h.replay, h.sys_rows, h.guest = replay, 5 if replay else 6, guest
        h.quits, h.msgbox, h.sys_cur, h.sys_open = 0, False, 0, True
        rows = dh.read()["rows"]
        check(len(rows) == h.sys_rows and "Download Content" not in rows and ("Quit Stage" in rows) == (not replay),
              "no Download Content, replay %s: %s" % (replay, rows))
        ok, why = dh.select(name)
        if name != "Quit Stage":
            check(ok and h.msgbox and not h.quits, "no Download Content, guest %s, %s: %s" % (guest, name, why))
        elif guest:
            check(not ok and why.startswith("skipped") and not h.quits, "a guest can't reach Quit Stage: %s" % why)
        else:
            check(ok and h.quits == 1 and not h.sys_open, "six rows: Quit Stage closes the menu: %s" % why)
    # the same names from memory: the actions after the window (the fork's sysmenu.h), else by the count

    class Words(dict):
        def u32(self, a):
            return self.get(a, 0xCDCDCDCD)

    def window(*acts, room=6):
        return Words({140: room, **{144 + 8 * room + 4 * i: a for i, a in enumerate(acts)}})
    for n, m, want in ((6, window(0, 1, 2, 3, 6, 5), hs_menu.SYSMENU_ROWS_NO_DLC),
                       (5, window(0, 1, 2, 3, 5, 0), [r for r in hs_menu.SYSMENU_ROWS_NO_DLC if r != "Quit Stage"]),
                       (7, window(0, 1, 2, 3, 4, 6, 5, room=7), hs_menu.SYSMENU_ROWS_QUIT),
                       (6, Words(), hs_menu.SYSMENU_ROWS), (6, window(0, 0, 0, 0, 0, 0), hs_menu.SYSMENU_ROWS)):
        got = hs_menu.sysmenu_rows_mem(m, 0, n)
        check(got == want, "START rows from memory, %d rows: %s" % (n, got))
    # ... and its main menu: the other rows by number and name, rows 6 and 7 skipped both ways
    h.presence, h.page, h.book, h.sys_open, h.msgbox = 2, 39, "open", False, False
    for start, row in ((0, 8), (8, 5), (5, 8), (8, 0)):
        h.cur[39] = start
        ok, why = dh.move_to(row)
        check(ok and h.cur[39] == row, "main menu, %d to %d: %s" % (start, row, why))
    check(dh.read()["row"] == "Single Player" and dh.read()["rows"][8] == "Exit Game", "main menu names")
    exit_box()
    dl = hs_menu.Driver(NoMem(), h.press, sleep=h.sleep, now=h.now, log=lambda *a: None, sense=hs_api.ApiSense(h),
                        learned={"_edges": {"39": {"8": 77, "5": 78}}})
    check(dl.path(39, 77) is None and dl.path(39, 78) == [(5, "A", 78)],
          "a learned 39/8 edge is never planned, others are: %s" % dl.path(39, 77))
    for start, row in ((5, 6), (5, 7), (8, 6), (8, 7)):
        h.cur[39] = start
        ok, why = dh.move_to(row)
        check(not ok and why.startswith("skipped"), "main menu, row %d from %d: %s" % (row, start, why))
    # a build without Leaderboards too: five rows in a stage, four in a replay; the main menu goes from 1 to 3 and back
    k = FakeGame()
    k.no_dlc, k.no_boards, k.presence, k.book = True, True, 4, "closed"
    dk = hs_menu.Driver(NoMem(), k.press, sleep=k.sleep, now=k.now, log=lambda *a: None, learned={},
                        sense=hs_api.ApiSense(k))
    for replay, guest, name in ((False, False, "Exit Game"), (False, False, "Quit Stage"), (False, True, "Exit Game"),
                                (False, True, "Quit Stage"), (True, False, "Exit Game")):
        k.replay, k.sys_rows, k.guest = replay, 4 if replay else 5, guest
        k.quits, k.msgbox, k.sys_cur, k.sys_open = 0, False, 0, True
        rows = dk.read()["rows"]
        check(rows == ["Resume Game", "Help & Options", "Achievements"] + ([] if replay else ["Quit Stage"]) +
              ["Return to Titlescreen (Exit Game)"], "no Leaderboards, replay %s: %s" % (replay, rows))
        ok, why = dk.select(name)
        if name != "Quit Stage":
            check(ok and k.msgbox and not k.quits, "no Leaderboards, guest %s, %s: %s" % (guest, name, why))
        elif guest:
            check(not ok and why.startswith("skipped") and not k.quits, "a guest can't reach Quit Stage: %s" % why)
        else:
            check(ok and k.quits == 1 and not k.sys_open, "five rows: Quit Stage closes the menu: %s" % why)
    for n, m, want in ((5, window(0, 1, 2, 6, 5, room=5), hs_menu.SYSMENU_ROWS_NO_BOARDS),
                       (4, window(0, 1, 2, 5, 0, room=5), [r for r in hs_menu.SYSMENU_ROWS_NO_BOARDS if r != "Quit Stage"])):
        got = hs_menu.sysmenu_rows_mem(m, 0, n)
        check(got == want, "START rows from memory without Leaderboards, %d rows: %s" % (n, got))
    k.presence, k.page, k.book, k.sys_open, k.msgbox = 2, 39, "open", False, False
    for start, row in ((0, 3), (3, 1), (1, 3), (3, 8), (8, 0)):
        k.cur[39] = start
        ok, why = dk.move_to(row)
        check(ok and k.cur[39] == row, "main menu without Leaderboards, %d to %d: %s" % (start, row, why))
    for start in (1, 3):
        k.cur[39] = start
        ok, why = dk.move_to(2)
        check(not ok and why.startswith("skipped"), "main menu, row 2 from %d: %s" % (start, why))
    g.msgbox, g.sys_open = True, False
    check(set(g.calls) <= {"menu.screen", "menu.char_select", "players", "stage.list", "game.build"},
          "only API reads: %s" % sorted(set(g.calls)))
    # an older build (no API 9): unreadable, never a memory read
    class Old:
        def batch(self, calls):
            return [{"error": "unknown function"} for _ in calls]
    s = hs_menu.api_screen(hs_api.ApiSense(Old()), {})
    check(s["unreadable"], "an older build without menu.screen reads as unreadable")

    class Gear(FakeGame):   # (menu.screen's cursor is null on the Defensive Gear page)
        def answers(self, calls):
            return [dict(v, page=dict(v["page"], cursor=None)) if n == "menu.screen" else v
                    for (n, _), v in zip(calls, super().answers(calls))]
    g = Gear()
    g.presence, g.page, g.book = 3, 19, "open"
    d = hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={}, sense=hs_api.ApiSense(g))
    ok, why = d.move_to(4)
    check(not ok and "cursor unknown" in why and "api_access" in why and "skipped" not in why and not g.presses,
          "a page with no cursor on the API route: unknown, not skipped, nothing pressed: %s" % why)

    class Pad:
        def close(self):
            pass
    import argparse
    import hodsense
    keep = hodsense.Pad, hodsense.pad_addr, hodsense.menu_driver
    try:
        hodsense.Pad, hodsense.pad_addr = lambda _a: Pad(), lambda _a: None
        for got, code in (((False, hs_menu.SKIPPED % 4), 3), ((False, why), 1), ((True, "cursor on row 4"), 0)):
            hodsense.menu_driver = lambda *_a, got=got: type("D", (), {"move_to": lambda _s, _r: got, "read": lambda _s: {"cursor": 4}})()
            rc = hodsense.cmd_select(argparse.Namespace(name=None, row=4, char_id=None, uuid=None, move=True, retry=False, hold=100), object())
            check(rc == code, "select --row 4 --move: code %d for %s" % (rc, got[1][:40]))
    finally:
        hodsense.Pad, hodsense.pad_addr, hodsense.menu_driver = keep
    # the online lobby: lobby chars --uuid --pick through the right column, by API reads only
    g = LobbyGame()
    d = hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={},
                       sense=hs_api.ApiSense(g))
    want = g.rows[12]["uuid"]
    ok, why = d.lobby_chars(pick=True, uuid=want)
    check(ok and g.committed and g.committed["uuid"] == want and g.page == 13,
          "lobby chars --uuid --pick: right column, Change Characters, the row by UUID (%s)" % why)
    check(g.presses.count("U") >= 2, "the column's cursor was moved up to Change Characters (%s)" % g.presses)
    ok, why = d.lobby_chars(pick=True, uuid="bbbbbbbb-0000-4000-8000-000000000000")
    check(not ok and "not a Character Select row" in why, "an unknown UUID fails: %s" % why)
    g.press("B")
    g.page, g.col_state = 13, 0   # (back on the lobby)
    ok, why = d.lobby_chars(cid=g.rows[11]["run"], pick=True)
    check(ok and g.committed["uuid"] == g.rows[11]["uuid"], "lobby chars --id on the API route: by run id (%s)" % why)
    check(set(g.calls) <= {"menu.screen", "menu.char_select", "players", "stage.list"},
          "lobby: only API reads: %s" % sorted(set(g.calls)))
    g = LobbyGame(column=False)
    d = hs_menu.Driver(NoMem(), g.press, sleep=g.sleep, now=g.now, log=lambda *a: None, learned={},
                       sense=hs_api.ApiSense(g))
    ok, why = d.lobby_chars(pick=True, uuid=want)
    check(not ok and "lobby-column" in why and g.page == 13, "a build without the page column fails cleanly: %s" % why)
    after_pick(want)
    online()
    slow_stage()
    row_past_names()
    print("test_hs_menu_api: %d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
