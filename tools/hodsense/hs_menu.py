"""hodsense part 5: menus. Which screen is up, the open page, its cursor and row names; goto a screen and select a row
by name with a background ViGEm pad, re-reading the cursor after every press (presses >= 1.0 s apart, dropped presses
retried). Reads only; never takes window focus.

  hodsense.py ui [--watch S]          screen, book page, cursor, rows; --watch prints each change for S seconds
  hodsense.py ui learn                press Down then Up on the open page; finds the cursor word -> menus.json
  hodsense.py goto SCREEN             title, main, single, character, stage (and page numbers): PASS/FAIL line
  hodsense.py select NAME [--row N]   on the open page: move to the row named NAME (or N) and press A
  hodsense.py ui --selftest           offline: a simulated menu book driven through goto/select/learn

Facts (tags as in hodsense.py; [code] = read in the recompiled code, this session's scans are in
work/hodsense_1206/HANDOVER.md "Part 5 facts"):
- book = *(*(0x8291D954)) [data, FAST_PLAY §7 game-checked]; +832 active slot 0-3, page = *(book + 800 + 8*slot)
  [code 82417A60: lwzx (slot+100)*8]; +916 state 3 closed 4 opening 5 open 6 closing [code]; the book calls
  page vtable+12 every frame [code 82417A60].
- page +128 type, +136 next type, +140 direction, +153 done, +156 page data [code]. Every page update handler starts
  `lwz r3,156(r3)` (a thunk), so cursors are words of the page data [code: 104 thunks scanned].
- cursor per handler: the word the handler steps by +-1 after reading up/down [code scan]; which thunk is vtable+12
  of which page type is [guess] except the ones marked.
"""
import json
import os
import struct
import sys
import time

import hodsense as hs

UI_PTR = 0x8291D954          # *(*(UI_PTR)) = the menu book [data]
MSGBOX = 0x8291D8EC          # *(MSGBOX) + 40 == -2 while a message box is open [code+proxy]
PRESENCE = hs.GAME_STATE + 0x1013   # u8 [code FAST_PLAY 2.2; data play_chapter/desync]
CHAR_TABLE = 0x8291D968      # -> object; +4/+8 808-byte records, +0 id [code+proxy roster.h]
STAGE_MGR = 0x8291D9C8       # -> stage manager; +0xCC/+0xD0 stage list (entry +0 chapter, +0x10 -> name) [data]
LEARNED = os.path.join(hs.NOTES, "menus.json")

PRESENCE_NAMES = {0: "title", 2: "main menu", 3: "single player", 4: "stage", 5: "stage (5)",
                  6: "chapter select", 7: "lobby"}           # [code FAST_PLAY 2.2]; 4 = the whole SP stage [live 12-06]
# START system menu in a stage: not a book page (the book stays closed and the stage clock runs). One heap object,
# vtable 0x821F4470, made with the stage and kept while closed: +0x0C 3 open / 2 closed, +0x70 cursor, +0x7C rows
# [live 2026-12-06: a heap diff over D,D,U,U found +0x70; the vtable was the only one in the heap]. No global points
# to it (it hangs in the task trees), so it is found by a heap scan for the vtable once, then the address is checked.
SYSMENU_VT = 0x821F4470
SYSMENU_ROWS = ["Resume Game", "Help & Options", "Achievements", "Leaderboards", "Download Content", "Exit Game"]
# OpenHoD with Quit Stage (feature quit-stage): seven rows, the exit row renamed. Its name here has the old one in it, so
# `select "Exit Game"` finds it on every build. An online guest's cursor jumps over Quit Stage (move_to: "skipped").
SYSMENU_ROWS_QUIT = SYSMENU_ROWS[:-1] + ["Quit Stage", "Return to Titlescreen (Exit Game)"]
# OpenHoD without Download Content (feature no-download-content): six rows in a stage, five in a replay (no Quit Stage).
# Six are the game's own six too, so the count alone doesn't name them: the feature (api_screen) or the row actions
# the window keeps after the game's 140 bytes (screen; fork src/hod/ports/sysmenu.h: +140 the room n, +144 n labels,
# n red copies, n actions) do.
SYSMENU_NO_DLC = "no-download-content"
SYSMENU_ROWS_NO_DLC = [r for r in SYSMENU_ROWS_QUIT if r != "Download Content"]
# OpenHoD without Leaderboards too (feature no-leaderboards): five rows in a stage, four in a replay.
SYSMENU_NO_BOARDS = "no-leaderboards"
SYSMENU_ROWS_NO_BOARDS = [r for r in SYSMENU_ROWS_NO_DLC if r != "Leaderboards"]
SYSMENU_ACTIONS = SYSMENU_ROWS[:-1] + ["Return to Titlescreen (Exit Game)", "Quit Stage"]   # (sysmenu.h Action)
HEAP = (0x40000000, 0xA0000000)


def sysmenu_rows(n, no_dlc=False, no_boards=False):
    """The START system menu's row names by its row count; no_dlc, no_boards: a build with the feature no-download-content,
    no-leaderboards (which has the other one too)."""
    if no_dlc or no_boards:
        stage = SYSMENU_ROWS_NO_BOARDS if no_boards else SYSMENU_ROWS_NO_DLC
        tables = (stage, [r for r in stage if r != "Quit Stage"])
    else:
        tables = (SYSMENU_ROWS, SYSMENU_ROWS_QUIT)
    for names in tables:
        if n == len(names):
            return list(names)
    return ["row %d" % i for i in range(max(0, min(n, 32)))]


def sysmenu_rows_mem(mem, addr, n):
    """The row names of the window at addr by the actions OpenHoD keeps after it; by the count on a build without."""
    room = mem.u32(addr + 140)
    if 0 < n <= room <= 32:
        acts = [mem.u32(addr + 144 + 8 * room + 4 * i) for i in range(n)]
        if acts[0] == 0 and len(set(acts)) == n and all(a < len(SYSMENU_ACTIONS) for a in acts):
            return [SYSMENU_ACTIONS[a] for a in acts]
    return sysmenu_rows(n)


def _rows_gone(sense):
    """(no_dlc, no_boards): whether the game behind this sense lists no-download-content and no-leaderboards (asked once
    per API client)."""
    client = getattr(sense, "api", None)
    was = getattr(sense, "_rows_gone", None)
    if was is None or was[0] is not client:
        try:
            got = sense.batch([("game.build", {})])[0]
        except Exception:  # noqa: BLE001  (as in api_screen: a closed pipe; asked again at the next read)
            return False, False
        if not isinstance(got, dict):
            return False, False
        has = got.get("features") or []
        was = (getattr(sense, "api", None), (SYSMENU_NO_DLC in has, SYSMENU_NO_BOARDS in has))
        sense._rows_gone = was
    return was[1]


_SYSMENU = {}      # id(reader) -> (address or None, time of the last scan)
# The game's window classes: every caller of the window base ctor 825A83C8 [code, 2026-12-06 scan of the recompiled
# exe], by the vtable its own ctor stores at +0, with where the object is kept. Windows are registered with the window
# manager 825A6818 and found again by handle through 825A6AF8. The chat wheel (BACK in a stage) is one of these or a
# sibling: not known which ([guess]); `ui learn-chat` finds it live (the word that flips on BACK and back on B).
WINDOW_VTS = {
    0x821F4470: "START system menu (ctor 825AB0B0, HUD+184) [code+live]",
    0x821F430C: "stage HUD object (ctor 82592B18) [code]",
    0x821F451C: "player window at entity+2964 (ctor 82445D78; moved by 82446AD8/824476B8) [code]",
    0x821F44E0: "player window at entity+2972 (ctor 82445D78; net messages 260/261/275/278 use it) [code]",
    0x821F4340: "window (ctor 8244F0E8 family) [code]", 0x821F476C: "window (ctor 824797F0) [code]",
    0x821F407C: "window (ctor 8259FEC0) [code]", 0x821F4128: "window (ctor 825A2398) [code]",
    0x821F4294: "window (ctor 825A2A60) [code]", 0x821F435C: "window (ctor 825A7B08) [code]",
    0x821F4378: "window (ctor 825A7B08, second) [code]", 0x821F4414: "window (ctor 825A8570) [code]",
    0x821F4610: "window (ctor 825AE9E0) [code]", 0x821F4690: "window (ctor 825B09C0) [code]",
    0x821F46E8: "window (ctor 825B1ED0) [code]",
}
WINDOW_WORDS = 64          # (words read per window object for learn-chat's diff: +0x00..+0xFC)
_CHAT = {}         # id(reader) -> (address or None, time of the last scan)
BOOK_STATES = {3: "closed", 4: "opening", 5: "open", 6: "closing"}
CHARACTERS = ["Soma", "Alucard", "Jonathan", "Julius", "Richter", "Shanoa", "Charlotte", "Yoko", "Maria", "Simon",
              "Getsu Fuma", "Seat 12", "Seat 13", "Seat 14", "Seat 15", "Seat 16"]   # id - 1 [data dev_unlock_lib]

# page types by number [code factory 82417E48 jump table + callers; names marked [guess] are inferred]
PAGE_TYPES = {
    2: ("multiplayer", "[code]"), 12: ("host lobby", "[code]"), 13: ("joined lobby", "[code]"),
    15: ("chapter select", "[code] sets presence 6"), 20: ("martial arts", "[code]"),
    30: ("character select", "[code] SP row 0 + ctor 824115A8"), 34: ("loading (start)", "[code]"),
    35: ("loading (start, joined)", "[code]"), 37: ("after the stage", "[code] SP controller state 5"),
    39: ("main menu", "[data]"), 40: ("single player", "[data]"), 60: ("shop", "[guess] ctor 82438580"),
    61: ("shop", "[guess] ctor 82438580"),
    32: ("chapter select", "[live 12-06] SP row 1: 'Select a Chapter', rows = the stage list"),
    17: ("gear and status", "[live 12-06] SP row 2: 'Change your weapons and magic'"),
    18: ("offensive gear", "[code] Gear row 0"), 19: ("defensive gear", "[code] Gear row 1"),
    59: ("shop entry", "[live 12-06] SP row 3: Buy / Sell / Exit Shop"),
    25: ("monster compendium", "[code+live 12-08] Gear row 3; hs_comp.py"), 26: ("monster entry", "[code+live 12-09] 823F7978; hs_comp.py"),
    28: ("page turn", "[code] 823FA5A8 animation list -> entry (hs_comp.py)"), 27: ("page turn", "[code] 823FA5A8 entry -> list"),
}
# page update thunk (vtable+12) -> (handler body, cursor offset in page data, name, tag)
HANDLERS = {
    0x8243DB80: (0x8243DEE8, 96, "main menu", "[code] switch on +96, rows 0-8"),
    0x8243CCF8: (0x8243CE40, 80, "single player", "[data] cursor game-checked (FAST_PLAY sec. 7)"),
    0x82411588: (0x82411980, 312, "character select", "[code]+[proxy] roster game-tested"),
    0x823EC678: (0x823EC8C8, 180, "martial arts", "[code]+[proxy] features.h 0xB4"),
    0x824071E0: (0x824077B8, 92, "host lobby", "[code] FAST_PLAY 2.4"),
    0x82405750: (0x82405AD0, 92, "joined lobby", "[code]"),
    0x82409FC8: (0x8240A1F0, 60, "chapter select", "[guess] ctor proximity; +64 also stepped"),
    0x82409500: (0x824095F0, 56, "multiplayer", "[code] rows: ROWS"),
    0x824384C0: (0x824392D8, None, "shop", "[guess] shop: cursor (90 + tab) * 4 [docs SHOP_RE]"),
    # (the equipment pages' next-row steps 823F4BE0 and 823E6A78 count these words modulo 8 and 7 and step over a row whose
    #  slot the character can't change; the item list's 823EBDE0 steps its slot, data+348, through 15: ITEM_LIST_TYPE)
    0x823F3370: (0x823F3498, 200, "offensive gear", "[code] 823F4BE0 + [learned]"),
    0x823E55C0: (0x823E56E8, 192, "defensive gear", "[code] 823E6A78 + [learned]"),
    0x823E6D08: (0x823E6EB0, 128, "", "[code] scan"), 0x823ED800: (0x823EDAA8, 280, "gear and status", "[code] scan + [live] learn 12-06"),
    0x823EF768: (0x823F0158, 252, "", "[code] scan; +256/+260 also stepped"),
    0x823F4F18: (0x823F5108, 444, "", "[code] scan"), 0x823F95A8: (0x823F9790, 92, "", "[code] scan"),
    0x823FB130: (0x823FB310, 208, "", "[code] scan"), 0x82403390: (0x82403560, 128, "", "[code] scan"),
    0x82404660: (0x824047A0, 92, "", "[code] scan"), 0x8240D798: (0x8240DBD8, 68, "", "[code] scan"),
    0x82414178: (0x82414908, 92, "chapter select", "[code] scan + [live] learn 12-06"),
    0x823F7540: (0x823F7978, None, "monster entry", "[code] type 26, hs_comp.py"),
    0x824368B8: (None, 88, "shop entry", "[live] learn 12-06"), 0x82422F48: (0x824230B0, 20, "", "[code] scan"),
    0x82423A10: (0x82423C10, 92, "", "[code] scan"), 0x82426EB0: (0x82427100, 68, "", "[code] scan"),
    0x82428D38: (0x82428E28, 68, "", "[code] scan"), 0x82429918: (0x82429D30, 168, "", "[code] scan"),
    0x8242CC68: (0x8242CFA8, 52, "", "[code] scan"), 0x8242D9F8: (0x8242DDF0, 116, "", "[code] scan; +120 too"),
    0x8242F1C0: (0x8242F3C8, 56, "", "[code] scan"),
}
# rows: page type -> [(name, page type the row opens or None)] [code: 8243DEE8 / 8243CE40 switch targets]
ROWS = {
    # main menu [shot of 2026-12-20, texts of 8243EAD0]; OpenHoD with no-download-content has no rows 6 and 7, the rest
    # keep their numbers: the cursor jumps from 5 to 8 (move_to: "skipped"). With no-leaderboards no row 2 either: 1 to 3
    39: [("Single Player", 40), ("Multiplayer", 2), ("Leaderboards", 48), ("Replays", 45), ("Achievements", None),
         ("Help & Options", 52), ("Storage Device", None), ("Download Content", None), ("Exit Game", None)],
    # Multiplayer: OpenHoD with no-live-party. Before it (and in the original) a third row, "Xbox LIVE Party", which did
    # nothing: the cursor on it reads as no row
    2: [("Co-op Mode", 3), ("Survival Mode", 3)],                                              # [code 824095F0]
    40: [("Character", 30), ("Chapter", 32), ("Gear", 17), ("Shop", 59), ("Start the Game", 34)],   # [live 12-06]
    17: [(n, None) for n in ("Offensive Gear", "Defensive Gear", "Martial Arts", "Monster Compendium",
                             "Item Compendium", "Controller Settings", "Sound Settings", "Window Settings",
                             "Screen Settings", "Camera Settings")],                           # [live 12-06 shot]
    59: [("Buy", None), ("Sell", None), ("Exit Shop", 40)],                                    # [live 12-06 shot]
    # Offensive Gear (page 18): slots 0, 1, 12, 13, 8-11 [code 823E49A8]
    18: [(n, 24) for n in ("X", "Y", "RB", "Enchanted", "B", "Up + B", "Forward + B", "Down + B")],
    # Defensive Gear (page 19, handler 823E55C0, 7 rows learned): the slot icons top to bottom [live 12-07 shot icn_def,
    # Soma: hat, shirt, boot, cloak, ring 1, ring 2, flask]; A on a slot opens the item list (ITEM_LIST_TYPE 24)
    19: [(n, 24) for n in ("Head", "Body", "Legs", "Cloak", "Accessory 1", "Accessory 2", "Item")],
}
# 40: [code 8243CE40]; 32/17/59: [live 12-06 B -> page 40]; 2: through 16 (PASSING_PAGES); Help & Options 52: [code
# 82427100; live 12-26], in a stage B there ends the menu instead; Settings 56: [settings_page_update.inc; live 12-26].
# Pages 21 to 23, 25, 57 and 58 go back to the page that opened them, Gear (17, as menus.json has it) or Settings / Help
# & Options [controls_page_update.inc]: goto looks where B led
BACK = {40: 39, 32: 40, 17: 40, 59: 40, 2: 39, 52: 39, 56: 52}
# Rows whose message box's Yes closes the game: never an edge. Main menu Exit Game (39 row 8): state 4's Yes calls
# sub_82655A70("XLAUNCH_KEYWORD_DASH_ARCADE", 0) = XLaunchNewImage to the dashboard -> XamLoaderLaunchTitle(NULL)
# -> TerminateTitle [code 8243E0B4, 82655A70; rexglue-sdk xam_info.cpp XamLoaderLaunchTitle_entry].
QUIT_ROWS = {39: 8}
# The main menu's own box: B on page 39 opens it (text 609, kind 2, next state 5), and Live-only rows and notices use it
# too. It lives in the page's data, not in MSGBOX: +100 the page's state (3 = the box is up), +108 the box, +112 the
# state after it; *(box): +0 text id, +24 kind (1: A only; 2: A yes, B no; 3: B only). A on the exit box leads to the
# title, B closes it; it has no cursor and U / D do nothing meanwhile [code 8243DEE8, 8243EFC8, 823DDC70; the A seen
# live 12-22 online_chars GP1].
MAIN_PAGE, MAIN_BOX_STATE, MAIN_EXIT_NEXT = 39, 3, 5
# Page 16: B on Multiplayer (2) opens it, and after about 0.6 s it goes on to 39 by itself (a wait page: at least
# 0.56 s, longer while a save runs) [code 824095F0, 82410FD8, 82410F30; live learn_20261206-191429 LK1]
PASSING_PAGES = (16,)
NO_MENU_TITLE = ("no known way up to the main menu from here, whose exit box (B, then A) leads to the title; from a "
                 "stage use its START menu's Exit Game + A")
