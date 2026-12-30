"""Game-sense drives HoD's replays on OpenHoD (T-sense-replay-menu): save the stage's replay from the results page to a
slot, open the main menu's Replay list, load a slot and play it, all through the game API (API 17: replay.state,
menu.replays, menu.screen's page state, ui.notices), never game memory.

The game's side (fork src/hod/api/model/fields.toml "API 17"; RE of title update 2, 2026-12-14):
  - the results page (type 38, sub_8241E600, state +352): state 0 waits; action 15 (X) opens the save page when the
    replay can be saved (sub_82476868: a replay object with no error flags, recording finished, and a cleared stage:
    GS+4028 == 2, which sub_82479998 writes for a clear, 1 for a time-up or a quit; seen in runs original_step_replay
    20261220-133556 and -141728); A goes on (to 39/40).
  - the replay page (types 45, 46, 47: one layout; ctor sub_8242FCA0, states sub_82430328, input sub_8242FEB0):
    45 is the Replay list (both lists, LB/RB swap them; A loads, Y deletes), 46 / 47 the save pages (list 0 / 1; A saves
    to the row: "save?" on an empty slot, "overwrite?" on a used one; B leaves, asking first unless a save was made).
    Rows 0-19 of list L are the files save:\\replay%03d.dat (in the content replay%03d; older notes' "eplay" is that
    "\\r") numbered L * 100 + row + 1 (slots 1-20 and 101-120).
  - its questions (sub_82432200 / sub_824322A0): A yes, B no; the box takes input only after its opening time, so a
    press can be dropped: a question is re-answered only while it is still open.
  - loading: A on a used row, A on "load?", then the file is read and sub_82478AE8 loads it (+10092: 0 busy, 1 done,
    -1 failed: OpenHoD's replays by UUID refuse a replay whose content is not installed this way, with a notice); done
    plays it (state 31, next page 35: the stage starts in replay mode, replay.state mode 2); failed shows the stock error
    (state 28, message 0x10022D).

ReplayDriver(sense, press) does it with re-reads after every press; press(btn) must space presses (hodsense.menu_press:
>= 1 s). `hodsense.py replay save|load|open|state` is the CLI (kits: {"hs": "replay save --slot 3"}).
"""
import json
import time

import hs_menu

RESULTS, MAIN, LIST, SAVES = 38, 39, 45, (46, 47)
REPLAY_PAGES = (LIST,) + SAVES
MAIN_REPLAY_ROW = 3          # the main menu's row that opens page 45 (hs_menu.ROWS[39], [code] 8243DEE8)
LOAD_START = 35              # the page a load's play opens (sub_82430328 state 31)
STAGE_PRESENCE = (4, 5)      # (hs_menu.PRESENCE_NAMES: in a stage)
MESSAGES = {0x100260: "load this replay?", 0x10010B: "save the replay here?", 0x10025B: "overwrite this replay?",
            0x10023F: "delete this replay?", 0x100191: "leave without saving?", 0x10022D: "the replay could not be loaded",
            0x10027B: "the replay needs a package that isn't owned", 0x100285: "the replay is from an older version"}
ASKS = ("ask_load", "ask_save", "ask_overwrite", "ask_delete", "ask_leave")


def place(slot):
    """slot (1-20, 101-120) -> (list, row)."""
    s = int(slot)
    if 1 <= s <= 20:
        return 0, s - 1
    if 101 <= s <= 120:
        return 1, s - 101
    raise ValueError("replay slot %s: 1-20 (list 0) or 101-120 (list 1)" % slot)