ALIASES = {"main": 39, "main-menu": 39, "menu": 39, "single": 40, "single-player": 40, "sp": 40,
           "character": 30, "character-select": 30, "chars": 30, "chapter": 32, "chapter-select": 32,
           "gear": 17, "equipment": 17, "offensive-gear": 18, "defensive-gear": 19, "shop": 59, "stage": "stage", "title": "title",
           "system": "system", "pause": "system", "start-menu": "system"}


def _reader(m):
    while hasattr(m, "inner"):          # (ctrlmem.Recorder)
        m = m.inner
    return m


def find_vtable(m, vt, lo=HEAP[0], hi=HEAP[1], ok=None):
    """Guest address of the first 4-aligned word == vt in [lo, hi) for which ok(address) holds (live: committed
    pages; images: their blocks)."""
    return next((a for a, _ in scan_vtables(m, [vt], lo, hi) if ok is None or ok(a)), None)


def scan_vtables(m, vts, lo=HEAP[0], hi=HEAP[1]):
    """Every 4-aligned word in [lo, hi) equal to one of vts: yields (guest address, vt)."""
    import re
    m = _reader(m)
    pats = {struct.pack(">I", v): v for v in vts}
    rx = re.compile(b"(?=(" + b"|".join(re.escape(p) for p in pats) + b"))", re.S)
    for a, n in _spans(m, lo, hi):
        for off in range(0, n, 1 << 24):
            d = m.read(a + off, min(1 << 24, n - off))
            if not d:
                continue
            if len(pats) == 1:       # (one vtable: bytes.find is much faster than the regex)
                (pat, vt), = pats.items()
                i = d.find(pat)
                while i >= 0:
                    if (a + off + i) % 4 == 0:
                        yield a + off + i, vt
                    i = d.find(pat, i + 1)
                continue
            for mt in rx.finditer(d):
                if (a + off + mt.start()) % 4 == 0:
                    yield a + off + mt.start(), pats[mt.group(1)]


def _spans(m, lo, hi):
    """[(guest address, length)] of readable memory in [lo, hi): live committed pages, or an image's blocks."""
    if hasattr(m, "h") and hasattr(m, "k"):
        import ctypes
        import ctypes.wintypes as wt

        class MBI(ctypes.Structure):
            _fields_ = [("BaseAddress", ctypes.c_uint64), ("AllocationBase", ctypes.c_uint64),
                        ("AllocationProtect", wt.DWORD), ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_uint64),
                        ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]
        vq = m.k.VirtualQueryEx
        vq.argtypes = [wt.HANDLE, ctypes.c_uint64, ctypes.POINTER(MBI), ctypes.c_size_t]
        base = m.find()
        if base is None:   # (the game is still loading, or has ended: nothing to search)
            return []
        spans, a = [], base + lo
        while a < base + hi:
            mb = MBI()
            if not vq(m.h, a, ctypes.byref(mb), ctypes.sizeof(mb)):
                break
            end = min(mb.BaseAddress + mb.RegionSize, base + hi)
            if mb.State == 0x1000 and mb.Protect in (0x02, 0x04, 0x08, 0x20, 0x40, 0x80) and end > a:
                spans.append((a - base, end - a))
            a = mb.BaseAddress + mb.RegionSize
    else:
        spans = [(a, len(d)) for a, d in sorted(getattr(m, "blocks", {}).items()) if lo <= a < hi]
    return spans


SKIPPED = "skipped: the cursor jumps over row %d (the game leaves it out here)"
TEXT_RANGE = (0x00010000, 0xFFFF0000)


def find_text(m, text, lo=TEXT_RANGE[0], hi=TEXT_RANGE[1], cap=32):
    """Where a text sits in guest memory: {"text", "ascii", "u16be", "u16le", "count", "addrs": [(guest address,
    encoding)] (first `cap`)}. The game copies every text it shows into a buffer its caller owns (823DC188(buffer, 256,
    id), BEHAVIOUR_API_SPEC v0.33), so a name the game is showing sits in its memory in one of these forms; a count
    before and after an action says whether the game took the text up [kit `read text`]."""
    m = _reader(m)
    pats = {"ascii": text.encode("latin-1"), "u16be": text.encode("utf-16-be"), "u16le": text.encode("utf-16-le")}
    out = {"text": text, "ascii": 0, "u16be": 0, "u16le": 0, "addrs": []}
    chunk, over = 1 << 24, max(len(p) for p in pats.values()) - 1
    for a, n in _spans(m, lo, hi):
        for off in range(0, n, chunk):
            d = m.read(a + off, min(chunk + over, n - off))
            if not d:
                continue
            for enc, pat in pats.items():
                i = d.find(pat)
                while 0 <= i < chunk:
                    out[enc] += 1
                    if len(out["addrs"]) < cap:
                        out["addrs"].append((a + off + i, enc))
                    i = d.find(pat, i + 1)
    out["count"] = out["ascii"] + out["u16be"] + out["u16le"]
    return out


PROMPT_VT = 0x821F40E4   # (the on-screen button prompt, ctor 825A0E88; RE 2026-12-07: +16 text sub-object, +20 reply record)


def _cstr(m, a, n):
    d = m.read(a, n) if a and n else b""
    return (d or b"").split(bytes(1))[0].decode("latin-1")


def prompts(mem, cap=16):
    """[{addr, text, reply, state, sender}] for the button prompt objects (vtable 825A0E88's) in guest memory whose text
    reads as a string: the text is the prompt's own string (S+40 of the text sub-object at +16: MSVC std::string, length at
    S+60, capacity S+64, inline at S+44 when the capacity is under 16, else S+44 points to it); reply = the record's +12
    (267 for a mirror), state = +16 (3 when 82461BF8 sets it; 5/6 = closing). The game keeps only the string, never the
    text id: look the string up in data/text/textres_<lang>.txrc (group 12 line 26 'Enter mirror', 27 'Enter painting',
    28 'Enter'). Freed objects can leave a vtable word behind: a row whose string or sub-objects do not read is left out
    [T-sense-prompt-read; offsets from the recompiled code, confirmed live 2026-12-07 on a DOOR and a plain mirror]."""
    m = _reader(mem.m if hasattr(mem, "m") else mem)
    out = []
    for a, _vt in scan_vtables(m, [PROMPT_VT]):
        d = m.read(a, 24)
        if not d or len(d) < 24:
            continue
        s_ptr, r_ptr = struct.unpack(">II", d[16:24])
        sd, rd = (m.read(s_ptr + 40, 28) if s_ptr else None), (m.read(r_ptr, 24) if r_ptr else None)
        if not sd or len(sd) < 28 or not rd or len(rd) < 24:
            continue
        ln, cap_ = struct.unpack(">II", sd[20:28])
        if ln > 255 or cap_ < ln or cap_ > 4096:
            continue
        text = _cstr(m, s_ptr + 44, ln) if cap_ < 16 else _cstr(m, struct.unpack(">I", sd[4:8])[0], ln)
        if len(text) != ln or not text.isprintable():
            continue
        sender, reply, state = struct.unpack(">I", rd[4:8])[0], struct.unpack(">I", rd[12:16])[0], struct.unpack(">I", rd[16:20])[0]
        out.append(dict(addr=a, text=text, reply=reply, state=state, sender=sender))
        if len(out) >= cap:
            break
    return out


def windows(mem, words=WINDOW_WORDS):
    """Every live object of a known window class: [{addr, vt, cls, words}] (words: `words` u32 from +0, or
    WINDOW_WORDS when the longer read is not readable)."""
    out = []
    for a, vt in scan_vtables(mem.m, WINDOW_VTS):
        for n in ((words, WINDOW_WORDS) if words > WINDOW_WORDS else (words,)):
            raw = mem.raw(a, 4 * n)
            if raw and len(raw) >= 4 * n:
                out.append(dict(addr=a, vt=vt, cls=WINDOW_VTS[vt], words=list(struct.unpack(">%dI" % n, raw[:4 * n]))))
                break
    return out


def chat_wheel(mem, learned, rescan=2.0):
    """(address, open) of the chat wheel object once `ui learn-chat` has saved it ("_chat_wheel" in menus.json:
    vt, off, open, closed), else None. Found by a heap scan for the vtable whose word at off is open or closed."""
    cw = (learned or {}).get("_chat_wheel")
    if not cw:
        return None
    vt, off, op, cl = int(cw["vt"], 16), cw["off"], cw["open"], cw["closed"]
    key = id(_reader(mem.m))
    addr, when = _CHAT.get(key, (None, -1e9))

    def valid(a):
        return mem.u32(a) == vt and mem.u32(a + off) in (op, cl)

    if addr is None or not valid(addr):
        if time.monotonic() - when < rescan and key in _CHAT:
            return None
        addr = find_vtable(mem.m, vt, ok=valid)
        _CHAT[key] = (addr, time.monotonic())
        if addr is None:
            return None
    return addr, mem.u32(addr + off) == op


def sysmenu(mem, rescan=2.0):
    """(address, open, cursor, rows) of the START system menu, or None (cached; a rescan at most every `rescan` s)."""
    key = id(_reader(mem.m))
    addr, when = _SYSMENU.get(key, (None, -1e9))

    def valid(a):   # (a freed object can keep its vtable word: also check its state and row count)
        return mem.u32(a) == SYSMENU_VT and mem.u32(a + 0x0C) in (2, 3) and 1 <= mem.s32(a + 0x7C) <= 16

    if addr is None or not valid(addr):
        if time.monotonic() - when < rescan and key in _SYSMENU:
            return None
        addr = find_vtable(mem.m, SYSMENU_VT, ok=valid)
        _SYSMENU[key] = (addr, time.monotonic())
        if addr is None:
            return None
    return addr, mem.u32(addr + 0x0C) == 3, mem.s32(addr + 0x70), mem.s32(addr + 0x7C)


_LEARNED_AS_READ = {}   # (id of a dict load_learned gave -> (that dict, its text then): what save_learned changed)


def load_learned():
    try:
        with open(LEARNED) as f:
            text = f.read()
        d = json.loads(text)
    except (OSError, ValueError):
        text, d = "{}", {}
    _LEARNED_AS_READ[id(d)] = (d, text)
    return d


def save_learned(d):
    """d's changes since load_learned gave it (all of it for another dict) go into the file: what another run learned
    meanwhile stays."""
    was = _LEARNED_AS_READ.get(id(d))
    os.makedirs(hs.NOTES, exist_ok=True)
    hs.hs_slots.save_changes(LEARNED, json.loads(was[1]) if was else {}, json.loads(json.dumps(d)), indent=1,
                             sort_keys=True)
    _LEARNED_AS_READ[id(d)] = (d, json.dumps(d))


def char_rows(mem):
    """[(name, id)] of the character table in its order [code: select cursor +312 = table position]."""
    o = mem.u32(CHAR_TABLE)
    if not hs.is_ptr(o):
        return []
    raw = hs.vector(mem, o + 4, 808) or b""   # (any count: OpenHoD lists every installed character)
    ids = [struct.unpack_from(">I", raw, i)[0] for i in range(0, len(raw), 808)]
    if 0 in ids or len(set(ids)) != len(ids):   # (not built yet)
        return []
    return [(CHARACTERS[cid - 1] if cid <= len(CHARACTERS) else "id %d" % cid, cid) for cid in ids]


def stage_rows(mem):
    """[(name, chapter)] of the stage list in list order [data dev_unlock_lib.stage_list]."""
    mg = mem.u32(STAGE_MGR)
    if not hs.is_ptr(mg):
        return []
    raw = hs.vector(mem, mg + 0xCC) or b""
    out = []
    for (ent,) in struct.iter_unpack(">I", raw):
        out.append((mem.cstr(mem.u32(ent + 0x10), 32) if hs.is_ptr(ent) else "?", mem.u32(ent) if hs.is_ptr(ent)
                    else 0))
    return out


ITEM_LIST_TYPE = 24        # [code] factory case 22, vtable 821E83E8, handler 823E7F00 -> 823E8500
ARMOUR_IDS = (0x227, 0x60F)   # [code] kind table 821D4878: armour ids 0x227-0x60E, record stride 78, icon u16 at +0x40


def item_icon(mem, item):
    """Icon cell (u16 at record+0x40) of an armour item id, or None [code 823C9448]; mod rows are found in the packages."""
    if not (ARMOUR_IDS[0] <= item < ARMOUR_IDS[1]):
        return None
    idx = item - ARMOUR_IDS[0]
    M = mem.u32(0x8291D984)
    if not hs.is_ptr(M):
        return None
    rec = 0
    A = mem.u32(M + 4)
    blk = mem.u32(A + 0x10) if hs.is_ptr(A) else 0
    if hs.is_ptr(blk) and idx < mem.u32(blk + 8):
        rec = blk + 0x14 + idx * 78
    else:
        packs = hs.vector(mem, M + 0x10, 0x3C) or b""
        for at in range(0, len(packs), 0x3C):
            first, last, _, tab = struct.unpack_from(">4I", packs, at + 0x20)
            if hs.is_ptr(tab) and first <= idx <= last:
                base = mem.u32(tab + 0x10)
                if hs.is_ptr(base):
                    rec = base + 0x14 + (idx - first) * 78
                break
    raw = mem.raw(rec + 0x40, 2) if rec else None
    return struct.unpack(">H", raw)[0] if raw else None


def main_box(mem, data):
    """The main menu's own box (MAIN_BOX_STATE above): {text, kind, next}, or None while it is closed."""
    if not hs.is_ptr(data) or mem.u32(data + 100) != MAIN_BOX_STATE or not hs.is_ptr(mem.u32(data + 108)):
        return None
    b = mem.u32(mem.u32(data + 108))
    ok = hs.is_ptr(b)
    return dict(text=mem.u32(b) if ok else None, kind=mem.u32(b + 24) if ok else None, next=mem.u32(data + 112))


def screen(mem, learned=None):
    """Everything the menus show, as a dict (never raises on bad memory)."""
    learned = load_learned() if learned is None else learned
    s = dict(presence=mem.u8(PRESENCE), book=None, page=0, type=None, name="", handler=0, cursor=None, rows=None,
             row=None, msgbox=False, extra={}, sub=None)
    s["presence_name"] = PRESENCE_NAMES.get(s["presence"], "?%d" % s["presence"])
    s["unreadable"] = mem.raw(PRESENCE, 1) is None      # (a closed or crashed game reads 0 = "title" otherwise)
    if s["unreadable"]:
        s["presence_name"] = "UNREADABLE (game gone?)"
        return s
    box = mem.u32(MSGBOX)
    s["msgbox"] = hs.is_ptr(box) and mem.s32(box + 40) == -2
    p = mem.u32(UI_PTR)
    ui = mem.u32(p) if hs.is_ptr(p) else 0
    if not hs.is_ptr(ui):
        return s
    st = mem.u8(ui + 916)
    s["book"] = BOOK_STATES.get(st, "?%d" % st)
    if s["presence"] not in (4, 5):
        _SYSMENU.pop(id(_reader(mem.m)), None)     # (a new stage makes a new menu object: forget the old address)
        _CHAT.pop(id(_reader(mem.m)), None)
    if s["presence"] in (4, 5) and s["book"] == "closed":
        sm = sysmenu(mem)
        if sm and sm[1]:
            addr, _, cur, n = sm
            rows = sysmenu_rows_mem(mem, addr, n)
            s.update(type="system", name="system menu (START)", handler=SYSMENU_VT, data=addr, cursor=cur,
                     cursor_off=0x70, cursor_src="[live] heap object vtable 821F4470", rows=rows, sysmenu=True)
            if 0 <= cur < len(rows):
                s["row"] = rows[cur]
            return s
        cw = chat_wheel(mem, learned)
        if cw and cw[1]:
            s.update(type="chat", name="chat wheel (BACK)", handler=int(learned["_chat_wheel"]["vt"], 16),
                     data=cw[0], cursor_src="[learned] ui learn-chat", chat=True)
        return s
    slot = mem.u32(ui + 832)
    page = mem.u32(ui + 800 + 8 * slot) if slot < 4 else 0
    if not hs.is_ptr(page):
        return s
    s["page"] = page
    s["type"] = mem.u32(page + 128)
    s["next"] = mem.u32(page + 136)
    s["done"] = mem.u8(page + 153)
    vt = mem.u32(page)
    th = mem.u32(vt + 12) if hs.is_ptr(vt) else 0
    s["handler"] = th
    data = mem.u32(page + 156)
    s["data"] = data
    if s["type"] == MAIN_PAGE and hs.is_ptr(data):
        s["page_state"], s["main_box"] = mem.u32(data + 100), main_box(mem, data)
        s["msgbox"] = s["msgbox"] or s["main_box"] is not None
    info = HANDLERS.get(th)
    name = PAGE_TYPES.get(s["type"], ("", ""))[0] or (info[2] if info else "") or "page %s" % s["type"]
    s["name"] = name
    off = learned.get("%08X" % th, {}).get("cursor") if th else None
    s["cursor_src"] = "learned" if off is not None else (info[3] if info and info[1] is not None else "")
    if off is None and info:
        off = info[1]
    if s["type"] in (60, 61) or (info and info[2] == "shop"):
        if hs.is_ptr(data):
            tab = mem.s32(data + 356)
            if 0 <= tab < 8:
                off = 360 + 4 * tab
                s["cursor_src"] = "[docs] SHOP_RE (90 + tab) * 4"
                lst = data + (500 if mem.u8(data + 448) else 400)
                ids = [i for (i,) in struct.iter_unpack(">I", hs.vector(mem, lst + 4) or b"")]
                import hs_save
                s["rows"] = [hs_save.item_name(i) for i in ids]
                s["extra"] = dict(tab=tab, sell=bool(mem.u8(data + 448)), dialog=mem.u32(data + 528),
                                  gold=mem.u32(hs_save.GOLD))
    if s["type"] == ITEM_LIST_TYPE and hs.is_ptr(data):
        # the equipment item list (Offensive / Defensive Gear -> a slot row) [code, RE 2026-12-07; ids/offsets unconfirmed
        # live: first run with `ui` on this page should show the rows and Down stepping only data+0x160+4*slot]
        slot = mem.s32(data + 0x15C)
        if 0 <= slot < 15:
            off = 0x160 + 4 * slot
            s["cursor_src"] = "[code] 823E8500 +0x160+4*slot"
        raw = hs.vector(mem, data + 0x1A8)
        if raw is not None:
            ids = [i for (i,) in struct.iter_unpack(">I", raw)]
            import hs_save
            s["rows"] = [hs_save.item_name(i) for i in ids]
            s["extra"] = dict(slot=slot, ids=ids[:64], icons={i: item_icon(mem, i) for i in ids[:64]
                                                              if ARMOUR_IDS[0] <= i < ARMOUR_IDS[1]})
    if s["type"] == 21 and hs.is_ptr(data):   # (Sound Settings: a cursor per part, hs_sound.sound_page)
        import hs_sound
        sp = hs_sound.sound_page(mem, data)
        off = sp and sp["cursor_off"]
        if sp:
            s.update(name="sound settings", sub=sp["part"], rows=sp["rows"], cursor_src="[code] 823F0158")
            if sp.get("order"):   # (the cursor's numbers from top to bottom, where that is not 0, 1, 2 ...)
                s["order"] = sp["order"]
    if off is not None and hs.is_ptr(data):
        s["cursor"] = mem.s32(data + off)
        s["cursor_off"] = off
    if s["rows"] is None:
        if s["type"] == 30 or (info and info[2] == "character select"):
            rows = char_rows(mem)
            n = mem.s32(data + 316) if hs.is_ptr(data) else 0     # (+316 = entries - 1: the last is never listed)
            if hs.is_ptr(data):     # colour picker over the page: u32 data+348 = 1 [live 2026-12-06: A opens, B/A close]
                s["sub"] = mem.u32(data + 348)
                if s["sub"] == 1:
                    s["extra"]["colour_picker"] = "open"
            s["rows"] = [r[0] for r in rows[:n if 0 < n <= len(rows) else len(rows)]]
        elif s["type"] in (15, 32) or (info and info[2] == "chapter select"):
            # (the screen lists the stages sorted by chapter, DLC_99 S6; the stage manager's list is in package order:
            # live 2026-12-08 sl99, cursor row 22 started chapter 23 while list position 22 was chapter 99)
            s["rows"] = ["ch%d %s" % (c, n) for n, c in sorted(stage_rows(mem), key=lambda r: r[1])]
        elif s["type"] in ROWS and learned.get("%08X" % th, {}).get("rows_n", len(ROWS[s["type"]])) == len(ROWS[s["type"]]):
            s["rows"] = [r[0] for r in ROWS[s["type"]]]   # (a learned count that differs keeps the "row n" names)
        names = learned.get("%08X" % th, {}).get("rows") if th else None
        if names:
            s["rows"] = names
        elif th and learned.get("%08X" % th, {}).get("rows_n") and s["rows"] is None:   # (ui explore's count)
            s["rows"] = ["row %d" % i for i in range(learned["%08X" % th]["rows_n"])]
    if s["rows"] and s["cursor"] is not None and 0 <= s["cursor"] < len(s["rows"]):
        s["row"] = s["rows"][s["cursor"]]
    return s


def api_screen(sense, learned=None):
    """screen()'s dict through the OpenHoD game API (sense: hs_api.ApiSense; OpenHoD API 9 menu.screen and
    menu.char_select; T-sense-fork-char-select-menu): never game memory. The page has no address on this route:
    s["page"] is its type (Driver compares it only for "the page changed"). Row names come from this module's tables
    (ROWS, sysmenu_rows, the learned names), the chapter list from stage.list and Character Select's rows from the
    game (names; "uuid"/"loaded"/"run" per row in s["select"])."""
    learned = load_learned() if learned is None else learned
    s = dict(presence=0, book=None, page=0, type=None, name="", handler=0, cursor=None, rows=None, row=None,
             msgbox=False, extra={}, sub=None, unreadable=False, api=True)
    try:
        got = sense.batch([("menu.screen", {}), ("menu.char_select", {})])
    except Exception as e:  # noqa: BLE001  (a closed pipe or an older build: unreadable, as a closed game reads)
        got, s["error"] = [None, None], "%s: %s" % (type(e).__name__, e)
    r, cs = got
    if not isinstance(r, dict):
        s.update(unreadable=True, presence_name="UNREADABLE (game gone, or no menu.screen: API 9 needed)")
        return s
    s["presence"] = r.get("presence") if isinstance(r.get("presence"), int) else -1
    s["presence_name"] = PRESENCE_NAMES.get(s["presence"], "?%s" % s["presence"])
    s["msgbox"] = bool(r.get("msgbox"))
    s["book"] = r.get("book")
    s["lobby"] = r.get("lobby")   # (API 22: {mode, hard}, what page 2 and the Create Team form chose)
    sm = r.get("sysmenu")
    if s["presence"] in (4, 5) and s["book"] in (None, "closed"):
        if isinstance(sm, dict) and sm.get("open"):
            n = sm.get("rows") or 0
            rows = sysmenu_rows(n, *_rows_gone(sense))
            cur = sm.get("cursor")
            s.update(type="system", name="system menu (START)", handler=SYSMENU_VT, cursor=cur, cursor_off=0x70,
                     cursor_src="[api] menu.screen sysmenu", rows=rows, sysmenu=True, page="system")
            if isinstance(cur, int) and 0 <= cur < len(rows):
                s["row"] = rows[cur]
        elif isinstance(r.get("wheel"), dict) and r["wheel"].get("open"):   # (API 22)
            s.update(type="chat", name="chat wheel (BACK)", cursor=r["wheel"].get("selection"), cursor_off=0,
                     cursor_src="[api] menu.screen wheel", chat=True, page="chat")
        return s
    pg = r.get("page")
    if not isinstance(pg, dict) or pg.get("type") is None:
        return s
    t = pg["type"]
    s.update(type=t, page=t, next=pg.get("next"), done=pg.get("done"), cursor=pg.get("cursor"), cursor_off=0,
             cursor_src="[api] menu.screen", page_state=pg.get("state"), form=pg.get("form"))   # (form: page 7, API 22)
    if isinstance(pg.get("column"), dict):   # (lobby pages 12/13: the right column, Preparations; OpenHoD lobby-column)
        s["column"] = pg["column"]
    s["name"] = PAGE_TYPES.get(t, ("", ""))[0] or "page %s" % t
    if t == MAIN_PAGE and isinstance(pg.get("box"), dict):   # (API 32; before, its state is null: Driver._moves)
        s["main_box"], s["msgbox"] = {k: pg["box"].get(k) for k in ("text", "kind", "next")}, True
    if t == 30 and isinstance(cs, dict):
        s["sub"] = cs.get("state_raw")
        if s["sub"] == 1:
            s["extra"]["colour_picker"] = "open"
        rws = cs.get("rows")
        if isinstance(rws, list):
            s["rows"] = [x.get("name") or ("row %d" % i) for i, x in enumerate(rws)]
            s["select"] = [dict(uuid=x.get("uuid"), loaded=x.get("loaded"), run=x.get("run"),
                                         official=x.get("official")) for x in rws]
        s["extra"].update(top=cs.get("top"), count=cs.get("count"), colour=cs.get("colour"),
                          select_state=cs.get("state"), notice=cs.get("notice"))
        if isinstance(cs.get("entries"), list):   # (API 29, the open picker: the 8 colours, then the character's looks)
            s["picker"] = dict(entry=cs.get("entry"), entries=cs["entries"], look=cs.get("look"))
    elif t in (15, 32):
        try:
            lst = sense.batch([("stage.list", {})])[0] or []
        except Exception:  # noqa: BLE001
            lst = []
        s["rows"] = ["ch%d %s" % (e.get("chapter"), e.get("stage")) for e in sorted(lst, key=lambda e: e.get("chapter") or 0)]
    elif t in ROWS:
        s["rows"] = [x[0] for x in ROWS[t]]
    if s["rows"] and isinstance(s["cursor"], int) and 0 <= s["cursor"] < len(s["rows"]):
        s["row"] = s["rows"][s["cursor"]]
    return s


def fmt_screen(s):
    out = "screen: %s (presence %d)" % (s["presence_name"], s["presence"])
    if s["msgbox"]:
        out += " MESSAGE BOX OPEN"
        if s.get("main_box"):
            out += " (the main menu's own: text %(text)s kind %(kind)s next state %(next)s)" % s["main_box"]
    if s["book"] is None:
        return out + " book: none"
    out += " | book %s page %s \"%s\" handler %08X" % (s["book"], s["type"], s["name"], s["handler"])
    if s["cursor"] is not None:
        out += " | cursor %d" % s["cursor"]
        if s["row"]:
            out += " \"%s\"" % s["row"]
        if s["rows"]:
            out += " of %d" % len(s["rows"])
        out += " (data+%d %s)" % (s["cursor_off"], s["cursor_src"])
    else:
        out += " | cursor unknown (%s)" % ("menu.screen has none for this page" if s.get("api") else "run: hodsense.py ui learn")
    if s["extra"]:
        out += " | " + " ".join("%s=%s" % kv for kv in sorted(s["extra"].items()))
    return out


def no_cursor(s):
    """Why a screen's cursor is unknown: nobody can tell then whether a row was reached or jumped over."""
    if s.get("api"):
        return ("cursor unknown on page %s (menu.screen has no cursor for this page: read it in a launch without "
                "api_access)" % s["type"])
    return "cursor unknown on page %s (run ui learn)" % s["type"]


LOAD_PAGES = (34, 35)        # the loading pages; OpenHoD keeps them up for as long as the stage loads (loading_page.h)
MGR_LOADING = (1, 2)         # the stage manager's state +4: 1 loads the files, 2 makes the enemies [code 82592B18]


class LoadClock:
    """The time a wait for a stage may take (T-recomp-fork-slow-load-waits): `limit` seconds without a load. While the
    game shows that a stage loads, the limit starts again, so a slow load is never called a missing stage. `stall`: a
    load that shows nothing new for so long hangs. over(loading, sign) is asked after each read; sign: whatever changes
    while the load gets on."""
    STALL = 600.0

    def __init__(self, now, limit, stall=STALL):
        self.now, self.limit, self.stall = now, limit, stall
        self.began = self.since = self.moved = now()
        self.sign, self.hangs = None, False

    def over(self, loading, sign=None):
        t = self.now()
        if not loading:
            self.sign = None
            return t - self.since >= self.limit
        self.since = t
        if self.sign is None or sign != self.sign:
            self.sign, self.moved = sign, t
        self.hangs = t - self.moved >= self.stall
        return self.hangs

    def text(self):
        """After over(): how long it was and why it ended."""
        s = "%.0f s" % (self.now() - self.began)
        return s + (" (the stage still loads, with nothing new for %.0f s)" % self.stall if self.hangs else "")