class ReplayDriver:
    def __init__(self, sense, press, sleep=time.sleep, now=time.monotonic, log=print):
        self.sense, self.press_fn, self.sleep, self.now, self.log = sense, press, sleep, now, log
        self.presses = []

    # -- reads
    def read(self):
        """{screen, page (type/state/cursor), rp (menu.replays or None), rs (replay.state or None)}."""
        try:
            scr, rp, rs = self.sense.batch([("menu.screen", {}), ("menu.replays", {}), ("replay.state", {})])
        except Exception as e:  # noqa: BLE001  (a closed pipe, or a build before API 17)
            return dict(screen={}, page={}, rp=None, rs=None, error="%s: %s" % (type(e).__name__, e))
        scr = scr if isinstance(scr, dict) else {}
        return dict(screen=scr, page=scr.get("page") or {}, rp=rp if isinstance(rp, dict) else None,
                    rs=rs if isinstance(rs, dict) else None)

    def notices(self, since=0):
        try:
            r = self.sense.batch([("ui.notices", {"since": int(since)})])[0]
        except Exception:  # noqa: BLE001
            r = None
        return r if isinstance(r, dict) else {"seq": 0, "notices": []}

    @staticmethod
    def ptype(s):
        return s["page"].get("type")

    @staticmethod
    def sname(s):
        return (s["rp"] or {}).get("state_name")

    def load_sign(self, s):
        """(a stage loads now, what changes while it does), for hs_menu.LoadClock."""
        try:
            st = (self.sense.batch([("stage.manager", None)])[0] or {}).get("state")
        except Exception:  # noqa: BLE001  (the game is gone: no load)
            return False, None
        return self.ptype(s) in hs_menu.LOAD_PAGES or st in hs_menu.MGR_LOADING, (self.ptype(s), st)

    def stage_result(self):
        """The last stage's result (1 cleared, -1 time-up, -2 quit), or None when it can't be read."""
        try:
            r = (self.sense.batch([("stage.manager", None)])[0] or {}).get("result")
        except Exception:  # noqa: BLE001
            return None
        return r if isinstance(r, int) else None

    def press(self, btn):
        self.presses.append(btn)
        self.press_fn(btn)

    def wait(self, cond, timeout):
        """Re-read until cond(s); the read or None at the timeout."""
        end = self.now() + timeout
        while True:
            s = self.read()
            if cond(s):
                return s
            if self.now() >= end:
                return None
            self.sleep(0.1)

    def press_until(self, btn, cond, tries=3, wait=4.0, still=None):
        """Press btn until cond(s); a press is repeated only while still(s) (the press was dropped: nothing moved)."""
        for _ in range(tries):
            self.press(btn)
            s = self.wait(cond, wait)
            if s is not None:
                return s
            s = self.read()
            if still is not None and not still(s):
                return None   # (something else happened: never press again on top of it)
        return None

    def describe(self, s):
        rp = s["rp"] or {}
        d = rp.get("dialog") or {}
        msg = d.get("message")
        return "page %s state %s %s list %s cursor %s slot %s dialog %s error %s/%s" % (
            self.ptype(s), s["page"].get("state"), rp.get("state_name"), rp.get("list"), rp.get("cursor"),
            rp.get("slot"), (MESSAGES.get(msg, "0x%X" % msg) if isinstance(msg, int) else None),
            rp.get("error_code"), ("0x%X" % rp["error_message"]) if isinstance(rp.get("error_message"), int) else None)

    # -- the list
    def settle_list(self, timeout=30.0):
        """Wait for the replay page's list (the storage scan done); (s, why) with s None on an error or the timeout."""
        s = self.wait(lambda s: self.sname(s) in ("list", "error") or self.ptype(s) not in REPLAY_PAGES, timeout)
        if s is None:
            return None, "the replay page's list did not come in %.0f s (%s)" % (timeout, self.describe(self.read()))
        if self.ptype(s) not in REPLAY_PAGES:
            return None, "left the replay page (%s)" % self.describe(s)
        if self.sname(s) == "error":
            return None, "the replay page shows an error (%s)" % self.describe(s)
        return s, "list"

    def to_list(self, want):
        """Page 45: LB/RB until the shown list is `want` (the save pages show one list only)."""
        s = self.read()
        if (s["rp"] or {}).get("list") == want:
            return s, "list %d" % want
        if self.ptype(s) != LIST:
            return None, "page %s shows list %s only (slot of list %d)" % (self.ptype(s), (s["rp"] or {}).get("list"),
                                                                           want)
        for btn in (("RB", "LB") if want == 1 else ("LB", "RB")):   # ([code] actions 8 / 7; the pad's binding is read)
            n = self.press_until(btn, lambda s: (s["rp"] or {}).get("list") == want, tries=2,
                                 still=lambda s: (s["rp"] or {}).get("list") != want and self.sname(s) == "list")
            if n is not None:
                return n, "list %d (%s)" % (want, btn)
        return None, "LB/RB did not show list %d (%s)" % (want, self.describe(self.read()))

    def to_row(self, row, tries=40):
        s = self.read()
        drops = 0
        for _ in range(tries):
            cur = (s["rp"] or {}).get("cursor")
            if not isinstance(cur, int):
                return None, "no cursor (%s)" % self.describe(s)
            if cur == row:
                return s, "row %d" % row
            btn = "D" if row > cur else "U"
            self.press(btn)
            n = self.wait(lambda x: (x["rp"] or {}).get("cursor") != cur or self.sname(x) != "list", 2.0)
            if n is None or self.sname(n) != "list":
                drops += 1
                if n is not None or drops >= 3:
                    return None, "the cursor did not move to row %d (%s)" % (row, self.describe(n or self.read()))
                continue
            s, drops = n, 0
        return None, "row %d not reached in %d presses" % (row, tries)

    def answer_yes(self, asks, timeout=60.0):
        """A on the open question until it closes (the box's opening time can drop a press). The replay page may be gone
        by the first read: a small replay loads in a few frames and the stage's load page (35) is up (run
        original_step_replay_20261220-141728: "the question stayed open" on page 36, and the replay played)."""
        n = self.press_until("A", lambda s: "error" not in s and self.sname(s) not in asks and
                             (s["rp"] is not None or self.ptype(s) not in REPLAY_PAGES), tries=4, wait=3.0,
                             still=lambda s: self.sname(s) in asks)
        if n is None:
            return None, "the question stayed open (%s)" % self.describe(self.read())
        return n, "answered yes"

    # -- save (results page -> save page -> slot)
    def save(self, slot, leave=True, open_timeout=8.0):
        """(ok, why, info): the stage's replay into `slot` from the results page (38) or a save page (46/47)."""
        want_list, row = place(slot)
        s = self.read()
        if self.ptype(s) == RESULTS:
            rs = s["rs"] or {}
            if not rs:
                return False, "no replay object (replay.state null): nothing was recorded", dict(read=s)
            if rs.get("errors") or rs.get("finished") is False:
                return False, "the replay can't be saved: errors %s, finished %s" % (rs.get("errors"), rs.get("finished")), \
                    dict(read=s)
            res = self.stage_result()
            if res is not None and res < 0:   # (-1 the time-up, -2 Quit Stage: the game ignores X then)
                return False, "the stage was not cleared (result %d): the game saves the replay of a cleared stage only" \
                    % res, dict(read=s)
            if s["page"].get("state") not in (0, None):
                return False, "the results page is past its first state (%s): X only works there" % s["page"].get("state"), \
                    dict(read=s)
            n = self.press_until("X", lambda s: self.ptype(s) in SAVES, tries=2, wait=open_timeout,
                                 still=lambda s: self.ptype(s) == RESULTS and s["page"].get("state") == 0)
            if n is None:
                return False, "X on the results page did not open a save page (%s)" % self.describe(self.read()), {}
            s = n
        if self.ptype(s) not in SAVES:
            return False, "not on the results page (38) or a save page (46/47): %s" % self.describe(s), dict(read=s)
        s, why = self.settle_list()
        if s is None:
            return False, why, {}
        if s["rp"].get("list") != want_list:
            return False, "slot %d is in list %d; this save page (%s) shows list %s" % (
                int(slot), want_list, self.ptype(s), s["rp"].get("list")), dict(rp=s["rp"])
        s, why = self.to_row(row)
        if s is None:
            return False, why, {}
        before = s["rp"]["rows"][row].get("present")
        n = self.press_until("A", lambda s: self.sname(s) in ("ask_save", "ask_overwrite", "error"), tries=2,
                             still=lambda s: self.sname(s) == "list")
        if n is None or self.sname(n) == "error":
            return False, "A on row %d asked nothing (%s)" % (row, self.describe(n or self.read())), {}
        asked = self.sname(n)
        n, why = self.answer_yes(("ask_save", "ask_overwrite"))
        if n is None:
            return False, why, {}
        n = self.wait(lambda s: self.sname(s) in ("list", "error") and (s["rp"] or {}).get("saved") or
                      self.sname(s) == "error", 60.0)
        if n is None or self.sname(n) == "error":
            return False, "the write did not end in the list with saved set (%s)" % self.describe(n or self.read()), {}
        got = (n["rp"]["rows"] or [{}] * 20)[row]
        info = dict(slot=int(slot), list=want_list, row=row, asked=asked, overwrote=bool(before), row_after=got)
        if not got.get("present"):
            return False, "slot %d still empty after the write (%s)" % (int(slot), self.describe(n)), info
        if leave:
            m = self.press_until("B", lambda s: self.ptype(s) not in SAVES, tries=2, wait=6.0,
                                 still=lambda s: self.ptype(s) in SAVES and self.sname(s) == "list")
            if m is None:
                return False, "saved, but B did not leave the save page (%s)" % self.describe(self.read()), info
            info["left_to"] = self.ptype(m)
        return True, "saved to slot %d (%s, row %d of list %d)" % (int(slot), asked, row, want_list), info

    # -- the Replay list
    def open_list(self):
        """(s, why): the main menu (39) -> its Replay row -> page 45."""
        s = self.read()
        if self.ptype(s) == LIST:
            return s, "on the Replay list"
        if self.ptype(s) != MAIN:
            return None, "open the Replay list from the main menu (39); now %s" % self.describe(s)
        for _ in range(12):
            cur = s["page"].get("cursor")
            if not isinstance(cur, int):
                return None, "the main menu's cursor is unknown"
            if cur == MAIN_REPLAY_ROW:
                break
            btn = "D" if MAIN_REPLAY_ROW > cur else "U"
            self.press(btn)
            n = self.wait(lambda x: x["page"].get("cursor") != cur or self.ptype(x) != MAIN, 2.0)
            if n is not None and self.ptype(n) != MAIN:
                return None, "left the main menu while moving to the Replay row (%s)" % self.describe(n)
            s = n or self.read()
        else:
            return None, "the main menu's Replay row %d not reached" % MAIN_REPLAY_ROW
        n = self.press_until("A", lambda s: self.ptype(s) == LIST, tries=2, wait=6.0,
                             still=lambda s: self.ptype(s) == MAIN)
        if n is None:
            return None, "A on the main menu's row %d did not open the Replay list (%s)" % (MAIN_REPLAY_ROW,
                                                                                         self.describe(self.read()))
        return n, "opened the Replay list"

    def load(self, slot, expect="play", stage_timeout=90.0, close_error=True):
        """(ok, why, info): load `slot` from the Replay list and play it. expect "play" (the stage starts with the replay
        in mode 2) or "refused" (the load fails: load state -1, the stock error; info["notices"] has the overlay's
        words). From the main menu (39) or the list (45)."""
        want_list, row = place(slot)
        s, why = self.open_list()
        if s is None:
            return False, why, {}
        s, why = self.settle_list()
        if s is None:
            return False, why, {}
        s, why = self.to_list(want_list)
        if s is None:
            return False, why, {}
        s, why = self.to_row(row)
        if s is None:
            return False, why, {}
        entry = s["rp"]["rows"][row]
        info = dict(slot=int(slot), list=want_list, row=row, entry=entry)
        if not entry.get("present"):
            return False, "slot %d is empty" % int(slot), info
        mark = self.notices().get("seq", 0)
        n = self.press_until("A", lambda s: self.sname(s) in ("ask_load", "error"), tries=2,
                             still=lambda s: self.sname(s) == "list")
        if n is None:
            return False, "A on row %d asked nothing (%s)" % (row, self.describe(self.read())), info
        if self.sname(n) == "ask_load":
            n, why = self.answer_yes(("ask_load",))
            if n is None:
                return False, why, info
            n = self.wait(lambda s: self.sname(s) in ("play", "error", "leave") or self.ptype(s) not in REPLAY_PAGES,
                          60.0)
            if n is None:
                return False, "the load did not end in 60 s (%s)" % self.describe(self.read()), info
        info["load_state"] = (n["rs"] or {}).get("load_state")
        info["notices"] = self.notices(mark).get("notices", [])
        if self.sname(n) == "error":
            rp = n["rp"] or {}
            info.update(result="refused", error_code=rp.get("error_code"), error_message=rp.get("error_message"))
            if close_error:   # (the error box: B closes it, back to the list)
                self.press_until("B", lambda s: self.sname(s) == "list", tries=2, wait=4.0,
                                 still=lambda s: self.sname(s) == "error")
            text = "; ".join(x.get("text", "") for x in info["notices"]) or "no notice"
            ok = expect == "refused"
            return ok, "slot %d refused (load state %s, message %s; %s)" % (
                int(slot), info["load_state"], MESSAGES.get(rp.get("error_message"), rp.get("error_message")), text), info
        info["result"] = "play"
        clock = hs_menu.LoadClock(self.now, stage_timeout)   # (the seconds a stage loads don't count)
        while True:
            st = self.read()
            if st["screen"].get("presence") in STAGE_PRESENCE and (st["rs"] or {}).get("mode") == 2:
                break
            if clock.over(*self.load_sign(st)):
                st = None
                break
            self.sleep(0.1)
        if st is None:
            return False, "the replay's stage did not start in replay mode in %s (%s; replay %s)" % (
                clock.text(), self.describe(self.read()), json.dumps(self.read()["rs"])[:300]), info
        info["replay"] = st["rs"]
        ok = expect == "play"
        return ok, "slot %d plays (mode 2, character %s, chapter %s)" % (
            int(slot), ((st["rs"].get("header") or {}).get("profile") or {}).get("character"),
            replay_chapter(st["rs"])), info