class Driver:
    """goto/select with re-reads. press(btn) must space presses (hs.menu_press does: >= 1.0 s)."""

    def __init__(self, mem, press, sleep=time.sleep, now=time.monotonic, log=print, learned=None, sense=None):
        self.mem, self.press_fn, self.sleep, self.now, self.log = mem, press, sleep, now, log
        self.learned = load_learned() if learned is None else learned
        self.presses = 0
        self.sense = sense   # (hs_api.ApiSense: an OpenHoD run reads the menus through the game API, api_screen)

    def read(self):
        if self.sense is not None:
            return api_screen(self.sense, self.learned)
        return screen(self.mem, self.learned)

    def _load_sign(self, s):
        """(a stage loads now, what changes while it does): the loading page, or the stage manager's own state."""
        if s.get("unreadable"):
            return False, None
        if self.sense is not None:
            try:
                st = (self.sense.batch([("stage.manager", None)])[0] or {}).get("state")
            except Exception:  # noqa: BLE001
                st = None
            sign = (s["type"], st)
        else:
            mg = self.mem.u32(STAGE_MGR)
            st = self.mem.u32(mg + 4) if hs.is_ptr(mg) else None
            # (+0x30 the files still to load, +0x48 a bit for each loaded one: sub_825935E8)
            sign = (s["type"], st) + ((self.mem.u32(mg + 0x30), self.mem.u32(mg + 0x48)) if st is not None else ())
        return s["type"] in LOAD_PAGES or st in MGR_LOADING, sign

    def _players(self):
        if self.sense is not None:
            try:
                return self.sense.batch([("players", {})])[0] or []
            except Exception:  # noqa: BLE001
                return []
        return hs.cm.players(self.mem.m)

    def press(self, btn):
        self.presses += 1
        self.press_fn(btn)

    def wait_change(self, before, keys, timeout=1.5):
        """Poll until any of keys differs from before; the new screen or None."""
        end = self.now() + timeout
        while self.now() < end:
            s = self.read()
            if any(s.get(k) != before.get(k) for k in keys):
                return s
            self.sleep(0.05)
        return None

    def move_to(self, row, tries=None):
        """(ok, why): the cursor onto `row` with U/D; why starts with "skipped" when the game jumps over it. tries
        (presses) defaults to 40, or the distance + 20 on a longer list (Select a Chapter holds a row for
        each chapter: up to 99 with the proxy's stage-list-99, any number on OpenHoD)."""
        s = self.read()

        def place(cursor):   # (a cursor's number -> its place on the screen)
            order = s.get("order")
            return order.index(cursor) if order and cursor in order else cursor
        if tries is None:
            tries = max(40, abs(row - s["cursor"]) + 20) if isinstance(s.get("cursor"), int) else 40
        drops = 0
        for _ in range(tries):
            if s["cursor"] is None:
                return False, no_cursor(s)
            if s["cursor"] == row:
                return True, "cursor on row %d" % row
            btn = "D" if place(row) > place(s["cursor"]) else "U"
            self.press(btn)
            n = self.wait_change(s, ("cursor", "type", "page"))
            if n is None:
                drops += 1
                if drops >= 3:
                    return False, "3 presses of %s dropped (cursor stays %d)" % (btn, s["cursor"])
                continue
            if n["page"] != s["page"]:
                return False, "page changed while moving the cursor (%s -> %s)" % (s["type"], n["type"])
            if n["cursor"] is not None and (place(s["cursor"]) - place(row)) * (place(n["cursor"]) - place(row)) < 0:
                # (one press jumped over the row: the game skips it, e.g. a Gear row the character has no use for
                # [live 2026-12-06 learn run 3: Gear row 2 with Soma, 40 presses back and forth])
                return False, SKIPPED % row
            s, drops = n, 0   # (3 drops in a row fail: a long list's scattered drops do not)
        return False, "row %d not reached in %d presses" % (row, tries)

    def confirm(self, btn="A", timeout=4.0, retry=None):
        """Press btn; PASS when the page, book state, presence or done flag changes. A dropped press is retried once
        only for buttons that can't confirm twice (B, START) or when retry=True: a second A after a slow, unseen
        effect would confirm something else. B is never pressed on the main menu (it opens the exit box there) or on
        the wait page before it."""
        retry = btn != "A" if retry is None else retry
        keys = ("type", "page", "book", "presence", "done", "msgbox", "sub")
        s = self.read()
        for attempt in (1, 2):
            if s["msgbox"]:
                return False, s, "message box open"
            if btn == "B" and s["type"] == MAIN_PAGE:
                return False, s, "the main menu is the top page (B there opens its exit box: not pressed)"
            if btn == "B" and s["type"] in PASSING_PAGES:
                return False, s, "page %s goes on by itself (B not pressed: it would land on the next page)" % s["type"]
            self.press(btn)
            n = self.wait_change(s, keys, timeout)
            if n:
                return True, n, "%s -> %s" % (btn, fmt_screen(n))
            if not retry:
                return False, s, "%s pressed, nothing changed in %.0f s (not retried: re-run if it was dropped)" % (
                    btn, timeout)
            n = self.wait_change(s, keys + ("cursor",), 2.0)      # (a late effect: never press again on top of it)
            if n:
                return True, n, "%s -> %s (late)" % (btn, fmt_screen(n))
            s = self.read()
        return False, s, "%s pressed twice, nothing changed" % btn

    def _moves(self):
        """Does the main menu's cursor follow the pad? Not while its own box is up. Two presses of D, the first one that
        moves it ends the test. For the game API before T-fork-api-main-menu-box, which doesn't show that box."""
        for _ in range(2):
            s = self.read()
            self.press("D")
            if self.wait_change(s, ("cursor", "type", "page", "book"), 1.5):
                return True
        return False

    def main_box_up(self, s):
        """Is the main menu's own box up on screen s (page 39)? Read, or tried with D where the read can't tell."""
        return not self._moves() if s.get("api") and s.get("page_state") is None else bool(s.get("main_box"))

    def close_main_box(self):
        """(ok, screen): the main menu without its own box. Never says yes to it: B, or A on a box that only has A."""
        s = self.read()
        for _ in range(5):
            if s["type"] != MAIN_PAGE or not self.main_box_up(s):
                return s["type"] == MAIN_PAGE, self.read()
            self.press("A" if (s.get("main_box") or {}).get("kind") == 1 else "B")
            self.wait_change(s, ("main_box", "type", "book"), 2.0)
            s = self.read()
        return False, s

    def exit_to_title(self, timeout=30.0):
        """(ok, why): from the main menu to the title through its exit box: B, the box seen, A."""
        ok, s = self.close_main_box()
        for _ in range(5):
            if not ok or s["type"] != MAIN_PAGE:
                return False, "the main menu does not answer: " + fmt_screen(s)
            self.press("B")
            self.wait_change(s, ("main_box", "type", "book"), 2.0)
            s = self.read()
            if s["type"] == MAIN_PAGE and self.main_box_up(s):
                break
        else:
            return False, "B on the main menu opened no exit box: " + fmt_screen(s)
        nxt = (s.get("main_box") or {}).get("next")
        if nxt not in (None, MAIN_EXIT_NEXT):
            return False, "the main menu shows another box than the exit box, not answered: " + fmt_screen(s)
        self.press("A")
        end, again = self.now() + timeout, self.now() + 4.0
        while self.now() < end:
            s = self.read()
            if self.where(s) in ("title", "unreadable"):
                break
            if self.now() >= again and s["type"] == MAIN_PAGE and not s.get("done"):
                if self.main_box_up(s):   # (the A was dropped: the same box is still up)
                    self.press("A")
                again = self.now() + 4.0
            self.sleep(0.1)
        ok = self.where(s) == "title"
        return ok, ("the main menu's exit box, A: " if ok else "no title after A on the exit box: ") + fmt_screen(s)

    def settle(self, timeout=6.0):
        """Wait for the book to be open (or closed in a stage) and no page change for 0.3 s; never ends early on a page
        that goes on by itself (PASSING_PAGES)."""
        end, last, since = self.now() + timeout, None, self.now()
        while self.now() < end:
            s = self.read()
            key = (s["type"], s["book"], s["presence"], s["page"])
            if key != last:
                last, since = key, self.now()
            elif self.now() - since >= 0.3 and s["book"] in ("open", "closed", None) and s["type"] not in PASSING_PAGES:
                return s
            self.sleep(0.05)
        return self.read()

    def path(self, src, dst):
        """[(row or None, button, expect)] from page src to dst over the known edges, or None."""
        edges = {}
        for t, rows in ROWS.items():
            for i, (_, to) in enumerate(rows):
                if to is not None:
                    edges.setdefault(t, []).append((i, "A", to))
        for t, to in BACK.items():
            edges.setdefault(t, []).append((None, "B", to))
        for t, d in (self.learned.get("_edges") or {}).items():      # (learned by `ui explore`)
            try:
                t = int(t)
            except ValueError:
                continue
            for k, to in d.items():
                if not isinstance(to, int) or (k.isdigit() and QUIT_ROWS.get(t) == int(k)):
                    continue
                if k == "B":
                    edges.setdefault(t, []).append((None, "B", to))
                elif k.isdigit() and (int(k), "A", to) not in edges.get(t, []):
                    edges.setdefault(t, []).append((int(k), "A", to))
        edges.setdefault("title", []).append((None, "START", 39))
        edges.setdefault("stage", []).append((None, "START", "system"))
        edges.setdefault("system", []).append((None, "B", "stage"))
        edges.setdefault("system", []).append((0, "A", "stage"))
        edges.setdefault(30, []).append((None, "B", 40))           # [guess] B leaves character select to the SP page
        seen, todo = {src: []}, [src]
        while todo:
            cur = todo.pop(0)
            if cur == dst:
                return seen[cur]
            for row, b, to in edges.get(cur, []):
                if to not in seen:
                    seen[to] = seen[cur] + [(row, b, to)]
                    todo.append(to)
        return None

    def where(self, s):
        if s.get("unreadable"):
            return "unreadable"
        if s.get("sysmenu"):
            return "system"
        if s["presence"] == 0 and s["book"] in (None, "closed"):
            return "title"
        if s["presence"] in (4, 5) and s["book"] in (None, "closed"):
            return "stage"
        return s["type"]

    def goto(self, target, again=0):
        t = ALIASES.get(str(target).lower(), target)
        try:
            t = int(t)
        except (TypeError, ValueError):
            pass
        s = self.settle()
        here = self.where(s)
        dst = ("stage" if here == "system" else 34) if t == "stage" else t
        if here == "unreadable":
            return False, "game memory unreadable (game closed or crashed?)"
        if here == t and not s.get("main_box"):
            return True, "already on %s: %s" % (target, fmt_screen(s))
        if here == t:
            ok, s = self.close_main_box()
            return ok, "already on %s, its own box %s: %s" % (target, "closed" if ok else "does not close", fmt_screen(s))
        if t == "title" and here not in ("stage", "system") and s["presence"] not in (4, 5):
            if here != MAIN_PAGE:
                if self.path(here, MAIN_PAGE) is None:   # (no blind B: a lobby would be left)
                    return False, "%s (%s)" % (NO_MENU_TITLE, fmt_screen(s))
                ok, why = self.goto(MAIN_PAGE)
                if not ok:
                    return False, "to the main menu first: " + why
            return self.exit_to_title()
        if here == MAIN_PAGE:   # (its own box would take the A as a yes and go to the title)
            ok, s = self.close_main_box()
            if not ok:
                return False, "the main menu's own box does not close: " + fmt_screen(s)
        steps = self.path(here, dst)
        backed = 0
        while steps is None and backed < 4 and here not in ("title", "stage", "system", "unreadable")                 and s["presence"] not in (4, 5):
            # (an unknown page, e.g. where a walk got lost: B goes up a level in these menus; at most 4 times)
            ok, s, why = self.confirm("B")
            if not ok:
                break
            backed += 1
            s = self.settle()
            here = self.where(s)
            if here == t:
                return True, "reached %s by B (%d): %s" % (target, backed, fmt_screen(s))
            steps = self.path(here, dst)
        if steps is None:
            return False, "no known way from %s to %s (%s)" % (here, target, fmt_screen(s))
        for row, btn, to in steps:
            if row is not None:
                ok, why = self.move_to(row)
                if not ok:
                    return False, "%s; at %s" % (why, fmt_screen(self.read()))
            ok, s, why = self.confirm(btn)
            if not ok:
                return False, why + "; at " + fmt_screen(s)
            s = self.settle()
            got = self.where(s)
            for _ in range(3):   # (title: START right after the title shows is taken but leads nowhere [live 2026-12-06])
                if not (btn == "START" and to == 39 and got == "title"):
                    break
                n = self.wait_change(s, ("presence", "page", "type", "book"), 8.0)
                if n is None:
                    self.press("START")
                    n = self.wait_change(s, ("presence", "page", "type", "book"), 8.0)
                s = self.settle()
                got = self.where(s)
            if to == 34 and (got in (34, 35) or s["presence"] in (4, 5)):
                if t == "stage":
                    s = self.wait_stage()
                    ok = s["presence"] in (4, 5) and bool(self._players())
                    return ok, ("stage: " if ok else "no players after %s: " % self.waited) + fmt_screen(s)
                continue
            if got != to:
                if got == t:   # (in a stage B on Help & Options ends the menu)
                    return True, fmt_screen(s)
                if btn == "B" and isinstance(got, int) and got != here and again < 4:   # (B went to the page that opened this one: BACK)
                    return self.goto(target, again + 1)
                return False, "expected page %s after %s, got %s: %s" % (to, btn, got, fmt_screen(s))
        return True, fmt_screen(self.read())

    def wait_stage(self, timeout=30.0):
        """Until a stage with players runs; the last screen read. `timeout` counts only while no stage loads (LoadClock);
        self.waited: how long it was, for the caller's words."""
        clock = LoadClock(self.now, timeout)
        while True:
            s = self.read()
            if (s["presence"] in (4, 5) and self._players()) or clock.over(*self._load_sign(s)):
                self.waited = clock.text()
                return s
            self.sleep(0.25)

    def _pick_colour(self, colour):
        """Character Select's colour picker open: its cursor onto `colour` (0-7) with L / R (menu.char_select's colour).
        (ok, why)."""
        drops = 0
        for _ in range(24):   # (a taken colour the picker skips must not make L and R alternate for ever)
            if drops >= 3:
                break
            s = self.read()
            cur = s["extra"].get("colour")
            if s.get("sub") != 1 or not isinstance(cur, int):
                return False, "no colour picker to read: %s" % fmt_screen(s)
            if cur == colour:
                return True, ""
            self.press("R" if cur < colour else "L")
            end = self.now() + 2.0
            while self.read()["extra"].get("colour") == cur and self.now() < end:
                self.sleep(0.2)
            drops = drops + 1 if self.read()["extra"].get("colour") == cur else 0
        return False, "colour %d not reached: %s" % (colour, fmt_screen(self.read()))

    def _pick_entry(self, colour=None, look=None):
        """The open colour picker's cursor onto a look (its UUID) or a colour 0-7, by menu.char_select's entries (API 29):
        eight to a row, U / D to its row, then L / R. (ok, why)."""
        want = "look %s" % look if look is not None else "colour %d" % colour
        drops = 0
        for _ in range(200):
            if drops >= 3:
                break
            s = self.read()
            p = s.get("picker")
            if s.get("sub") != 1 or not p or not isinstance(p.get("entry"), int):
                return False, "no picker entries to read: %s" % fmt_screen(s)
            hit = [i for i, e in enumerate(p["entries"]) if (str(e.get("look") or "").lower() == look.lower()
                                                             if look is not None else e.get("colour") == colour)]
            if not hit:
                return False, "%s is not in the picker (%d entries)" % (want, len(p["entries"]))
            cur, to = p["entry"], hit[0]
            if cur == to:
                return True, ""
            if cur // 8 != to // 8:
                self.press("D" if cur < to else "U")
            else:
                self.press("R" if cur < to else "L")
            end = self.now() + 2.0
            while (self.read().get("picker") or {}).get("entry") == cur and self.now() < end:
                self.sleep(0.2)
            drops = drops + 1 if (self.read().get("picker") or {}).get("entry") == cur else 0
        return False, "%s not reached: %s" % (want, fmt_screen(self.read()))

    def select(self, name=None, row=None, retry=False, colour=None, look=None):
        s = self.settle()
        if row is None:
            rows = s["rows"] or []
            low = str(name).lower()
            hit = [i for i, r in enumerate(rows) if r.lower() == low] or \
                  [i for i, r in enumerate(rows) if low in r.lower()]
            if not hit:
                return False, "no row named %r on page %s (rows: %s)" % (name, s["type"], rows)
            row = hit[0]
        ok, why = self.move_to(row)
        if not ok:
            return False, why
        ok, n, why = self.confirm("A", retry=retry)
        if ok and n["page"] == s["page"] and n.get("sub") == 1 and s.get("sub") != 1:
            # character select: A opens the colour picker; a second A takes the colour under its cursor
            if look is not None or colour is not None:
                if look is not None or self.read().get("picker"):
                    ok, why = self._pick_entry(colour, look)
                else:   # (a build before API 29)
                    ok, why = self._pick_colour(colour)
                if not ok:
                    return False, "row %d: %s" % (row, why)
            for _ in range(3):      # (the picker still open on the same page = that A was dropped: safe to re-press)
                ok, n2, why2 = self.confirm("A", retry=False)
                if ok:
                    break
                n2 = self.read()
                if not (n2["page"] == n["page"] and n2.get("sub") == 1):
                    break
            if ok and n2["page"] == s["page"]:   # (the picker closes a few frames before the page switches)
                n3 = self.wait_change(n2, ("page", "type"), 4.0)
                if n3 is None:
                    ok, why2 = False, "picker closed but the page stayed: " + fmt_screen(self.read())
                else:
                    why2 = "A -> " + fmt_screen(self.settle())
            why = "colour picker opened; A again: " + why2
        rows = s["rows"] or []   # (OpenHoD puts rows of its own under a page: past the counted or learned names)
        return ok, "row %d %r selected: " % (row, rows[row] if 0 <= row < len(rows) else None) + why

    def back(self, times=1, to=None):
        """B up `times` levels (or until the page is `to`: a type number or an ALIASES name). (ok, why).
        Each B must change the page (a dropped press is retried once by confirm); never leaves the menu for the stage,
        never presses B on the main menu (its exit box; one that is up is closed first)."""
        want = None
        if to is not None:
            want = ALIASES.get(str(to).lower(), to)
            try:
                want = int(want)
            except (TypeError, ValueError):
                pass
        s = self.settle()
        if s.get("main_box"):
            ok, s = self.close_main_box()
            if not ok:
                return False, "the main menu's own box does not close: " + fmt_screen(s)
        for i in range(max(1, int(times)) if want is None else 8):
            if want is not None and self.where(s) == want:
                return True, "on %s after %d B: %s" % (to, i, fmt_screen(s))
            if self.where(s) in ("title", "stage", "unreadable"):
                return False, "no menu page to go back from (%s)" % self.where(s)
            ok, s, why = self.confirm("B")
            if not ok:
                return False, why + "; at " + fmt_screen(s)
            s = self.settle()
        if want is not None:
            return self.where(s) == want, "%s after 8 B: %s" % ("on " + str(to) if self.where(s) == want else "not on " + str(to),
                                                                 fmt_screen(s))
        return True, "B x%d: %s" % (int(times), fmt_screen(s))

    LOBBY_TYPE = 14       # the team lobby (handler 8240B4C0): rows Invite to Team, Finalize Team, Disband This Team
    LOBBY_ROW = 1         # Finalize Team; the same row 1 should turn into Ready and then Start the Game [see lobby_start]
    LOBBY_TYPES = (14, 12)  # 12 = host lobby (824071E0, presence 7) [live 12-07 M1c: Finalize with a guest in -> 12]
    # Rows A may press per page. Page 12, left column [live 12-07 M1d shot covered_2, cursor data+92 = 2 on Start the
    # Game]: 0 Preparations, 1 Ready, 2 Start the Game, 3 Disband This Team (never). U / D skip row 2: only Ready puts
    # the cursor there, and then U / D do nothing [code 824077B8; the guest's page 13 the same, 82405AD0].
    LOBBY_OK_ROWS = {14: (1,), 12: (1, 2)}

    # --- the online start: title -> Multiplayer (2) -> mode row -> Match Setup (3) -> Create a Team (7) -> lobby (14),
    # or Quick Match (3 row 0 -> page 5). Pages and rows from learn runs 3-5 (tools/hodsense/data/menus.json `_edges`
    # + rows_n; LK12 live PASS reached lobby 14); `lobby check` verifies them against the learned file without a game.
    ONLINE_MODES = {"coop": 0, "survival": 1}     # Multiplayer (page 2) rows 0 Co-op, 1 Survival: both open page 3
    ONLINE_PAGE, ONLINE_SETUP, ONLINE_CREATE, ONLINE_QUICK = 2, 3, 7, 5
    ONLINE_CREATE_ROW, ONLINE_QUICK_ROW, ONLINE_TEAM_ROW = 2, 0, 5   # on 3: Create a Team 2, Quick Match 0; on 7: Create Team 5
    ONLINE_LOBBIES = (14,)                        # the host's team lobby (11 shows once in the learned edges: a transient)
    ONLINE_JOINED = (12, 13, 14, 15, 34, 35)      # where a Quick Match can land [code PAGE_TYPES]; 15 (handler 82409FC8,
    # presence 6) [live 12-07 M1c: the guest's page after XSessionJoin, room server "2 members"]

    def _await_type(self, types, timeout, what):
        end = self.now() + timeout
        s = self.read()
        while self.now() < end:
            s = self.read()
            if s.get("unreadable"):
                return False, s, "game memory unreadable (game closed or crashed?)"
            if s["type"] in types and s["book"] == "open":
                return True, self.settle(), ""
            self.sleep(0.25)
        return False, s, "%s: page %s not reached in %.0f s (at %s)" % (what, "/".join(map(str, types)), timeout,
                                                                      fmt_screen(s))

    def _online_row(self, page, row, want, what, timeout=6.0, retry=True):
        """On `page`: check the page and its row count, select `row`, wait for a page of `want`. (ok, screen, why)."""
        s = self.settle()
        if s["type"] != page:
            return False, s, "%s: expected page %s, at %s" % (what, page, fmt_screen(s))
        n = (self.learned.get("%08X" % s["handler"]) or {}).get("rows_n")
        if s["rows"] is not None and row >= len(s["rows"]):
            return False, s, "%s: page %s has %d rows, row %d is missing" % (what, page, len(s["rows"]), row)
        if n is not None and row >= n:
            return False, s, "%s: page %s learned with %d rows, row %d is missing" % (what, page, n, row)
        ok, why = self.select(row=row, retry=retry)    # (retry: a dropped A; not for Create Team, which waits on the net)
        if not ok:
            return False, self.read(), "%s: %s" % (what, why)
        return self._await_type(want, timeout, what)

    def online_start(self, role="create", mode="coop", timeout=60.0, chapter=None, difficulty=None):
        """One shot from the title (or any known page) to an online team: role "create" = Create a Team -> the team
        lobby (page 14; then `lobby start`); role "quick" = Quick Match (the guest: the page it lands on, 12/13/14/34/35
        or a stage, is not learned yet: the report names it). (ok, why).
        chapter: the form's Chapter row. In Survival the row is there only on an OpenHoD build with "survival-chapters" and at least one
        installed level with a Survival layout (else the cursor steps over it, and Survival plays the game's own stage)."""
        if mode not in self.ONLINE_MODES:
            return False, "mode %r: coop or survival" % mode
        ok, why = self.goto(self.ONLINE_PAGE)
        if not ok:
            return False, "to Multiplayer (page 2): " + why
        ok, s, why = self._online_row(self.ONLINE_PAGE, self.ONLINE_MODES[mode], (self.ONLINE_SETUP,), "Multiplayer row")
        if not ok:
            return False, why
        if difficulty == "hard" and self.sense is not None:
            # (OpenHoD: an online game takes no test call, so the unlock byte stays as the save has it)
            if not self.sense.cleared(6, 0):
                return False, ("Hard is locked in this game's save (chapter 6 not cleared on Normal, or no save.cleared "
                               "read): the game API can't unlock it for an online start; use a save that has it")
            if role == "quick":
                return False, ("a Hard search needs the lobby's difficulty set before Quick Match, and the game API has "
                               "no call for that")
        if role == "quick" and difficulty == "hard":
            # (the guest's game drops a Hard team from its search results unless it is set up for Hard itself: try its
            # own unlock byte and its lobby difficulty [guess; which one the filter reads is not traced])
            raw = self.mem.raw(self.HARD_UNLOCK, 1)
            if not raw:
                return False, "could not read the Hard unlock byte"
            old = raw[0]
            p = self.mem.u32(self.LOBBY_PTR)
            try:   # (the byte is in the save model: put back as found on every path, a failed set-up included)
                if not (hs.is_ptr(p or 0) and (old or self.mem.m.write(self.HARD_UNLOCK, b"\x01"))
                        and self.mem.m.write(p + self.LOBBY_DIFFICULTY, b"\x02")):
                    return False, "could not set the guest up for a Hard search"
                return self.online_start("quick", mode, timeout)
            finally:
                if not old:
                    self.mem.m.write(self.HARD_UNLOCK, b"\x00")
        if role == "quick":
            ok, s, why = self._online_row(self.ONLINE_SETUP, self.ONLINE_QUICK_ROW, (self.ONLINE_QUICK,) + self.ONLINE_JOINED,
                                        "Quick Match")    # (a team that exists may skip page 5)
            if not ok:
                return False, why
            end = self.now() + timeout
            while self.now() < end:
                s = self.read()
                if s["presence"] in (4, 5) or (s["type"] in self.ONLINE_JOINED and s["book"] == "open"):
                    return True, "Quick Match landed: " + fmt_screen(s)
                self.sleep(0.5)
            return False, "Quick Match found no team in %.0f s (at %s)" % (timeout, fmt_screen(self.read()))
        if role != "create":
            return False, "role %r: create or quick" % role
        # (Hard: the unlock byte is in the save model, so it is set only when it reads 0 (locked), and put back to 0 on
        # every path that does not end in a team lobby. On success it stays set until `lobby start --difficulty hard`
        # reaches the stage (Survival's lobby drops Hard back to Normal while it reads locked [code 0x8240B83C]);
        # self.hard_unlock_old tells the caller what it found, so only a byte this create set is locked again.)
        self.hard_unlock_old = None
        if difficulty == "hard" and self.sense is None:
            raw = self.mem.raw(self.HARD_UNLOCK, 1)
            if not raw:
                return False, "could not read the Hard unlock byte"
            old = raw[0]
            if old == 0 and not self.mem.m.write(self.HARD_UNLOCK, b"\x01"):
                return False, "could not write the Hard unlock byte"
            self.hard_unlock_old = old
        done = False
        try:
            ok, why = self._create_team(chapter, difficulty)
            done = ok
            return ok, why
        finally:
            if not done and self.hard_unlock_old == 0:
                self.mem.m.write(self.HARD_UNLOCK, b"\x00")
                self.hard_unlock_old = None

    def _create_team(self, chapter, difficulty):
        """online_start's Create a Team part, from the Multiplayer setup page to the team lobby. (ok, why)."""
        ok, s, why = self._online_row(self.ONLINE_SETUP, self.ONLINE_CREATE_ROW, (self.ONLINE_CREATE,), "Create a Team")
        if not ok:
            return False, why
        picked = ""
        if chapter is not None:                  # (never Create Team on an unverified chapter)
            ok, why = self.form_set_chapter(int(chapter))
            if not ok:
                return False, "chapter %s: %s" % (chapter, why)
            picked = why
        if difficulty == "hard":
            ok, why = self.form_set_hard()
            if not ok:
                return False, "difficulty hard: %s" % why
            picked = (picked + " | " if picked else "") + why
        ok, s, why = self._online_row(self.ONLINE_CREATE, self.ONLINE_TEAM_ROW, self.ONLINE_LOBBIES, "Create Team", 30.0, False)
        if not ok:
            return False, why
        # (no +0xFC3 check here: it still holds the old stage in the team lobby [live 12-07 M3: pos 0 while the lobby
        # read "Chapter 12 / Multi-instance test", form +152 = 11]; the stage cases' MI-LEVEL expect checks it)
        return True, "team lobby up: " + fmt_screen(s) + (" | " + picked if picked else "")

    SEL_STAGE = hs.GAME_STATE + 0xFC3    # u8: the chosen stage list position (online: the synced chapter) [FAST_PLAY 3]
    NO_SURVIVAL_ROW = (" (in Survival the row is there only on an OpenHoD build with survival-chapters, with a level installed that has a "
                       "Survival layout)")
    FORM_CHAPTER_ROW = 4                 # Create Team form: Chapter, the row above Create Team (5) [GT-2b NAV_NOTES]
    FORM_CHAPTER_WORD, FORM_DIFFICULTY_WORD = 152, 148      # the form's own words [live 12-07 M3; code sub_82403560]

    def form_chapter(self):
        """(chapter, list position) of GameData+0xFC3 through the stage list; (None, pos) when unreadable."""
        pos = self.mem.u8(self.SEL_STAGE)
        rows = stage_rows(self.mem)
        if pos == 0xFF and len(rows) > 256:   # (a position past the byte: which one can't be read here)
            pos = None
        return (rows[pos][1] if pos is not None and 0 <= pos < len(rows) else None), pos

    def _form_words(self, s):
        d = s.get("data")
        if not hs.is_ptr(d or 0):
            return {}
        return {o: self.mem.u32(d + o) for o in range(0, 512, 4)}

    def _form(self):
        """The Create Team form's values through the game API (menu.screen page.form), or None (off the form, or a
        build before API 22)."""
        s = self.settle()
        return s.get("form") if s["type"] == self.ONLINE_CREATE and isinstance(s.get("form"), dict) else None

    def _api_form_chapter(self, want, tap_wait, max_taps):
        """form_set_chapter on OpenHoD: the Chapter row stepped until the form's own chapter reads `want`."""
        try:
            rows = [e.get("chapter") for e in self.sense.batch([("stage.list", {})])[0] or []]   # (in list order)
        except Exception as e:  # noqa: BLE001
            return False, "stage.list: %s" % e
        if want not in rows:
            return False, "chapter %s is not in the stage list %s" % (want, rows)
        f = self._form()
        if f and f.get("chapter") == want:   # (also Survival without a Chapter row: it plays chapter 1)
            return True, "the form reads chapter %s already" % want
        ok, why = self.move_to(self.FORM_CHAPTER_ROW)
        if not ok:
            return False, "form row %d (Chapter): %s%s" % (self.FORM_CHAPTER_ROW, why, self.NO_SURVIVAL_ROW if self.is_survival() else "")
        goal, seen, stuck = rows.index(want), [], 0
        tap = 0
        while tap <= max_taps:
            f = self._form()
            pos = f.get("chapter_pos") if f else None
            if tap == 0 and pos is not None:   # (a long list: as many taps as it is far, and some)
                max_taps = max(max_taps, abs(goal - pos) + 20)
            tap += 1
            if pos is None:
                return False, "the form's chapter is not readable (game API 22 menu.screen page.form): %s" % fmt_screen(self.read())
            if f.get("chapter") == want:
                return True, "the form reads chapter %s (list position %d): %s" % (want, pos, " ".join(seen[-12:]) or "no tap")
            if pos == goal:
                return False, "list position %d reads chapter %s, not %s" % (pos, f.get("chapter"), want)
            btn = "R" if goal > pos else "L"
            self.press(btn)
            self.sleep(tap_wait)
            now = (self._form() or {}).get("chapter_pos")
            seen.append("%s:%s->%s" % (btn, pos, now))
            stuck = stuck + 1 if now is None or abs(goal - now) >= abs(goal - pos) else 0
            if stuck > 4:
                break
        return False, "the form did not reach chapter %s (list position %d; %s): %s" % (
            want, goal, "has the level a Survival layout?" if self.is_survival() else "locked in this save?", " ".join(seen[-12:]))

    def _api_form_hard(self, tap_wait):
        """form_set_hard on OpenHoD."""
        f = self._form()
        if not f or f.get("hard") is None:
            return False, "the form's difficulty is not readable (game API 22 menu.screen page.form)"
        if f["hard"]:
            return True, "Difficulty row: Hard already"
        if not f.get("hard_offered"):
            return False, "the form offers no Hard (chapter 6 not cleared on Normal in this save)"
        self.press("R")
        self.sleep(tap_wait)
        f = self._form() or {}
        return (True, "Difficulty row: Normal -> Hard") if f.get("hard") else (
            False, "Right on the Difficulty row: the form still reads %s" % f)

    def form_set_chapter(self, want, tap_wait=1.0, max_taps=40):
        """On the Create Team form (page 7): on the Chapter row (4) find the one form word Right moves, then step it
        with Right/Left to the stage list position of chapter `want`, reading back after every tap. (ok, why); the
        why names every value seen."""
        s = self.settle()
        if s["type"] != self.ONLINE_CREATE:
            return False, "not on the Create Team form (page %d): %s" % (self.ONLINE_CREATE, fmt_screen(s))
        if self.sense is not None:
            return self._api_form_chapter(want, tap_wait, max_taps)
        rows = [c for _, c in stage_rows(self.mem)]
        if want not in rows:
            return False, "chapter %s is not in the stage list %s" % (want, rows)
        # The Chapter row is the one above Create Team (row 4) [GT-2b NAV_NOTES 12-05: from Create Team, U then R until
        # the field reads the chapter]. +0xFC3 does not follow it before Create Team [live 12-07 M1f: Right on rows 0-4
        # moved only form data: +136 4->0, +140 0->1, +144 1->0, row 3 nothing, row 4 +152 0->6]. So the row's own
        # form word is stepped: it is the stage list position [live 12-07 M3].
        row, seen = self.FORM_CHAPTER_ROW, []
        ok, why = self.move_to(row)
        if not ok:
            return False, "form row %d (Chapter): %s%s" % (row, why, self.NO_SURVIVAL_ROW if self.is_survival() else "")
        s = self.settle()
        w0 = self._form_words(s)
        self.press("R")
        self.sleep(tap_wait)
        s = self.settle()
        w1 = self._form_words(s)
        if s["type"] != self.ONLINE_CREATE:
            return False, "Right on form row %d left the form: %s" % (row, fmt_screen(s))
        diff = [o for o in sorted(w0) if w1.get(o) != w0[o]]
        seen.append("row %d Right: %s" % (row, ", ".join("+%d %X->%X" % (o, w0[o], w1[o]) for o in diff) or "nothing"))
        if self.FORM_CHAPTER_WORD in diff:      # (the page data ends before 512: later words are other heap objects
            diff = [self.FORM_CHAPTER_WORD]     # that can change at the same time [live 12-07 M1 after SP menus])
        if len(diff) != 1:
            return False, "the Chapter row's form word is not one word: %s" % "; ".join(seen)
        off, d = diff[0], s["data"]
        goal = rows.index(want)
        btn, flips = "R", 0
        for _ in range(max(max_taps, abs(goal - self.mem.u32(d + off)) + 20)):   # (a long list: as many as it is far)
            v = self.mem.u32(d + off)
            if v == goal:
                return True, "form +%d = %d (stage list pos of chapter %s) on row %d: %s" % (
                    off, v, want, row, "; ".join(seen[-12:]))
            btn = "R" if goal > v else "L"
            self.press(btn)
            self.sleep(tap_wait)
            v2 = self.mem.u32(d + off)
            seen.append("%s: %d->%d" % (btn, v, v2))
            if abs(goal - v2) >= abs(goal - v):
                flips += 1
                if flips > 4:
                    break
        return False, "form +%d did not reach %d (chapter %s): %s" % (off, goal, want, "; ".join(seen[-12:]))

    FORM_DIFFICULTY_ROW = 3              # Create Team form: Difficulty, Normal -> Hard with Right [misc_gamecheck B2]
    # u8: chapter 6 cleared on Normal (save +14012 + 2*5); without it the form offers no Hard [code sub_824033C8]
    HARD_UNLOCK = 0x82937C66
    LOBBY_DIFFICULTY = 2353              # u8 in the lobby settings (LOBBY_PTR): 1 Normal, 2 Hard [code sub_824033C8]

    def form_set_hard(self, tap_wait=1.0):
        """On the Create Team form: Right once on the Difficulty row (a fresh form shows Normal); exactly one form word
        must move, else FAIL (the row is greyed, or it already showed Hard). (ok, why)."""
        s = self.settle()
        if s["type"] != self.ONLINE_CREATE:
            return False, "not on the Create Team form (page %d): %s" % (self.ONLINE_CREATE, fmt_screen(s))
        ok, why = self.move_to(self.FORM_DIFFICULTY_ROW)
        if not ok:
            return False, "form row %d (Difficulty): %s" % (self.FORM_DIFFICULTY_ROW, why)
        if self.sense is not None:
            return self._api_form_hard(tap_wait)
        w0 = self._form_words(self.settle())
        self.press("R")
        self.sleep(tap_wait)
        s = self.settle()
        w1 = self._form_words(s)
        if s["type"] != self.ONLINE_CREATE:
            return False, "Right on the Difficulty row left the form: %s" % fmt_screen(s)
        o = self.FORM_DIFFICULTY_WORD
        if (w0.get(o), w1.get(o)) != (0, 1):
            return False, "Right on the Difficulty row: form +%d %s -> %s, not 0 -> 1" % (o, w0.get(o), w1.get(o))
        return True, "Difficulty row: +%d 0->1" % o

    LOBBY_PTR = hs.GAME_STATE + 0x4B1C   # -> lobby settings; +4 u8: 1 co-op, 0 Survival [code sub_8240B700]
    ALONE_WAIT = 10.0                    # Finalize with a guest in leaves page 14 for 12 [live 12-07 M1c]

    def is_survival(self):
        if self.sense is not None:
            return (self.read().get("lobby") or {}).get("mode") == "survival"
        p = self.mem.u32(self.LOBBY_PTR)
        return bool(hs.is_ptr(p or 0)) and self.mem.u8(p + 4) == 0

    # The online lobby after Finalize Team: 12 the host's, 13 the guest's. Left row 0 (Preparations, A) opens the right
    # column: state u32 data+100 = 1, cursor data+96, row 0 Change Characters -> page 30 [code 824077B8, 82405AD0;
    # the guest's left row is a guess]. 15 is the guest's waiting page before 13 [guess].
    PREP_PAGES, PREP_STATE, PREP_CURSOR = (12, 13), 100, 96
    # While the column is open (state 1) U / D move its cursor and A takes its row; the left cursor stays on 0. Character
    # Select leaves with the lobby's last page = 30 on a pick and on B alike (82411980), and the lobby page made next
    # opens with the column open on row 0 (constructors 82407260, 824057E0): so after `lobby chars` it is open until a
    # B. State 2 is a question (Disband / Leave, or the game's own). A B with the column closed does nothing, unless
    # this player is Ready: then it takes Ready back. [code]
    READY_ROW, READY_CURSOR = 1, 2

    def _prep(self):
        """The lobby's right column (state, cursor): game memory, or on an OpenHoD run menu.screen's page "column"
        (lobby-column build). (None, None) when it can't be read."""
        s = self.settle()
        if self.sense is not None:
            col = s.get("column")
            if not isinstance(col, dict):
                return None, None
            return col.get("state"), col.get("cursor")
        data = s.get("data")
        if not hs.is_ptr(data or 0):
            return None, None
        return self.mem.u32(data + self.PREP_STATE), self.mem.u32(data + self.PREP_CURSOR)

    def _close_column(self):
        """Pages 12/13: B out of the right column, so U / D / A act on the left rows. Nothing is pressed when it is
        closed, or can't be read (a build without the page's column). (ok, why)."""
        for _ in range(3):
            state = self._prep()[0]
            if state == 2:
                return False, "a question is open in the lobby: %s" % fmt_screen(self.read())
            if state != 1:
                return True, ""
            self.press("B")
            end = self.now() + 3.0
            while self._prep()[0] == 1 and self.now() < end:
                self.sleep(0.25)
        return self._prep()[0] != 1, "the lobby's right column stays open after 3 B: %s" % fmt_screen(self.read())

    def lobby_ready(self, timeout=30.0):
        """This player's Ready in the online lobby (12 the host's page, 13 the guest's): left row 1, one A, never a
        second one (it takes the guest's Ready back and starts the host's game). Ready shows as the left cursor on row
        2, where only Ready puts it. Already Ready: nothing is pressed. (ok, why)."""
        ok, s, why = self._await_type(self.PREP_PAGES, timeout, "lobby ready")
        if not ok:
            return False, why
        if s["msgbox"]:
            return False, "message box open in the lobby: %s" % fmt_screen(s)
        ok, why = self._close_column()
        if not ok:
            return False, why
        if self.read()["cursor"] == self.READY_CURSOR:
            return True, "already Ready: %s" % fmt_screen(self.read())
        ok, why = self.move_to(self.READY_ROW)
        if not ok:
            return False, "left row %d (Ready): %s" % (self.READY_ROW, why)
        self.press("A")
        end = self.now() + 6.0
        s = self.read()
        while s["cursor"] != self.READY_CURSOR and self.now() < end:
            self.sleep(0.25)
            s = self.read()
        if s["type"] in self.PREP_PAGES and s["cursor"] == self.READY_CURSOR:
            return True, "Ready: %s" % fmt_screen(s)
        return False, "A on Ready did nothing in 6 s (not pressed again): %s" % fmt_screen(s)

    def lobby_chars(self, cid=None, pick=False, timeout=30.0, uuid=None, colour=None, look=None):
        """Open Character Select (page 30) from the online lobby; with cid (or, on an OpenHoD run, uuid: the row whose
        character has that UUID, menu.char_select) put the cursor on that character's row, and with pick take it (A,
        then the colour: `colour` 0-7, or `look`, a look's UUID (API 29), else the one its picker opens on). The game refuses a pick another member has in
        the same colour (824022D0), so two players on one character need two colours. A guest's pick waits for the
        host's answer: a character the host hasn't installed is refused (back to the list, a notice; builds before fork
        eb403ee never answer, B-fork-guest-pick-no-answer).
        (ok, why)."""
        if colour is not None and (self.sense is None or not pick or not 0 <= colour <= 7):
            return False, "lobby chars --colour 0-7 needs --pick and an OpenHoD run (menu.char_select's colour)"
        if look is not None and (self.sense is None or not pick or colour is not None):
            return False, "lobby chars --look needs --pick, no --colour and an OpenHoD run (menu.char_select's entries)"
        if uuid is not None and self.sense is None:
            return False, "lobby chars --uuid needs an OpenHoD run (menu.char_select's rows)"
        ok, s, why = self._await_type(self.PREP_PAGES, timeout, "lobby chars")
        if not ok:
            return False, why
        ok, why = self.move_to(0)
        if not ok:
            return False, "left row 0 (Preparations): %s" % why
        state, _cur = self._prep()
        if state is None:
            return False, "the lobby's right column can't be read (%s): %s" % (
                "no menu.screen page column: an OpenHoD build with lobby-column needed" if self.sense is not None
                else "no page data", fmt_screen(self.read()))
        if state != 1:
            self.press("A")
            self.sleep(1.5)
            if self._prep()[0] != 1:
                return False, "A on Preparations did not open the right column: %s" % fmt_screen(self.read())
        for _ in range(4):
            if self._prep()[1] == 0:
                break
            self.press("U")
            self.sleep(1.2)
        cur = self._prep()[1]
        if cur != 0:
            return False, "right column cursor stays %s, not 0 (Change Characters)" % cur
        self.press("A")
        ok, s, why = self._await_type((30,), 8.0, "Change Characters")
        if not ok:
            return False, why
        if cid is None and uuid is None:
            return True, "character select: " + fmt_screen(s)
        if self.sense is not None:
            rows = s.get("select") or []
            want = (lambda r: str(r.get("uuid") or "").lower() == uuid.lower()) if uuid is not None else \
                (lambda r: r.get("run") == cid)
            hit = [i for i, r in enumerate(rows) if want(r)]
            what = uuid if uuid is not None else "id %d" % cid
            if not hit:
                return False, "%s is not a Character Select row (%d rows)" % (what, len(rows))
            pos = hit[0]
        else:
            ids = [c for _, c in char_rows(self.mem)]
            if cid not in ids:
                return False, "character id %s is not in the table %s" % (cid, ids)
            pos, what = ids.index(cid), "id %d" % cid
        if pick:
            ok, why = self.select(row=pos, colour=colour, look=look)
            return ok, "%s: %s" % (what, why)
        ok, why = self.move_to(pos)
        return ok, "cursor on %s (row %d): %s" % (what, pos, why)

    def lobby_start(self, presses=6, timeout=30.0):
        """From the team lobby (page 14) to the stage: row 1 over and over, never any other row.

        Why [live 2026-12-06 22:13, boss_checks AB6 and misc B1/B2]: Finalize Team (row 1) changes nothing on the page,
        and the stage manager then sat at "about to start, stage 4294967295" for 120 s: the lobby still needs Ready
        and Start the Game. The co-op harness did Finalize, Ready, Start as "Down, A" three times (work/multi_instance
        nav.json), which fits one row that changes its text (the cursor goes back to row 0 after each press, so "Down"
        is row 1 each time) [code/guess: not seen in a game; run LK13 to see the rows after each press]. Row 2 is
        Disband This Team and is never pressed: before each A the cursor is moved onto row 1 and a page with a
        different row count than the learned 3 stops the walk. Stops when the loading page (34/35) or a stage shows.
        On the host's page 12 the right column is closed first: it is open after `lobby chars` (_close_column).
        (ok, why)."""
        s = self.settle()
        if s.get("unreadable"):
            return False, "game memory unreadable (game closed or crashed?)"
        if s["type"] not in self.LOBBY_TYPES:
            return False, "not on the team lobby (page %s): %s" % ("/".join(map(str, self.LOBBY_TYPES)), fmt_screen(s))
        steps = []
        for i in range(presses):
            s = self.read()
            if s["presence"] in (4, 5) or s["type"] in (34, 35):
                break
            if s["type"] not in self.LOBBY_TYPES:
                return False, "left the team lobby for page %s after %d presses: %s" % (s["type"], i, fmt_screen(s))
            if s["msgbox"]:
                return False, "message box open in the lobby after %d presses: %s" % (i, fmt_screen(s))
            if s["type"] == self.LOBBY_TYPE and s["rows"] is not None and len(s["rows"]) != 3:
                return False, "the lobby has %d rows now (3 known: Disband must stay untouched): %s" % (
                    len(s["rows"]), fmt_screen(s))
            if s["type"] in self.PREP_PAGES:
                ok, why = self._close_column()
                if not ok:
                    return False, why
            # (one D or U per look, never a retry: a retried D that was only late would carry the cursor on to row 2)
            ok_rows = self.LOBBY_OK_ROWS.get(s["type"], (self.LOBBY_ROW,))
            for _ in range(2):
                s = self.read()
                if s["cursor"] is None:
                    return False, "cursor unknown on the team lobby: %s" % fmt_screen(s)
                if s["cursor"] in ok_rows:
                    break
                self.press("D" if s["cursor"] < min(ok_rows) else "U")
                self.sleep(3.0)                    # (long enough for a slow frame to take it)
            self.sleep(1.5)
            s = self.read()
            now_rows = self.LOBBY_OK_ROWS.get(s["type"], ())    # (the page now: 12 -> 14 makes row 2 Disband)
            if s["cursor"] not in now_rows or s["type"] not in self.LOBBY_TYPES or s["msgbox"]:
                return False, "the cursor is not on row %s of page %s (Disband is never pressed): %s" % (
                    "/".join(map(str, now_rows)) or "-", s["type"], fmt_screen(s))
            finalize = s["type"] == self.LOBBY_TYPE and self.is_survival()
            self.press("A")
            steps.append(fmt_screen(self.read()))
            self.sleep(3.5 if i == 0 else 2.0)     # (Finalize waits for the members; the later presses answer sooner)
            if finalize:       # (the game refuses Survival's Finalize Team with one member: no message, page unchanged)
                end = self.now() + self.ALONE_WAIT
                while self.read()["type"] == self.LOBBY_TYPE and self.now() < end:
                    self.sleep(0.5)
                s = self.read()
                if s["type"] == self.LOBBY_TYPE and s["presence"] not in (4, 5):
                    return False, ("Survival needs 2+ members: Finalize Team did nothing for %.0f s (the game refuses "
                                   "it with one member, sub_8240B700): %s" % (self.ALONE_WAIT, fmt_screen(s)))
        s = self.wait_stage(timeout)
        if s["presence"] in (4, 5) and self._players():
            return True, "stage after %d presses of row %d: %s" % (len(steps), self.LOBBY_ROW, fmt_screen(s))
        return False, "no stage %s after %d presses of row %d (last: %s)" % (
            self.waited, len(steps), self.LOBBY_ROW, fmt_screen(s))

    def learn_pair(self, data):
        a = self.mem.raw(data, 1024) or b""
        self.press("D")
        self.sleep(0.6)
        b = self.mem.raw(data, 1024) or b""
        self.press("U")
        self.sleep(0.6)
        c = self.mem.raw(data, 1024) or b""
        n = min(len(a), len(b), len(c)) // 4
        cands = set()
        for i in range(n):
            va, vb, vc = (struct.unpack_from(">i", x, 4 * i)[0] for x in (a, b, c))
            if va == vc and 0 <= va < 256 and (vb == va + 1 or (vb == 0 and va > 0)):
                cands.add(4 * i)
        return cands

    def learn_chat(self, open_btn="BACK", close_btn="B"):
        """In a stage: window objects read twice (noise), open_btn, read, close_btn, read. The one word of one
        window that is steady, changes on open and comes back on close is the chat wheel's state -> menus.json
        "_chat_wheel". Prints every candidate when there are several (nothing saved then)."""
        s = self.read()
        if s["presence"] not in (4, 5) or s["book"] not in (None, "closed") or s.get("sysmenu"):
            return False, "not in a stage with no menu open (%s)" % fmt_screen(s)

        def snap():
            return {(w["addr"], w["vt"]): w["words"] for w in windows(self.mem, 256)}

        # warm-up: the first open sets layout words once and leaves them [live 2026-12-06: the START-menu class
        # object +0xF0..+0xFC 0 -> 0x00010003.. on the first BACK, kept after B]; measure on the second open
        self.press(open_btn)
        self.sleep(0.8)
        self.press(close_btn)
        self.sleep(0.8)
        a = snap()
        self.sleep(0.4)
        a2 = snap()
        self.press(open_btn)
        self.sleep(0.8)
        b = snap()
        self.press(close_btn)
        self.sleep(0.8)
        c = snap()
        closer = close_btn
        back = sum(1 for k, wa in a.items() if k in b and k in c
                   for i, (x, y, z) in enumerate(zip(wa, b[k], c[k])) if i and x != y and z == x)
        if not back and open_btn != close_btn:    # (nothing came back on close_btn: maybe open_btn toggles it)
            self.press(open_btn)
            self.sleep(0.8)
            c, closer = snap(), open_btn
            if not any(k in c and k in b and i < len(c[k]) and y != x and c[k][i] == x
                       for k, wa in a.items() if k in b for i, (x, y) in enumerate(zip(wa, b[k])) if i):
                self.press(close_btn)       # (that BACK may have opened it again: close it before failing)
                self.sleep(0.8)
        if not a:
            return False, "no window objects found (window vtables %s)" % ", ".join("%08X" % v for v in WINDOW_VTS)
        cands, opened = [], []
        for k, wa in a.items():
            if k not in a2 or k not in b:
                continue
            for i, (x, x2, y) in enumerate(zip(wa, a2[k], b[k])):
                if i == 0 or x != x2 or y == x:
                    continue
                opened.append((k, i, x, y))
                if k in c and i < len(c[k]) and c[k][i] == x:
                    cands.append((k, i, x, y))
        show = lambda lst: "; ".join("%08X(%s)+0x%X %d->%d" % (k[0], "%08X" % k[1], 4 * i, x, y)
                                     for k, i, x, y in lst[:12])
        if len(cands) != 1:
            # several: prefer a small state word (2/3, 0/1 style) when exactly one is
            small = [t for t in cands if t[2] < 16 and t[3] < 16]
            if len(small) == 1:
                cands = small
            else:
                return False, ("no window word changed on %s and came back on %s (changed on %s: %s)" % (
                    open_btn, closer, open_btn, show(opened) or "none") if not cands else
                    "%d candidates, not saved: %s" % (len(cands), show(cands)))
        (addr, vt), i, x, y = cands[0]
        self.learned["_chat_wheel"] = {"vt": "%08X" % vt, "off": 4 * i, "open": y, "closed": x,
                                       "class": WINDOW_VTS[vt], "addr_seen": "%08X" % addr, "close": closer}
        save_learned(self.learned)
        return True, "chat wheel: window %08X (%s) word +0x%X %d closed / %d open -> %s" % (
            addr, WINDOW_VTS[vt], 4 * i, x, y, LEARNED)

    def input_ok(self):
        """True when the open page's cursor answers: Down moves it (then Up puts it back), or else Up moves it (then
        Down back: the last row of a list that doesn't wrap). True with no cursor or a one-row page."""
        s = self.read()
        if s["cursor"] is None:
            return True
        n_rows = len(s.get("rows") or [])
        if n_rows == 1:
            return True
        for go, back in (("D", "U"), ("U", "D")):
            self.press(go)
            n = self.wait_change(s, ("cursor", "type", "page"), 2.0)
            if n is not None:
                if n["cursor"] != s["cursor"] and n["page"] == s["page"]:
                    self.press(back)
                    self.wait_change(n, ("cursor",), 2.0)
                return True
        return False

    def count_rows(self, most=16):
        """Rows of the open page: Down until the cursor wraps to a row seen before or stops; then back to row 0."""
        s = self.read()
        if s["cursor"] is None:
            return None
        seen, drops = [s["cursor"]], 0
        while len(seen) <= most:
            self.press("D")
            n = self.wait_change(s, ("cursor", "type", "page"))
            if n is None:
                drops += 1
                if drops >= 2:      # (two quiet presses: the last row, no wrap)
                    break
                continue
            if n["page"] != s["page"]:
                return None
            s, drops = n, 0
            if s["cursor"] in seen:
                break
            seen.append(s["cursor"])
        self.move_to(0)
        return max(seen) + 1

    def explore(self, rows=None, depth=2, skip=None, log=None, shot=None):
        """From the open page: follow each row (rows, default all) with A, depth pages deep, and back with B. On each
        new page: ui learn (cursor), the row count, then its rows. A message box is answered with B (never A); a row
        that starts a stage is noted and the walk stops there. Pages already in ROWS are not opened further.
        Saves into menus.json: per handler cursor/type/rows_n, and "_edges" {type: {row: type | "msgbox" | "skipped" |
        "stage" | "nothing", "B": type}} that goto uses. Returns (ok, report lines)."""
        log = log or self.log
        shot_seen = set()
        edges = self.learned.setdefault("_edges", {})
        skip = set(skip or ())
        out = []

        def note(t, key, val):
            edges.setdefault(str(t), {})[str(key)] = val
            save_learned(self.learned)

        def page_info(s):
            if s["cursor"] is None and hs.is_ptr(s.get("data", 0)):
                ok, why = self.learn()
                out.append("  learn page %s: %s" % (s["type"], why))
                s = self.settle()
            if s["cursor"] is None:
                return s, None
            n = self.count_rows()
            key = "%08X" % s["handler"]
            if n and key not in ("00000000",):
                self.learned.setdefault(key, {}).update(type=s["type"], rows_n=n)
                save_learned(self.learned)
            return self.settle(), n

        def walk(d, row_list):
            s = self.settle()
            t = s["type"]
            s, n = page_info(s)
            pic = ""
            if shot is not None and t not in shot_seen:   # (one picture per page type: what the page shows)
                shot_seen.add(t)
                try:
                    pic = " shot " + shot("explore_page%s" % t)
                except Exception as e:  # noqa: BLE001  (a missing picture never stops the walk)
                    pic = " (no shot: %s)" % e
            out.append("page %s (%s) handler %08X cursor %s rows %s%s" % (t, s["name"], s["handler"],
                                                                           s.get("cursor_off"), n, pic))
            if not n or d <= 0:
                return True
            for r in (row_list if row_list is not None else range(n)):
                if (t, r) in skip or r >= n:
                    continue
                ok, why = self.move_to(r)
                if not ok and why == SKIPPED % r:
                    note(t, r, "skipped")
                    out.append("  row %d: %s" % (r, why))
                    continue
                if not ok:
                    out.append("  row %d: %s" % (r, why))
                    return False
                ok, n2, why = self.confirm("A", retry=False)
                if not ok:
                    if self.input_ok():
                        note(t, r, "nothing")
                        out.append("  row %d: nothing changed" % r)
                        continue
                    # (the cursor no longer moves: something the menu read doesn't show took the input [live
                    # 2026-12-06: main menu row 7]; one B, then stop if it still doesn't answer)
                    note(t, r, "blocks input")
                    self.press("B")
                    self.sleep(2.0)
                    if self.input_ok():
                        out.append("  row %d: input blocked until B (an overlay the menu read doesn't see)" % r)
                        continue
                    out.append("  row %d: input blocked, B did not free it: the walk stops here" % r)
                    return False
                if n2["msgbox"]:
                    note(t, r, "msgbox")
                    out.append("  row %d: message box (answered B)" % r)
                    self.press("B")
                    self.sleep(1.0)
                    if self.read()["msgbox"]:
                        self.press("B")
                        self.sleep(1.0)
                    continue
                if n2["presence"] in (4, 5) or n2["type"] in (34, 35):
                    note(t, r, "stage")
                    out.append("  row %d: starts a stage: the walk stops here" % r)
                    return False
                n2 = self.settle()
                t2 = n2["type"]
                if n2["page"] == s["page"] and t2 == t:
                    note(t, r, "same page")
                    out.append("  row %d: same page (a sub-state; B)" % r)
                    self.press("B")
                    self.sleep(1.0)
                    if self.settle()["type"] != t:     # (that B went up a level: back down, or stop)
                        ok, why = self.goto(t)
                        if not ok:
                            out.append("  lost the page after B: " + why)
                            return False
                        s = self.settle()       # (goto may open a new page object)
                    continue
                note(t, r, t2)
                out.append("  row %d -> page %s (%s)" % (r, t2, n2["name"]))
                if t2 not in ROWS and t2 not in (30, 32) and d > 1:
                    if not walk(d - 1, None):
                        return False
                ok, n3, why = self.confirm("B")
                n3 = self.settle()
                if n3["type"] == t:
                    note(t2, "B", t)
                    continue
                out.append("  B from %s went to %s: goto %s" % (t2, n3["type"], t))
                ok, why = self.goto(t)
                if not ok:
                    out.append("  lost the way back: " + why)
                    return False
                s = self.settle()
            return True

        s = self.settle()
        if s["presence"] in (4, 5) or s["book"] not in ("open",):
            return False, ["explore needs an open menu page (%s)" % fmt_screen(s)]
        ok = walk(depth, rows)
        for ln in out:
            log(ln)
        return ok, out

    def learn(self, force=False):
        """Down then Up, twice: the one data word that went +1 and back both times is the cursor -> menus.json under
        the handler. A code-read offset is not overridden unless force."""
        s = self.settle()
        if not hs.is_ptr(s.get("data", 0)):
            return False, "no open page"
        cands = self.learn_pair(s["data"]) & self.learn_pair(s["data"])   # (a word that stepped both times)
        if not cands:
            return False, "no word stepped +1 and back (the list may have one row, or presses were dropped)"
        if len(cands) > 1:
            return False, "several words stepped: data+%s; not saved (read the handler, or run again)" % sorted(cands)
        off = cands.pop()
        key = "%08X" % s["handler"]
        static = HANDLERS.get(s["handler"], (0, None))[1]
        if static is not None and static != off and not force:
            return False, "learned data+%d but the code-read cursor is data+%d (%s); not saved (--force saves)" % (
                off, static, HANDLERS[s["handler"]][3])
        self.learned.setdefault(key, {})["cursor"] = off
        self.learned[key]["type"] = s["type"]
        save_learned(self.learned)
        return True, "page %s handler %s: cursor data+%d -> %s" % (s["type"], key, off, LEARNED)


def online_check(learned=None):
    """(ok, lines): the online start's pages and rows against the learned file (no game): rows_n of pages 2, 3, 7, a
    cursor word for each, and the edges Multiplayer -> Match Setup -> Create a Team -> the lobby / Quick Match."""
    learned = load_learned() if learned is None else learned
    D, out, ok = Driver, [], True
    edges = learned.get("_edges") or {}

    def page(t):
        for k, v in learned.items():
            if isinstance(v, dict) and v.get("type") == t:
                return k, v
        return None, {}

    def need(good, text):
        nonlocal ok
        ok = ok and bool(good)
        out.append(("  ok  " if good else "  BAD ") + text)
    for t, rows, label in ((D.ONLINE_PAGE, 2, "Multiplayer"), (D.ONLINE_SETUP, 3, "Match Setup"),
                           (D.ONLINE_CREATE, 6, "Create a Team")):
        k, v = page(t)
        h = int(k, 16) if k else 0
        cur = v.get("cursor", HANDLERS.get(h, (0, None))[1])
        need(v.get("rows_n") is not None and v["rows_n"] >= rows, "page %d (%s) learned with %s rows (>= %d)" % (
            t, label, v.get("rows_n"), rows))
        need(cur is not None, "page %d has a cursor word (data+%s)" % (t, cur))
    e2, e3, e7 = edges.get(str(D.ONLINE_PAGE), {}), edges.get(str(D.ONLINE_SETUP), {}), edges.get(str(D.ONLINE_CREATE), {})
    for name, r in D.ONLINE_MODES.items():
        need(e2.get(str(r)) == D.ONLINE_SETUP, "Multiplayer row %d (%s) -> Match Setup 3" % (r, name))
    need(e3.get(str(D.ONLINE_CREATE_ROW)) == D.ONLINE_CREATE, "Match Setup row %d (Create a Team) -> page 7" % D.ONLINE_CREATE_ROW)
    need(e3.get(str(D.ONLINE_QUICK_ROW)) == D.ONLINE_QUICK, "Match Setup row %d (Quick Match) -> page 5" % D.ONLINE_QUICK_ROW)
    need(isinstance(e7.get(str(D.ONLINE_TEAM_ROW)), int), "page 7 row %d (Create Team) opens a page (%s; the lobby is 14 "
         "[LK12 live])" % (D.ONLINE_TEAM_ROW, e7.get(str(D.ONLINE_TEAM_ROW))))
    k, v = page(14)
    need(v.get("rows_n") == 3, "team lobby 14 learned with 3 rows (Invite, Finalize, Disband; row 1 is pressed)")
    return ok, out