def replay_chapter(rs):
    """The chapter of replay.state's header, whole: past 255 the profile's byte is 1 and the header's own word has it."""
    h = (rs or {}).get("header") or {}
    whole = h.get("chapter")
    return whole if isinstance(whole, int) and whole > 0xFF else (h.get("profile") or {}).get("chapter")


def add_parser(sub):
    s = sub.add_parser("replay", help="OpenHoD replays through the game API (API 17): state | save --slot N | "
                                      "open | load --slot N [--expect play|refused]")
    s.add_argument("what", choices=["state", "save", "open", "load"])
    s.add_argument("--slot", type=int, default=None, help="1-20 (list 0) or 101-120 (list 1): save:\\replay%%03d.dat")
    s.add_argument("--expect", choices=["play", "refused"], default="play")
    s.add_argument("--stay", action="store_true", help="save: stay on the save page after the write (no B)")
    s.add_argument("--timeout", type=float, default=90.0, help="load: seconds for the replay's stage to start, without the time it loads")
    s.add_argument("--hold", type=int, default=100, help="ms each press is held (hodsense.menu_press)")


def run(args, sn, press):
    """The CLI: prints PASS/FAIL and a 'replay {json}' line; rc 0 when the step did what was asked."""
    d = ReplayDriver(sn, press)
    if args.what == "state":
        s = d.read()
        print("replay " + json.dumps(dict(page=s["page"], rp=s["rp"], rs=s["rs"], notices=d.notices())))
        return 0 if "error" not in s else 1
    if args.what in ("save", "load") and args.slot is None:
        raise SystemExit("replay %s needs --slot N" % args.what)
    if args.slot is not None:
        try:
            place(args.slot)
        except ValueError as e:
            raise SystemExit("replay %s: %s" % (args.what, e))
    if args.what == "open":
        s, why = d.open_list()
        ok, info = s is not None, {}
    elif args.what == "save":
        ok, why, info = d.save(args.slot, leave=not args.stay)
    else:
        ok, why, info = d.load(args.slot, expect=args.expect, stage_timeout=args.timeout)
    print(("PASS" if ok else "FAIL") + " replay %s: %s" % (args.what, why))
    print("replay " + json.dumps(dict(info, presses=d.presses), default=str))
    return 0 if ok else 1