# ---------------------------------------------------------------------------------------------------- selftest
class SimMenu:
    """A menu book in a MemImage: title -> main menu (39) -> single player (40) -> character select (30). Pages switch
    on A by the ROWS table; B goes back. Every 4th press is dropped (the game's ~1 s rule)."""

    def __init__(self, m):
        self.m, self.t, self.n, self.drop = m, 0.0, 0, 4
        self.ui, self.pages = 0x50000000, {}
        m.blocks[0x50100000] = bytes(16)
        m.put(UI_PTR, ">I", 0x50100000)
        m.put(0x50100000, ">I", self.ui)
        m.blocks[self.ui] = bytes(1024)
        m.put(PRESENCE, ">B", 0)
        m.put(self.ui + 916, ">B", 3)
        m.blocks[0x50200000] = bytes(64)
        m.put(MSGBOX, ">I", 0x50200000)
        # character table: Soma, Alucard, Charlotte, Axe Armor (the last is never listed)
        # (one object in the game: +4/+8 the character records, +0x14 the stage's player handles)
        o, recs = hs.Mem(m).u32(CHAR_TABLE) or 0x50300000, 0x50310000
        m.put(CHAR_TABLE, ">I", o)
        m.put(o + 4, ">II", recs, recs + 4 * 808)
        m.blocks[recs] = bytes(4 * 808)
        for i, cid in enumerate((1, 2, 7, 16)):
            m.put(recs + 808 * i, ">I", cid)
        self.thunk = {39: 0x8243DB80, 40: 0x8243CCF8, 30: 0x82411588}
        self.offs = {t: HANDLERS[th][1] for t, th in self.thunk.items()}   # (kept: selftest blanks the table)
        self.page_type = None
        self.picker = False

    def open(self, t):
        page, data, vt = 0x51000000 + t * 0x10000, 0x51008000 + t * 0x10000, 0x51004000 + t * 0x10000
        if page not in self.m.blocks:
            self.m.blocks[page], self.m.blocks[data], self.m.blocks[vt] = bytes(160), bytes(1024), bytes(64)
        self.m.put(page, ">I", vt)
        self.m.put(vt + 12, ">I", self.thunk[t])
        self.m.put(page + 128, ">I", t)
        self.m.put(page + 156, ">I", data)
        if t == 30:
            self.m.put(data + 316, ">i", 3)
        self.m.put(self.ui + 832, ">I", 0)
        self.m.put(self.ui + 800, ">I", page)
        self.m.put(self.ui + 916, ">B", 5)
        self.m.put(PRESENCE, ">B", {39: 2, 40: 3, 30: 3}[t])
        self.page_type = t

    def main_box(self, text, kind, nxt):
        """The main menu's own box (sub_8243EFC8), text None: closed."""
        data = 0x51008000 + 39 * 0x10000
        self.m.blocks[0x50400000], self.m.blocks[0x50400100] = bytes(16), bytes(64)
        self.m.put(0x50400000, ">I", 0x50400100)
        self.m.put(0x50400100, ">I", text or 0)
        self.m.put(0x50400100 + 24, ">I", kind)
        self.m.put(data + 100, ">I", 3 if text else 0)
        self.m.put(data + 108, ">I", 0x50400000 if text else 0)
        self.m.put(data + 112, ">I", nxt)

    def cur_off(self):
        return self.offs[self.page_type]

    def press(self, btn):
        self.n += 1
        self.t += 1.0
        if self.drop and self.n % self.drop == 0:
            return          # dropped
        mem = hs.Mem(self.m)
        if self.page_type is None:
            if btn == "START":
                self.open(39)
            return
        data = 0x51008000 + self.page_type * 0x10000
        if self.page_type == 39 and mem.u32(data + 100) == 3:
            kind, nxt = mem.u32(0x50400100 + 24), mem.u32(data + 112)
            if btn == "A" and kind != 3 or btn == "B" and kind != 1:
                self.main_box(None, 0, 0)
                if btn == "A" and nxt == 5:   # (the exit box's yes: the book closes, the title)
                    self.m.put(self.ui + 916, ">B", 3)
                    self.m.put(PRESENCE, ">B", 0)
                    self.page_type = None
            return
        c = mem.s32(data + self.cur_off())
        rows = len(ROWS.get(self.page_type, [])) or 3
        if self.n in (1, 2) and self.drop == 0:   # (learn decoy: a word that steps with the first pair only)
            self.m.put(data + 200, ">i", 1 if self.n == 1 else 0)
        if btn == "D":
            self.m.put(data + self.cur_off(), ">i", (c + 1) % rows)
        elif btn == "U":
            self.m.put(data + self.cur_off(), ">i", (c - 1) % rows)
        elif btn == "A":
            if self.page_type == 30 and not self.picker:
                self.picker = True
                self.m.put(data + 348, ">I", 1)
            elif self.page_type == 30:
                self.picker = False
                self.m.put(data + 348, ">I", 0)
                self.m.put(hs.GAME_STATE + 0xFC1, ">B", char_rows(mem)[c][1])
                self.open(40)
            else:
                to = ROWS[self.page_type][c][1]
                if to in self.thunk:
                    self.open(to)
                elif to == 34:
                    self.m.put(self.ui + 916, ">B", 3)
                    self.m.put(PRESENCE, ">B", 5)
                    self.page_type = None
        elif btn == "B" and self.picker:
            self.picker = False
            self.m.put(data + 348, ">I", 0)
        elif btn == "B" and self.page_type in (40, 30):
            self.open(39 if self.page_type == 40 else 40)
        elif btn == "B" and self.page_type == 39:
            self.main_box(609, 2, 5)

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


class SimLobby(SimMenu):
    """The team lobby (page 14, rows Invite / Finalize / Disband). `reset`: the cursor goes back to row 0 after each
    action (the guess the co-op harness fits). Row 1 is Finalize, then Ready, then Start the Game (stage). Row 2 =
    Disband sets `disbanded`. Every 4th press dropped."""

    def __init__(self, m, reset=True):
        SimMenu.__init__(self, m)
        self.thunk[14], self.offs[14] = 0x8240B4C0, 80
        self.reset, self.phase, self.disbanded = reset, 0, False

    def sleep(self, s):
        self.t += s
        due = [x for x in getattr(self, "pending", []) if x <= self.t]
        self.pending = [x for x in getattr(self, "pending", []) if x > self.t]
        data = 0x51008000 + 14 * 0x10000
        for _ in due:
            self.m.put(data + 80, ">i", (hs.Mem(self.m).s32(data + 80) + 1) % 3)

    def open(self, t):
        if t != 14:
            return SimMenu.open(self, t)
        page, data, vt = 0x51000000 + 14 * 0x10000, 0x51008000 + 14 * 0x10000, 0x51004000 + 14 * 0x10000
        if page not in self.m.blocks:
            self.m.blocks[page], self.m.blocks[data], self.m.blocks[vt] = bytes(160), bytes(1024), bytes(64)
        self.m.put(page, ">I", vt)
        self.m.put(vt + 12, ">I", self.thunk[14])
        self.m.put(page + 128, ">I", 14)
        self.m.put(page + 156, ">I", data)
        self.m.put(self.ui + 832, ">I", 0)
        self.m.put(self.ui + 800, ">I", page)
        self.m.put(self.ui + 916, ">B", 5)
        self.m.put(PRESENCE, ">B", 6)
        self.page_type = 14

    def press(self, btn):
        self.sleep(0)
        if self.page_type != 14 or btn != "A":
            return SimMenu.press(self, btn) if self.page_type != 14 else self._move(btn)
        self.n += 1
        self.t += 1.0
        if self.drop and self.n % self.drop == 0:
            return
        data = 0x51008000 + 14 * 0x10000
        c = hs.Mem(self.m).s32(data + 80)
        if c == 2:
            self.disbanded = True
        elif c == 1:
            self.phase += 1
            if self.phase >= 3:
                self.m.put(self.ui + 916, ">B", 3)
                self.m.put(PRESENCE, ">B", 5)
                self.page_type = None
            elif self.reset:
                self.m.put(data + 80, ">i", 0)

    late = False          # seconds a D takes to land (a slow frame)

    def _move(self, btn):
        self.n += 1
        self.t += 1.0
        if self.late and btn == "D":
            self.pending = getattr(self, "pending", []) + [self.t + self.late]
            return
        if self.drop and self.n % self.drop == 0:
            return
        data = 0x51008000 + 14 * 0x10000
        c = hs.Mem(self.m).s32(data + 80)
        if btn == "D":
            self.m.put(data + 80, ">i", (c + 1) % 3)
        elif btn == "U":
            self.m.put(data + 80, ">i", (c - 1) % 3)


class SimOnline(SimLobby):
    """The online pages over the lobby sim: title -> 39 -> Multiplayer 2 -> Match Setup 3 -> Create a Team 7 -> lobby 14,
    or Quick Match 3 row 0 -> page 5 (then `quick_to` after `quick_after` seconds). Every 4th press dropped."""
    ON = {2: [3, 3, None], 3: [5, 6, 7], 7: [None] * 5 + [14], 5: []}
    BACKS = {2: 39, 3: 2, 7: 3, 5: 3}
    quick_to, quick_after, picks = 13, 6.0, None

    def __init__(self, m):
        SimLobby.__init__(self, m)
        self.thunk.update({2: 0x82409500, 3: 0x8240CDD8, 7: 0x82403390, 5: 0x51F00005})
        self.offs.update({2: 56, 3: 60, 7: 128, 5: 40, 13: 40})
        self.thunk[13] = 0x51F0000D
        self.picks, self.q0 = [], None

    def _page(self, t):
        page, data, vt = 0x51000000 + t * 0x10000, 0x51008000 + t * 0x10000, 0x51004000 + t * 0x10000
        if page not in self.m.blocks:
            self.m.blocks[page], self.m.blocks[data], self.m.blocks[vt] = bytes(160), bytes(1024), bytes(64)
        self.m.put(page, ">I", vt)
        self.m.put(vt + 12, ">I", self.thunk[t])
        self.m.put(page + 128, ">I", t)
        self.m.put(page + 156, ">I", data)
        self.m.put(self.ui + 832, ">I", 0)
        self.m.put(self.ui + 800, ">I", page)
        self.m.put(self.ui + 916, ">B", 5)
        self.m.put(PRESENCE, ">B", 2)
        self.page_type = t

    def open(self, t):
        if t in (2, 3, 7, 5, 13):
            self._page(t)
            if t == 5:
                self.q0 = self.t
            return
        return SimLobby.open(self, t)

    def sleep(self, s):
        SimLobby.sleep(self, s)
        if self.page_type == 5 and self.q0 is not None and self.t - self.q0 >= self.quick_after:
            self.q0 = None
            self.open(self.quick_to)

    def press(self, btn):
        t = self.page_type
        if t in (2, 3, 7, 5):
            self.n += 1
            self.t += 1.0
            if self.drop and self.n % self.drop == 0:
                return
            data = 0x51008000 + t * 0x10000
            c = hs.Mem(self.m).s32(data + self.offs[t])
            rows = len(self.ON[t]) or 1
            if btn in ("D", "U"):
                self.m.put(data + self.offs[t], ">i", (c + (1 if btn == "D" else -1)) % rows)
            elif btn == "A" and self.ON[t]:
                self.picks.append((t, c))
                to = self.ON[t][c]
                if to:
                    self.open(to)
            elif btn == "B":
                self.open(self.BACKS[t])
            return
        if t == 39 and btn == "A":
            c = hs.Mem(self.m).s32(0x51008000 + 39 * 0x10000 + 96)
            if c == 1:
                self.n += 1
                self.t += 1.0
                if not (self.drop and self.n % self.drop == 0):
                    self.open(2)
                return
        return SimLobby.press(self, btn)


class SimTree(SimMenu):
    """explore's selftest: pages the tables don't know. 39 row 1 -> page 91 (row 0 a message box, row 1 -> page 92);
    92 has two rows that do nothing. B goes up. Cursor words at data+96 (39, code-known), +60 (91), +44 (92)."""
    TREE = {39: [None, 91, None], 91: ["msg", 92], 92: [None, None]}
    UP = {91: 39, 92: 91}

    def __init__(self, m):
        SimMenu.__init__(self, m)
        self.drop = 0
        self.thunk.update({91: 0x51F00002, 92: 0x51F00030})
        self.offs.update({91: 60, 92: 44})

    def open(self, t):
        if t in (91, 92):
            self.m.put(hs.GAME_STATE + 0x1013, ">B", 2)
        SimMenu.open(self, 39 if t in (91, 92) else t)    # (sets the page memory; then the real type over it)
        page, data, vt = 0x51000000 + t * 0x10000, 0x51008000 + t * 0x10000, 0x51004000 + t * 0x10000
        if page not in self.m.blocks:
            self.m.blocks[page], self.m.blocks[data], self.m.blocks[vt] = bytes(160), bytes(1024), bytes(64)
        self.m.put(page, ">I", vt)
        self.m.put(vt + 12, ">I", self.thunk[t])
        self.m.put(page + 128, ">I", t)
        self.m.put(page + 156, ">I", data)
        self.m.put(self.ui + 800, ">I", page)
        self.page_type = t

    def press(self, btn):
        self.n += 1
        self.t += 1.0
        mem = hs.Mem(self.m)
        box = 0x50200000
        if mem.s32(box + 40) == -2:
            if btn == "B":
                self.m.put(box + 40, ">i", 0)
            return
        t = self.page_type
        rows = self.TREE[t]
        data = 0x51008000 + t * 0x10000
        c = mem.s32(data + self.offs[t])
        if btn in ("D", "U"):
            c = (c + (1 if btn == "D" else -1)) % len(rows)
            if rows[c] == "skip":     # (a row the game leaves out: the cursor jumps over it)
                c = (c + (1 if btn == "D" else -1)) % len(rows)
            self.m.put(data + self.offs[t], ">i", c)
        elif btn == "A" and rows[c] == "msg":
            self.m.put(box + 40, ">i", -2)
        elif btn == "A" and rows[c]:
            self.open(rows[c])
        elif btn == "B" and t in self.UP:
            self.open(self.UP[t])


class SimGear:
    """One equipment page as 823E6A78 / 823F4BE0 step it: modulo its rows, over row 4."""

    def __init__(self, m, page, data, th, off, type_, rows):
        self.m, self.at, self.rows, self.t = m, data + off, rows, 0.0
        vt = 0x51FE0000
        m.blocks[vt] = bytes(32)
        m.put(vt + 12, ">I", th)
        m.put(page, ">I", vt)
        m.put(page + 128, ">I", type_)
        m.put(self.at, ">i", 0)

    def press(self, btn):
        cur = struct.unpack(">i", self.m.read(self.at, 4))[0]
        for _ in range(self.rows):
            cur = (cur + (1 if btn == "D" else -1)) % self.rows
            if cur != 4:
                break
        self.m.put(self.at, ">i", cur)

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


def selftest():
    m, _ = hs.synth()
    m.blocks[hs.GAME_STATE] = bytes(0x2000)
    sim = SimMenu(m)
    mem = hs.Mem(m)
    log = []
    d = Driver(mem, sim.press, sleep=sim.sleep, now=sim.now, log=log.append, learned={})
    s = screen(mem, {})
    assert s["presence_name"] == "title" and s["book"] == "closed", s
    ok, why = d.goto("character")
    assert ok, why
    s = screen(mem, {})
    assert s["type"] == 30 and s["rows"] == ["Soma", "Alucard", "Charlotte"], s
    ok, why = d.select("charlotte")
    assert ok and mem.u8(hs.GAME_STATE + 0xFC1) == 7, (ok, why)
    assert screen(mem, {})["type"] == 40
    ok, why = d.goto("main")
    assert ok and screen(mem, {})["type"] == 39, why
    ok, why = d.select("bogus")
    assert not ok and "no row named" in why
    # learn: forget the main menu's cursor and find it again
    hs_saved = dict(HANDLERS)
    HANDLERS[0x8243DB80] = (0x8243DEE8, None, "main menu", "")
    global LEARNED
    keep, LEARNED = LEARNED, os.path.join(os.environ.get("TEMP", "."), "hs_menu_selftest.json")
    try:
        assert screen(mem, {})["cursor"] is None
        sim.n, sim.drop = 0, 0     # (no drop inside the learn presses; a decoy word steps in the first pair)
        ok, why = d.learn()
        assert ok and d.learned["8243DB80"]["cursor"] == 96, why
        assert screen(mem, d.learned)["cursor"] is not None
    finally:
        HANDLERS.update(hs_saved)
        LEARNED = keep
    # the main menu's own box, from memory: its words, goto closes it, a notice with only A gets A, goto title says yes
    c39, drop, n39, sim.drop = mem.s32(0x51008000 + 39 * 0x10000 + 96), sim.drop, sim.n, 0
    sim.open(39)
    sim.main_box(609, 2, 5)
    s = screen(mem, {})
    assert s["msgbox"] and s["main_box"] == dict(text=609, kind=2, next=5) and "text 609" in fmt_screen(s), s
    ok, why = d.goto("single")
    assert ok and sim.page_type == 40, why
    sim.open(39)
    sim.main_box(397, 1, 0)
    ok, why = d.goto("main")
    assert ok and "its own box closed" in why and sim.page_type == 39 and not screen(mem, {})["msgbox"], why
    ok, why = d.goto("title")
    assert ok and d.where(screen(mem, {})) == "title", why
    sim.open(39)
    sim.drop, sim.n = drop, n39      # (the drop pattern below is unchanged)
    m.put(0x51008000 + 39 * 0x10000 + 96, ">i", c39)
    # explore: main menu row 1 -> unknown page 91 (2 rows: a message box, then unknown page 92 of 2 rows)
    c39 = mem.s32(0x51008000 + 39 * 0x10000 + 96)     # (put back after, so the drop pattern below is unchanged)
    tree = SimTree(m)
    dt = Driver(mem, tree.press, sleep=tree.sleep, now=tree.now, log=log.append, learned={})
    keep, LEARNED = LEARNED, os.path.join(os.environ.get("TEMP", "."), "hs_menu_selftest.json")
    try:
        tree.open(39)
        ok, rep = dt.explore(rows=[1], depth=3)
        e = dt.learned.get("_edges", {})
        assert ok and e.get("39", {}).get("1") == 91 and e.get("91", {}).get("0") == "msgbox", (rep, e)
        assert e["91"].get("1") == 92 and e["92"].get("B") == 91 and e["91"].get("B") == 39, (rep, e)
        assert dt.learned["51F00002"]["rows_n"] == 2 and dt.learned["51F00030"]["rows_n"] == 2, dt.learned
        tree.open(39)
        ok, why = dt.goto(92)       # (over the learned edges)
        assert ok and screen(mem, dt.learned)["type"] == 92, why
        assert screen(mem, dt.learned)["rows"] == ["row 0", "row 1"]
        # back: one level up, then up to a named page; at the main menu's level B does nothing more than the sim allows
        ok, why = dt.back()
        assert ok and screen(mem, dt.learned)["type"] == 91, why
        ok, why = dt.back(to="main")
        assert ok and screen(mem, dt.learned)["type"] == 39, why
        tree.open(92)
        ok, why = dt.back(times=2)
        assert ok and screen(mem, dt.learned)["type"] == 39, why
        # the equipment item list (type 24): ids from the vector, the cursor word of the open slot, armour icon words
        tree.open(39)
        page = 0x51000000 + 39 * 0x10000
        data = 0x51008000 + 39 * 0x10000
        m.put(page + 128, ">I", ITEM_LIST_TYPE)
        M, A, blk, vec = 0x52000000, 0x52000100, 0x52000200, 0x52001000
        for a_ in (M, A, blk, vec):
            m.blocks[a_] = bytes(0x800)
        m.put(0x8291D984, ">I", M)
        m.put(M + 4, ">I", A)
        m.put(A + 0x10, ">I", blk)
        m.put(blk + 8, ">I", 10)
        m.put(blk + 0x14 + 3 * 78 + 0x40, ">H", 123)
        m.put(data + 0x15C, ">i", 2)
        m.put(data + 0x160 + 8, ">i", 1)
        m.put(data + 0x1A8, ">II", vec, vec + 8)
        m.put(vec, ">II", 0x227 + 3, 0x30)
        si = screen(mem, {})
        assert si["type"] == ITEM_LIST_TYPE and si["cursor"] == 1 and len(si["rows"]) == 2, si
        assert si["extra"]["icons"] == {0x227 + 3: 123} and si["extra"]["ids"] == [0x22A, 0x30], si["extra"]
        assert item_icon(mem, 0x30) is None
        tree.open(92)
        ok, why = dt.back(times=2)
        assert ok and screen(mem, dt.learned)["type"] == 39, why
        # a row the game jumps over (Gear row 2 with Soma, live learn run 3): noted "skipped", the walk goes on
        SimTree.TREE[92] = [None, "skip", None]
        tree.open(92)
        ok, rep = dt.explore(rows=[0, 1, 2], depth=1)
        e = dt.learned["_edges"]["92"]
        assert ok and e.get("1") == "skipped" and e.get("2") == "nothing", (rep, e)
        # the equipment pages: the cursor from the code's own words, with nothing learned; row 4 a slot that can't be changed
        tree.open(39)
        was = mem.u32(page), mem.u32(page + 128)
        for th, off, t_, rows in ((0x823E55C0, 192, 19, 7), (0x823F3370, 200, 18, 8)):
            g = SimGear(m, page, data, th, off, t_, rows)
            dg = Driver(mem, g.press, sleep=g.sleep, now=g.now, log=log.append, learned={})
            assert [dg.move_to(r)[0] for r in (3, 5)] == [True, True] and mem.s32(data + off) == 5
            assert dg.move_to(4) == (False, SKIPPED % 4) and len(dg.read()["rows"]) == rows, dg.read()
            assert dg.move_to(rows - 1)[0] and dg.read()["cursor"] == rows - 1
        m.put(page, ">I", was[0])
        m.put(page + 128, ">I", was[1])
        tree.open(92)
    finally:
        SimTree.TREE[92] = [None, None]
        LEARNED = keep
    # team lobby: Finalize, Ready, Start the Game are row 1 three times; Disband (row 2) is never pressed
    for reset in (True, False):
        lob = SimLobby(m, reset)
        lob.open(14)
        m.put(0x51008000 + 14 * 0x10000 + 80, ">i", 2 if not reset else 0)   # (a cursor left on Disband: moved off)
        dl = Driver(mem, lob.press, sleep=lob.sleep, now=lob.now, log=log.append,
                    learned={"8240B4C0": {"cursor": 80, "rows_n": 3}})
        assert screen(mem, dl.learned)["rows"] == ["row 0", "row 1", "row 2"]
        ok, why = dl.lobby_start()
        assert ok and not lob.disbanded and lob.phase == 3, (reset, ok, why, lob.phase, lob.disbanded)
    lob = SimLobby(m)
    lob.open(14)
    dl = Driver(mem, lob.press, sleep=lob.sleep, now=lob.now, log=log.append,
                learned={"8240B4C0": {"cursor": 80, "rows_n": 4}})
    ok, why = dl.lobby_start()
    assert not ok and "4 rows" in why and lob.phase == 0 and not lob.disbanded, why     # (other layout: stop)
    lob = SimLobby(m)
    lob.phase = -50       # (Start never comes: gives up after the press cap, Disband still untouched)
    lob.open(14)
    dl = Driver(mem, lob.press, sleep=lob.sleep, now=lob.now, log=log.append,
                learned={"8240B4C0": {"cursor": 80, "rows_n": 3}})
    ok, why = dl.lobby_start(presses=4, timeout=3.0)
    assert not ok and "no stage" in why and not lob.disbanded, why
    for late in (1.6, 2.2, 2.9):    # a slow D: lands inside, past, or at the end of the 3 s look; never on an A
        lob = SimLobby(m)
        lob.late = late
        lob.open(14)
        dl = Driver(mem, lob.press, sleep=lob.sleep, now=lob.now, log=log.append,
                    learned={"8240B4C0": {"cursor": 80, "rows_n": 3}})
        ok, why = dl.lobby_start(presses=6, timeout=3.0)
        assert not lob.disbanded, (late, ok, why, lob.phase)
    # online start: from the title over the learned pages (the real menus.json rows) to the team lobby / Quick Match
    ok, lines = online_check()
    assert ok, lines
    real = load_learned()
    for role, mode in (("create", "coop"), ("create", "survival"), ("quick", "coop")):
        on = SimOnline(m)
        m.put(PRESENCE, ">B", 0)
        m.put(on.ui + 916, ">B", 3)
        on.page_type = None
        do = Driver(mem, on.press, sleep=on.sleep, now=on.now, log=log.append, learned=real)
        ok, why = do.online_start(role, mode, timeout=30.0)
        want = [(2, 0 if mode == "coop" else 1), (3, 2 if role == "create" else 0)] + ([(7, 5)] if role == "create" else [])
        assert ok and on.picks == want, (role, mode, why, on.picks)
        assert on.page_type == (14 if role == "create" else 13), (role, why, on.page_type)
    on = SimOnline(m)         # a Quick Match that finds no team: FAIL after the timeout, nothing else pressed
    m.put(PRESENCE, ">B", 0)
    m.put(on.ui + 916, ">B", 3)
    on.page_type, on.quick_after = None, 999
    do = Driver(mem, on.press, sleep=on.sleep, now=on.now, log=log.append, learned=real)
    ok, why = do.online_start("quick", "coop", timeout=10.0)
    assert not ok and "no team" in why and on.picks == [(2, 0), (3, 0)], (why, on.picks)
    short = {k: (dict(v, rows_n=5) if v.get("type") == 7 else v) for k, v in real.items() if isinstance(v, dict)}
    short["_edges"] = real["_edges"]
    on = SimOnline(m)         # a Create a Team page with 5 rows: stops before pressing row 5
    m.put(PRESENCE, ">B", 0)
    m.put(on.ui + 916, ">B", 3)
    on.page_type = None
    do = Driver(mem, on.press, sleep=on.sleep, now=on.now, log=log.append, learned=short)
    ok, why = do.online_start("create", "coop")
    assert not ok and "row 5 is missing" in why and (7, 5) not in on.picks, (why, on.picks)
    sim.open(39)
    m.put(0x51008000 + 39 * 0x10000 + 96, ">i", c39)
    sim.drop = 4
    ok, why = d.goto("stage")
    assert ok and screen(mem, {})["presence"] == 5, why
    # learn-chat: two window objects in a heap block; BACK opens (+0x0C 3 -> 2), B closes; +0x20 is a timer (noise)
    W1, W2 = 0x47332A00, 0x47332E80
    m.blocks[0x47332000] = bytes(0x2000)
    for w, vt in ((W1, 0x821F451C), (W2, 0x821F44E0)):
        m.put(w, ">I", vt)
        m.put(w + 0x0C, ">I", 3)

    def chat_press(btn):
        if btn == "BACK":
            m.put(W2 + 0x0C, ">I", 2)
        elif btn == "B":
            m.put(W2 + 0x0C, ">I", 3)

    def chat_sleep(s):
        m.put(W1 + 0x20, ">I", (mem.u32(W1 + 0x20) + 1) & 0xFFFFFFFF)

    keep, LEARNED = LEARNED, os.path.join(os.environ.get("TEMP", "."), "hs_menu_selftest.json")
    try:
        assert {w["addr"] for w in windows(mem)} == {W1, W2}
        dc = Driver(mem, chat_press, sleep=chat_sleep, now=sim.now, log=log.append, learned={})
        ok, why = dc.learn_chat()
        cw = dc.learned.get("_chat_wheel", {})
        assert ok and cw.get("vt") == "821F44E0" and cw["off"] == 0x0C and (cw["open"], cw["closed"]) == (2, 3), why
        assert screen(mem, dc.learned).get("chat") is None
        chat_press("BACK")
        s = screen(mem, dc.learned)
        assert s.get("chat") and s["name"] == "chat wheel (BACK)", s
        chat_press("B")
    finally:
        LEARNED = keep
    print("menu: ok (%d presses, %d dropped and retried; goto title->character, select Charlotte, learn +96, "
          "learn-chat, explore + goto over learned edges, team lobby start, online start create/quick)" %
          (sim.n, sim.n // 4))
    return 0
