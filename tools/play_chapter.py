"""Launch the game and drive the menus straight into a chapter (for testing custom maps).

  python tools/play_chapter.py <chapter-offset-from-top> [--release] [--up N] [--extra "--flag=x ..."]

The chapter list is navigated from Chapter 1: --up N presses Up N times (1 = last
chapter in the list), otherwise <chapter> - 1 presses of Down are sent.
Keys go to the game window through SendInput (keyboard/mouse mode is enabled in
run-game.ps1), so the player's own controller and keyboard keep working: this is what the editor's
Play uses. --pad instead replaces all input with the runtime's scripted controller (unattended
tests only: no controller or keyboard reaches the game then). --pad-daemon PORT sends the menu presses to a
running tools/hodsense/paddaemon.py (a ViGEm pad) instead of keys: no window focus, no HoD proxy needed (Game-sense's
no-proxy launches). Chapters are unlocked with tools/dev_unlock.py once the save loads.
"""
import argparse
import ctypes
import json
import ctypes.wintypes as wt
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import dev_unlock_lib  # noqa: E402
from hodlib import buildtarget, gamepaths, msruntime, procs  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
# Window handles as HWND everywhere: with ctypes' default int a handle with bit 31 set compares unequal.
for _name, _res, _args in (("GetForegroundWindow", wt.HWND, []), ("SetForegroundWindow", wt.BOOL, [wt.HWND]),
                           ("BringWindowToTop", wt.BOOL, [wt.HWND]), ("IsWindow", wt.BOOL, [wt.HWND]),
                           ("IsIconic", wt.BOOL, [wt.HWND]), ("IsHungAppWindow", wt.BOOL, [wt.HWND]),
                           ("ShowWindow", wt.BOOL, [wt.HWND, ctypes.c_int]), ("GetWindow", wt.HWND, [wt.HWND, wt.UINT]),
                           ("GetWindowThreadProcessId", wt.DWORD, [wt.HWND, ctypes.c_void_p]),
                           ("AttachThreadInput", wt.BOOL, [wt.DWORD, wt.DWORD, wt.BOOL]),
                           ("GetWindowTextW", ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
                           ("GetClassNameW", ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
                           ("GetWindowRect", wt.BOOL, [wt.HWND, ctypes.POINTER(wt.RECT)]),
                           ("IsWindowVisible", wt.BOOL, [wt.HWND])):
    getattr(user32, _name).restype = _res
    getattr(user32, _name).argtypes = _args
STOP_FILE = os.path.join(ROOT, "work", "play_chapter.stop")   # the editor asks a run to stop by making this file


def stopped():
    if os.path.exists(STOP_FILE):
        raise SystemExit("Play was stopped")

# Start and Back are pressed with both runtimes' keys: Dojutsu's Harmony binds Start to Return and B to Backspace,
# the older PC build binds Start to Escape and B to Shift. Each leaves the other's keys unbound. An entry is a
# list of chords pressed one after another (a chord's keys go down together). B's keys go one at a time: Dojutsu's
# runtime fires a binding only when the held modifiers match it exactly, so Backspace with Shift held is not its B.
VK = {"start": ((0x0D, 0x1B),), "back": ((0x08,), (0x10,)), "space": ((0x20,),), "w": ((0x57,),), "s": ((0x53,),),
      "a": ((0x41,),), "d": ((0x44,),)}
# When the build is known only its own keys go: Escape is the older PC build's Start, but in Dojutsu's runtime it cancels the
# game's message boxes (and a cancel wins over a button pressed in the same frame), such as "Create save data now?".
BUILD_KEYS = {"dojutsu": {"start": ((0x0D,),), "back": ((0x08,),)}, "harmonyrecomp": {"start": ((0x1B,),), "back": ((0x10,),)}}


def use_build_keys(exe):
    VK.update(BUILD_KEYS.get(gamepaths.build_family(exe), {}))
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def find_window():
    """The game's main window: the largest visible, unowned, non-console window of the process whose memory the
    other tools read (dump_guest.find_pid: the same process)."""
    try:
        pid_target = dev_unlock_lib.find_pid()
    except (SystemExit, subprocess.SubprocessError):
        return None
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def enum(hwnd, _):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == pid_target and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):   # GW_OWNER
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if cls.value != "ConsoleWindowClass":
                r = wt.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                found.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        return True

    user32.EnumWindows(enum, 0)
    return max(found)[1] if found else None


def focus(hwnd):
    """Bring the game window to the front. Windows lets a background process do that only in some cases: joining
    the input of the window in front works in most (not against overlays like the Xbox Game Bar)."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    fg = user32.GetForegroundWindow()
    me, them = ctypes.windll.kernel32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(fg, None) if fg else 0
    joined = bool(them and them != me and not user32.IsHungAppWindow(fg) and user32.AttachThreadInput(them, me, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if joined:
            user32.AttachThreadInput(them, me, False)
    time.sleep(0.3)


def foreground_title():
    """What holds the keyboard focus, by window title (e.g. "XBOX Game Bar Widgets": the Game Bar overlay)."""
    buf = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 200)
    return '"%s"' % buf.value if buf.value else "another window"


def send_vk(vk, up):
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=user32.MapVirtualKeyW(vk, 0), dwFlags=KEYEVENTF_KEYUP if up else 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


PAD_PORT = 0        # --pad-daemon: the paddaemon's port (0: keys into the game window)
PAD_BUTTONS = {"start": "START", "back": "B", "space": "A", "w": "U", "s": "D", "a": "L", "d": "R"}
PAD_GAP = 1.0       # (the game drops menu presses that come faster than about this)
PAD_LAST = [0.0]


def pad_press(key):
    """One press on the paddaemon's ViGEm pad, at least PAD_GAP after the one before."""
    time.sleep(max(0.0, PAD_LAST[0] + PAD_GAP - time.time()))
    try:
        with socket.create_connection(("127.0.0.1", PAD_PORT), timeout=5) as s:
            f = s.makefile("rw")
            for line, hold in (("set " + PAD_BUTTONS[key], 0.15), ("reset", 0.0)):
                f.write(line + "\n")
                f.flush()
                if f.readline().strip() != "ok":
                    raise OSError("no answer to %r" % line)
                time.sleep(hold)
    except OSError as e:
        raise SystemExit("the pad daemon on port %d does not answer: %s" % (PAD_PORT, e))
    PAD_LAST[0] = time.time()


def press(hwnd, key, times=1, gap=0.7):
    """Key presses into the game window only: when another window keeps the focus (the player clicked
    elsewhere, or Windows refused the switch), the press is skipped rather than typed into that window.
    Returns how many were sent. With --pad-daemon the press goes to that pad: no focus, no keys."""
    sent = 0
    for _ in range(times):
        stopped()
        if PAD_PORT:
            if not user32.IsWindow(hwnd) and not find_window():
                raise SystemExit("the game window closed")
            pad_press(key)
            sent += 1
            time.sleep(gap)
            continue
        if not user32.IsWindow(hwnd):
            hwnd = find_window()   # (the game may make its window again)
            if not hwnd:
                raise SystemExit("the game window closed")
        if user32.GetForegroundWindow() != hwnd:
            focus(hwnd)                 # (only when needed)
        if user32.GetForegroundWindow() != hwnd:
            time.sleep(gap)
            continue
        for n, chord in enumerate(VK[key]):
            if n:
                time.sleep(0.1)   # (the game sees the first chord let go before the next)
            for vk in chord:
                send_vk(vk, up=False)
            time.sleep(0.2)
            for vk in chord:
                send_vk(vk, up=True)
        sent += 1
        time.sleep(gap)
    return sent


def press_all(hwnd, key, times, gap, timeout=10):
    """Press until `times` presses have really been sent (skipped ones are tried again)."""
    end, left = time.time() + timeout, times
    while left > 0:
        if time.time() > end:
            raise SystemExit("the game window did not keep the focus")
        left -= press(hwnd, key, 1, gap)


def close_own_game(exe):
    """Before a start: close the game this exe runs, by its full path (another install's game, with the same exe name,
    stays open), and from here read and write only that game's memory and window."""
    import dump_guest
    exe = gamepaths.game_exe(exe)
    dump_guest.set_target(exe)
    procs.kill_exe(exe)


def play_target(a, launch):
    """The full path of the game exe this run starts (launch) or attaches to, or None when it is not known: the exe
    run-game.ps1 starts here, else --exe (a launcher stands for the game next to it). Memory reads, key presses and
    the close before a start then go to that game only."""
    import dump_guest
    if launch:
        exe = gamepaths.game_exe(getattr(a, "launched_exe", None) or a.exe) or None
    else:   # (attaching: the game named with --exe; without it, the running game as before)
        exe = gamepaths.game_exe(a.exe) or None
    dump_guest.set_target(exe)
    return exe


def play_with_pad(a):
    """Launch with the scripted controller and start chapter a.number without touching the desktop."""
    import pad
    if not a.number and not a.stage:
        raise SystemExit("--pad needs --number or --stage")
    exe = (os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
           if a.release else os.path.join(ROOT, "build", "runtime", "harmonyrecomp.exe"))
    close_own_game(exe)
    time.sleep(1)
    cmd = ["powershell", "-NoProfile", "-File", os.path.join(ROOT, "run-game.ps1"), "-Pad", "-Exe", exe]
    if a.extra:
        cmd += ["-Extra"] + a.extra.split()
    launched = time.time()
    print(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())
    for _ in range(90):                 # the controller clock starts at the first pad poll (title screen)
        time.sleep(1)
        try:
            pad.start_tick(since=launched)   # never an older run's clock
            break
        except SystemExit:
            continue
    else:
        raise SystemExit("the game did not start its controller clock in 90 s")
    time.sleep(14)                      # the clock starts before the title screen accepts input
    pad.main_args(["start"])            # title -> main menu (save loads)
    time.sleep(10)
    dev_unlock_lib.unlock(32)
    dev_unlock_lib.select_stage(stage=a.stage, chapter=a.number)
    pad.main_args(["hold", "a", "400"])  # Single Player, opens on the chosen stage
    time.sleep(5)
    pad.main_args(["seq", "down down down down"])   # Change Characters -> Start the Game
    time.sleep(1)
    pad.main_args(["hold", "a", "400"])
    print("started", a.stage or "chapter %d" % a.number)


class _MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p), ("AllocationProtect", wt.DWORD),
                ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_size_t), ("State", wt.DWORD), ("Protect", wt.DWORD),
                ("Type", wt.DWORD)]


CHUNK = 64 << 20


def _regions(k32, h):
    """Committed writable guest regions: [(host address, size)]."""
    import dump_guest
    out, a, m = [], dump_guest.GUEST_BASE, _MBI()
    while a < dump_guest.GUEST_BASE + 0x100000000 and k32.VirtualQueryEx(h, ctypes.c_void_p(a), ctypes.byref(m), ctypes.sizeof(m)):
        base, size = m.BaseAddress or 0, m.RegionSize
        if m.State == 0x1000 and m.Protect in (0x04, 0x40):
            out.append((base, size))
        a = base + size
    return out


def _read_into(k32, h, base, size):
    """One region straight into a numpy array, in chunks (no extra copies; big regions too)."""
    import numpy as np
    arr = np.empty(size, dtype=np.uint8)
    got = ctypes.c_size_t()
    for off in range(0, size, CHUNK):
        n = min(CHUNK, size - off)
        if not k32.ReadProcessMemory(h, ctypes.c_void_p(base + off), ctypes.c_void_p(arr.ctypes.data + off), n, ctypes.byref(got)):
            return None
    return arr


class GuestBytes:
    """Reads of the running game's memory for following the menu cursor."""

    def __init__(self):
        import dump_guest
        self.k32, self.h = dump_guest.open_process(dump_guest.find_pid())

    def close(self):
        self.k32.CloseHandle(self.h)

    def each_region(self):
        """(host base, bytes) for every writable region, read one at a time (one region in memory at once)."""
        for base, size in _regions(self.k32, self.h):
            stopped()   # (a stop is seen within one region's read)
            arr = _read_into(self.k32, self.h, base, size)
            if arr is not None:
                yield base, arr

    def at(self, addrs):
        """The bytes at these host addresses (-1 where unreadable), reading only their pages."""
        import numpy as np
        out = np.full(len(addrs), -1, dtype=np.int16)
        pages = {}
        for i, ad in enumerate(addrs):
            pages.setdefault(int(ad) & ~0xFFF, []).append(i)
        buf, got = ctypes.create_string_buffer(0x1000), ctypes.c_size_t()
        for page, idx in pages.items():
            if self.k32.ReadProcessMemory(self.h, ctypes.c_void_p(page), buf, 0x1000, ctypes.byref(got)):
                for i in idx:
                    out[i] = buf.raw[int(addrs[i]) - page]
        return out


def cursor_to_start(hwnd, start_row=4, timeout=25):
    """Put the Single Player page's cursor on Start the Game, knowing where it is; returns the cursor's candidate
    addresses, or None when the cursor could not be followed (then nothing may be confirmed).
    The page opens with its cursor on row 0, and the cursor byte lives on the heap (another address every run), so:
    bytes that are 0 and stay still while nothing is pressed are the possible cursors; after a Down, those that read 1
    remain; the next Downs keep those that step on with every press (a press that seems lost is first given time,
    then pressed again). A cursor also goes back: once they read 4, Up must bring every one to 3 and Down back to 4
    (counters never do), and the final reads must agree."""
    import numpy as np
    g = GuestBytes()
    try:
        still = {}   # region base -> packed bits: 0 in two reads 0.3 s apart (frame counters and timers drop out)
        def zeros(arr):   # packed bits of arr == 0, a chunk at a time (CHUNK is a multiple of 8)
            return np.concatenate([np.packbits(arr[o:o + CHUNK] == 0) for o in range(0, len(arr), CHUNK)])
        first = {base: (len(arr), zeros(arr)) for base, arr in g.each_region()}
        time.sleep(0.3)
        for base, arr in g.each_region():
            if base in first and first[base][0] == len(arr):
                still[base] = first[base][1] & zeros(arr)
        first = None
        end = time.time() + timeout
        cand = None      # host addresses (int64) that followed every step
        row = 0

        def moved_to(want, wait=1.0):
            """Candidates reading `want`, giving a slow press up to `wait` seconds."""
            t = time.time() + wait
            while True:
                vals = g.at(cand)
                if (vals == want).any() or time.time() > t:
                    return vals
                time.sleep(0.15)

        while row < start_row and time.time() < end:
            if not press(hwnd, "s", 1, gap=0.3):
                continue
            if cand is None:   # first step: the still zeros that read 1 now
                t = time.time() + 1.0
                while True:
                    found = []
                    for base, arr in g.each_region():
                        bits = still.get(base)
                        if bits is not None:
                            for o in range(0, len(arr), CHUNK):   # (a chunk at a time)
                                part = arr[o:o + CHUNK]
                                m = np.unpackbits(bits[o // 8:(o + len(part) + 7) // 8], count=len(part)).astype(bool) & (part == 1)
                                hit = m.nonzero()[0]
                                if len(hit):
                                    found.append(hit.astype(np.int64) + base + o)
                    if found or time.time() > t:
                        break
                    time.sleep(0.15)
                if not found:
                    continue        # (lost press: the cursor is still on row 0)
                cand, still = np.concatenate(found), None
                row = 1
                continue
            vals = moved_to(row + 1)
            if (vals == row + 1).any():
                cand, row = cand[vals == row + 1], row + 1
            else:
                cand = cand[vals == row]   # (lost press: press again)
            if not len(cand):
                return None
        if row < start_row or not len(cand) or len(cand) > 64:
            return None
        # Proof: up to 3 and back to 4, every candidate (a counter never goes back).
        if not press(hwnd, "w", 1, gap=0.3):
            return None
        vals = moved_to(start_row - 1)
        cand = cand[vals == start_row - 1]
        if not len(cand) or not press(hwnd, "s", 1, gap=0.3):
            return None
        vals = moved_to(start_row)
        cand = cand[vals == start_row]
        if not len(cand) or len(cand) > 8:
            return None
        time.sleep(0.5)   # (no press still on its way: two reads agree)
        if not (g.at(cand) == start_row).all():
            return None
        return cand
    finally:
        g.close()


def cursor_reads(cand, row):
    g = GuestBytes()
    try:
        return bool(len(cand)) and bool((g.at(cand) == row).all())
    finally:
        g.close()


def wait_screen(want, timeout, poll=0.1):
    """Wait until the lobby shows one of the screens `want` (dev_unlock_lib.LOBBY_SCREEN); the screen or None."""
    want = (want,) if isinstance(want, int) else want
    end = time.time() + timeout
    while time.time() < end:
        stopped()
        try:
            screen = dev_unlock_lib.lobby_screen()
            if screen in want:
                return screen
        except (OSError, SystemExit, subprocess.SubprocessError):   # the game is still starting
            pass
        time.sleep(poll)
    return None


def screen_now():
    try:
        return dev_unlock_lib.lobby_screen()
    except (OSError, SystemExit, subprocess.SubprocessError):
        return None


def screen_now_msgbox():
    try:
        return dev_unlock_lib.msgbox_open()
    except (OSError, SystemExit, subprocess.SubprocessError):
        return False


SAVED_FLAGS = {}   # chapter -> its clear flags before Play opened it (put back when Play ends, whatever happens)


def set_lobby(a):
    """Stage, difficulty and character straight into the lobby the Single Player page starts from."""
    _, chapter = dev_unlock_lib.select_stage(stage=a.stage or None, chapter=a.number)
    if a.unlock_all:
        dev_unlock_lib.unlock(32)
    elif chapter > 32:   # (33 and up: OpenHoD, or to 99 the HoD proxy's chapters feature, opens it on normal, and on hard once chapter 6
        # is cleared on normal; the save holds no record of it, so only chapter 6's flags are touched, and put back)
        if a.difficulty == "hard":
            flags = dev_unlock_lib.clear_flags(6)
            if 6 not in SAVED_FLAGS or flags != b"\x01\x01":
                SAVED_FLAGS[6] = flags
            dev_unlock_lib.clear_chapter(6)
    else:   # a cleared chapter is open (external/Harmony-of-Despair/src/chapter_unlock_hooks.h)
        if not 1 <= chapter <= 32:
            raise ValueError("chapter %d of %s is no chapter number" % (chapter, a.stage))
        # The editor's own chapter keeps the record (it is only ever the copy Play puts there); any other gets its
        # own record back when Play ends. (Read once the main menu has settled: the save is loaded by then.)
        flags = dev_unlock_lib.clear_flags(chapter)
        if chapter != 32 and (chapter not in SAVED_FLAGS or flags != b"\x01\x01"):
            SAVED_FLAGS[chapter] = flags   # (not what Play wrote: the save loaded meanwhile, its record counts)
        dev_unlock_lib.clear_chapter(chapter)
    dev_unlock_lib.set_difficulty(a.difficulty == "hard")
    if a.character is not None:
        dev_unlock_lib.set_character(a.character)


def restore_flags():
    """Put back the records Play changed, only where the save still holds what Play wrote (the save may have
    loaded its own over it)."""
    for chapter, flags in SAVED_FLAGS.items():
        try:
            if dev_unlock_lib.clear_flags(chapter) == b"\x01\x01":
                dev_unlock_lib.clear_chapter(chapter, flags)
        except (OSError, SystemExit, subprocess.SubprocessError):
            pass
    SAVED_FLAGS.clear()


def set_lobby_retrying(a, timeout):
    end = time.time() + timeout
    while True:
        try:
            return set_lobby(a)
        except dev_unlock_lib.CharacterMissing as e:   # (not a loading delay: no use waiting)
            raise SystemExit(str(e)) from None
        except (SystemExit, OSError, subprocess.SubprocessError):   # (the chapter list is not built yet)
            if time.time() > end:
                raise
            time.sleep(0.3)


def collision_request(a):
    """The HoD proxy next to the game for a level with half or quarter blocks (Extended collision): hodmods/
    collision-shapes.keep asks the proxy's sync to place it and keep it. False (with a note) when it can't be."""
    try:
        from hodlib import enemyproxy, library
        exe = getattr(a, "launched_exe", None) or a.exe or library.PATHS.get("exe")
        if not exe:
            return False
        hm = os.path.join(os.path.dirname(exe), enemyproxy.FOLDER)
        os.makedirs(hm, exist_ok=True)
        keep = os.path.join(hm, "collision-shapes.keep")
        new_keep = not os.path.exists(keep)
        if new_keep:
            with open(keep, "w") as f:
                f.write("A level with half or quarter blocks was played: the HoD proxy stays next to the game.\n")
        try:
            enemyproxy.sync(exe, library.CONTENT)
        except enemyproxy.SyncError as e:   # (the proxy may be in place from before: checked below)
            print("Extended collision: the HoD proxy's files could not all be updated (%s)" % e, flush=True)
        finally:
            placed = enemyproxy.proxy_current(exe)
            if not placed and new_keep and os.path.exists(keep):   # (not placed: nothing of this request is left behind)
                os.remove(keep)
        if not placed:
            print("Extended collision: this tools' HoD proxy is not next to the game, so half and quarter blocks act as "
                  "other codes in this start", flush=True)
            return False
        return True
    except Exception as e:  # noqa: BLE001  (never a reason not to play)
        print("Extended collision not available (%s): half and quarter blocks act as other codes" % e, flush=True)
        return False


def fastplay_request(a):
    """Ask the HoD proxy (tools/bin/hodproxy) for a fast start of the game Play is about to launch: the proxy is put
    next to the game (and kept), and a one-start request written. None when it can't be (Play then drives the menus
    from the logos on, as before)."""
    try:
        from hodlib import enemyproxy, library
        exe = getattr(a, "launched_exe", None) or a.exe or library.PATHS.get("exe")
        want = getattr(a, "proxy", "")
        if want and not (os.path.isfile(want) and enemyproxy.is_ours(want)):   # (a tester's typo: never a quiet slow start)
            raise SystemExit("--proxy %s is not a HoD proxy build (no such file, or it lacks the proxy's mark)" % want)
        nonce = (enemyproxy.prepare_fastplay(exe, library.CONTENT, proxy=getattr(a, "proxy", "") or None,
                                             keep_proxy=getattr(a, "keep_proxy", False)) if exe else None)
        a.fast_dir = os.path.join(os.path.dirname(exe), enemyproxy.FOLDER) if nonce else None
        if nonce:   # (which proxy the game loads: a test build left next to it is told from tools/bin's)
            dxgi = os.path.join(os.path.dirname(exe), "dxgi.dll")
            md5, tools = enemyproxy.proxy_md5(dxgi), enemyproxy.proxy_md5(enemyproxy.PROXY)
            print("proxy next to the game: %s md5 %s (%s)" % (dxgi, md5, "tools/bin's" if md5 == tools else "NOT tools/bin's"),
                  flush=True)
        return nonce
    except Exception as e:  # noqa: BLE001  (never a reason not to play)
        print("fast start not available (%s)" % e, flush=True)
        return None


def play_fast(a, launch):
    """Into the stage with as few waits as the game allows: no fixed sleeps, the menus are followed by watching
    the lobby's screen number, and stage, difficulty and character are written into memory instead of picked
    in the menus. Keys go to the game window, so the player's controller and keyboard keep working."""
    t0 = time.time()
    game = play_target(a, launch)
    if launch:
        if not game:   # (nothing is closed when it is not known which game this is: never another install's)
            raise SystemExit("Play does not know which game exe it starts (--exe): no game was closed or started")
        close_own_game(game)
        for _ in range(60):   # (memory reads must not reach the closing game, nor keys its window)
            try:
                dev_unlock_lib.find_pid()
            except (SystemExit, subprocess.SubprocessError):
                break
            time.sleep(0.25)
        else:
            raise SystemExit("the running game did not close")
        # Not waited for: a release launcher script may keep running as long as the game does. Keyboard/mouse mode
        # on for this run (the menu keys need it; the controller works as well): the release launcher takes its
        # settings from the environment first (Setup-Harmony.ps1), the player's saved settings stay as they are.
        env = dict(os.environ)
        if getattr(a, "no_mnk", False):   # (test launches: the keyboard and mouse mode captures the user's mouse; the pad drives)
            env.pop("HARMONY_MNK_MODE", None)
        else:
            env["HARMONY_MNK_MODE"] = "true"
        if getattr(a, "start_env", ""):   # (the game mods that are on: the Mod Loader's start variables, from the editor)
            from hodlib import hodmod
            for k in list(env):
                if k in hodmod.FEATURES.values() or k in ("HOD_REDIRECTS", hodmod.HUB_VAR, hodmod.HUB_DATA_VAR):
                    del env[k]
            with open(a.start_env, encoding="utf-8") as f:
                env.update({str(k): str(v) for k, v in json.load(f).items()})
        env["HOD_NO_LAST_START"] = "1"   # (OpenHoD: this start's mods are what is named here, never the last start's; hodlib/laststart.py)
        env.pop("HOD_COLLSHAPES", None)   # (an older proxy's switch: never left in the environment)
        nonce = None if a.no_proxy_start else fastplay_request(a)
        if nonce:   # the HoD proxy skips the logos and presses Start on the title (docs/research/FAST_PLAY.md)
            env["HOD_FASTPLAY"] = nonce
            print("fast start asked of the HoD proxy", flush=True)
        if getattr(a, "collision_shapes", False) and collision_request(a):   # (after the fast start, which places the proxy)
            # (the shapes themselves come from the start's kind file: the Mod Loader's start variables above, with the
            # mod that declares them on; the proxy holds no shapes of its own. COLLISION_SHAPES.md)
            print("Extended collision: the HoD proxy stays next to the game", flush=True)
        why = msruntime.problem(launch[0])
        if why:
            sys.exit("The game was not started. " + why)
        if getattr(a, "api_access", ""):   # (Game-sense setup.api_access: an OpenHoD start with game API tokens)
            start_with_api(a, launch, env)
        else:
            procs.start_detached(launch, cwd=gamepaths.launch_cwd(launch), stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=env)   # (outlives Play and HoD Tools.exe)
    hwnd = None
    for _ in range(480):   # (about 2 minutes: a first start, when the release launcher sets things up, takes longer)
        stopped()
        hwnd = find_window()
        if hwnd:
            break
        time.sleep(0.25)
    if not hwnd:
        raise SystemExit("game window not found")
    step = lambda what: print("%5.1f s  %s" % (time.time() - t0, what), flush=True)  # noqa: E731
    step("window")
    if not launch and screen_now() == 4:
        raise SystemExit("the game is already in a stage: go back to the main menu first")
    # Logos and title: Start until the main menu is up (the logos take ~13 s whatever is pressed). With the fast start
    # the HoD proxy does this without keys: they are sent only when it hasn't within 20 s.
    if launch and proxy_says(a, "fastplay: hooks in place (logos, title)", 5):
        end = time.time() + 20   # (until the main menu, or the proxy's title step is over: a box keys must answer)
        while wait_screen((2, 3), 0.5) is None and time.time() < end:
            if proxy_says(a, "fastplay: Start pressed on the title") or proxy_says(a, "fastplay: the title did not take Start"):
                wait_screen((2, 3), 6)   # (Start was taken: the save loads and the menu fades in, unless a box is up)
                break
    end, sent = time.time() + 90, 0
    while not wait_screen((2, 3), 1.2):   # (a late press may already open Single Player)
        if time.time() > end:
            raise SystemExit("the main menu did not come up: " + (
                             "the game ignored the pad (a message box in front?)" if PAD_PORT and sent else
                             "the game ignored the keys (is keyboard/mouse mode "
                             "off in HarmonyRecomp's settings?)" if sent else "the game window never got the focus from "
                             "%s: close or minimise it and press Play again" % foreground_title()))
        if screen_now_msgbox():   # (a message box, e.g. "create save" on a copy with no profile, takes A: Start would never pass it)
            sent += press(hwnd, "space", gap=0.1)
            continue
        sent += press(hwnd, "start", gap=0.1)
    step("main menu")
    if screen_now() == 3:   # a late Start opened Single Player before the lobby was set: back to the main menu
        for _ in range(3):
            press(hwnd, "back", gap=0.1)
            if wait_screen(2, 3):
                break
        else:
            raise SystemExit("could not get back to the main menu: press Play again")
    try:
        start_stage(a, hwnd, step)
    finally:
        restore_flags()   # (also when Play stops halfway: the save keeps its own record of the chapter)
    print("started %s in %.1f s" % (a.stage or "chapter %d" % a.number, time.time() - t0))


def fast_signal(a, name):
    """Tell the HoD proxy that the lobby is set for its next menu step (hodmods/fastplay.menu, fastplay.start);
    False when the fast start is not on for this run."""
    d = getattr(a, "fast_dir", None)
    if not d:
        return False
    try:
        with open(os.path.join(d, name), "w") as f:
            f.write("go\n")
        return True
    except OSError:
        return False


def proxy_says(a, text, timeout=0.0):
    """Whether this start's hodproxy.log (the HoD proxy writes it anew each start) has `text`, waiting up to
    `timeout` s for it."""
    d = getattr(a, "fast_dir", None)
    if not d:
        return False
    end = time.time() + timeout
    while True:
        try:
            with open(os.path.join(d, "hodproxy.log"), encoding="utf-8", errors="replace") as f:
                if text in f.read():
                    return True
        except OSError:
            pass
        if time.time() >= end:
            return False
        stopped()
        time.sleep(0.1)


def fast_signal_off(a, name):
    """The proxy's menu step is over (the next screen showed, or the keys take over): its signal goes. False when it
    could not be deleted (a scanner holding it): the proxy may still press, so no keys may go meanwhile."""
    d = getattr(a, "fast_dir", None)
    if not d:
        return True
    for _ in range(40):
        try:
            os.remove(os.path.join(d, name))
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.05)
    return False


def start_stage(a, hwnd, step):
    time.sleep(1.0)                     # (the main menu settles: the save is loaded by now)
    set_lobby_retrying(a, 30)
    time.sleep(0.5)
    set_lobby_retrying(a, 10)           # (again, in case anything was still loading)
    step("lobby set")
    # The HoD proxy presses A on the main menu itself, then Start the Game on the Single Player page (no keys, no
    # cursor following); when it doesn't within a few seconds, the keys below do it as before.
    gone = True
    try:   # (the signal never outlives this step, even when Play is stopped: the proxy presses only while it is there)
        by_proxy = (proxy_says(a, "fastplay: hooks in place (menus)") and fast_signal(a, "fastplay.menu")
                    and wait_screen((3, 4), 4) is not None)
    finally:
        gone = fast_signal_off(a, "fastplay.menu")
    if not by_proxy and (not gone or proxy_says(a, "fastplay: A on the main menu")):
        # (a press made just before the wait ran out lands now; keys on top would go on to the next row. A signal
        # that could not be deleted lets the proxy press up to 3 times: its own presses are waited for)
        if (wait_screen((3, 4), 8 if not gone else 1.5) is None and not gone
                and proxy_says(a, "fastplay: hooks in place (menus)")):   # (a proxy that can't press: keys are safe)
            raise SystemExit("hodmods\\fastplay.menu next to the game could not be deleted (is a scanner holding it?): "
                             "press Play again")
    end = time.time() + 15
    while screen_now() == 2:            # Single Player (again if a press was lost); read now, not before the waits
        press(hwnd, "space", gap=0.1)
        if wait_screen((3, 4), 2):
            break
        if time.time() > end:
            raise SystemExit("the Single Player page did not open")
    if not wait_screen((3, 4), 5):
        raise SystemExit("the Single Player page did not open")
    set_lobby_retrying(a, 10)
    step("single player")
    if by_proxy and screen_now() == 3 and fast_signal(a, "fastplay.start"):
        gone = True
        try:
            started = wait_screen(4, 6)
        finally:
            gone = fast_signal_off(a, "fastplay.start")
        if not started and (not gone or proxy_says(a, "fastplay: Start the Game on the Single Player page")):
            started = wait_screen(4, 8 if not gone else 4)   # (a slow stage, or a press that lands just now)
            if not started and not gone:
                raise SystemExit("hodmods\\fastplay.start next to the game could not be deleted (is a scanner holding "
                                 "it?): press Play again")
        if started:
            step("started by the HoD proxy")
            return
    if screen_now() == 4:
        return
    time.sleep(1.0)                     # (the page turns before it takes input; the proxy puts its cursor back)
    if screen_now() == 4:               # (a press of the proxy's landed meanwhile)
        return
    cursor = cursor_to_start(hwnd)      # (followed in memory: never confirmed on another row)
    if cursor is None:
        raise SystemExit("could not follow the menu cursor to Start the Game (was the game window used meanwhile?): "
                         "press Play again")
    for _ in range(3):                  # a lost confirm is pressed again, only while the cursor is on Start
        if screen_now() != 3 or not cursor_reads(cursor, 4):
            break
        press_all(hwnd, "space", 1, gap=0.1)
        if wait_screen(4, 5):
            break
    if not wait_screen(4, 10):
        raise SystemExit("the stage did not start: press Play again")


def apply_netplay(a):
    """--netplay: the online switches in the settings file of the copy named by --exe (never the install)."""
    from hodlib import library, netplay_toml
    if not a.exe:
        raise SystemExit("--netplay needs --exe (the game copy's OpenHoD.exe)")
    exe = gamepaths.game_exe(a.exe)
    toml = gamepaths.game_config_path(exe)
    try:
        w = netplay_toml.set_netplay(toml, True, a.netplay_name, a.netplay_server,
                                     protect=[library.PATHS.get("exe")])
    except ValueError as e:
        raise SystemExit("--netplay: %s" % e)
    print("netplay in %s: %s" % (toml, ", ".join("%s = %s" % kv for kv in w.items())))


def start_with_api(a, launch, env):
    """--api-access: the game started by openhodapi.start_with_tokens (only the token pipe's handle is inherited, its
    number in HOD_API_TOKEN_PIPE), then the access file written with the --api-levels tokens. The game serves its API
    pipe only with a HOD_LAUNCH_ID: a fresh one when the start has none (HOD_LAUNCHER stays unset: not the Mod
    Loader's start). The tokens are never printed."""
    import uuid
    from hodlib import openhodapi
    if not buildtarget.is_program(launch[0]):   # (a script in between, e.g. a release setup script, would not pass the handle on)
        raise SystemExit("--api-access needs the game exe itself as the launch command, not %s" % launch[0])
    grants = tuple(g for g in a.api_grants.split(",") if g)
    levels = tuple(g for g in a.api_levels.split(",") if g)
    if not set(levels) <= set(grants):
        raise SystemExit("--api-levels %s are not all in --api-grants %s" % (a.api_levels, a.api_grants))
    if not env.get("HOD_LAUNCH_ID"):
        env["HOD_LAUNCH_ID"] = uuid.uuid4().hex
    if os.path.isfile(a.api_access):   # (an earlier start's file: never read by this start's clients)
        os.remove(a.api_access)
    _, tokens = openhodapi.start_with_tokens(
        launch, env=env, grants=grants, online=a.api_online, start=procs.start_detached,
        cwd=gamepaths.launch_cwd(launch), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    levels = tuple(g for g in levels if g in tokens)   # (an online start has no test token)
    openhodapi.write_access(a.api_access, env.get("HOD_INSTANCE") or 1, env["HOD_LAUNCH_ID"], tokens, levels)
    print("game API: started with grants %s; access file %s (%s)" % (",".join(sorted(tokens)), a.api_access,
                                                                       ",".join(levels)), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chapter", type=int, nargs="?", default=1)
    ap.add_argument("--up", type=int, default=0)
    ap.add_argument("--number", type=int, default=0, help="chapter number to start (set in memory, no list navigation)")
    ap.add_argument("--stage", default="", help="stage name to start, e.g. stage20_00 (set in memory, no list navigation)")
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--extra", default="")
    ap.add_argument("--no-launch", action="store_true")
    ap.add_argument("--no-proxy-start", action="store_true", help="no fast start through the HoD proxy (logos and title as usual)")
    ap.add_argument("--proxy", default="", help="place this HoD proxy build next to the game for this start "
                    "(instead of tools/bin/hodproxy/dxgi.dll); the fast start only")
    ap.add_argument("--no-mnk", action="store_true", help="start the game without keyboard/mouse mode (HARMONY_MNK_MODE "
                    "stays unset): test runs that drive the game with a pad; the editor's Play does not pass it")
    ap.add_argument("--keep-proxy", action="store_true", help="the fast start leaves the dxgi.dll next to the game "
                    "alone when it is a HoD proxy build (a test build), even if it differs from tools/bin's")
    ap.add_argument("--collision-shapes", action="store_true",
                    help="the level has half or quarter blocks: the HoD proxy runs them for this start (Extended collision)")
    ap.add_argument("--difficulty", choices=("normal", "hard"), default="normal")
    ap.add_argument("--character", type=int, default=None, choices=range(len(dev_unlock_lib.CHARACTERS)),
                    help="0 Soma, 1 Alucard, ... (dev_unlock_lib.CHARACTERS)")
    ap.add_argument("--slow", action="store_true", help="the old way: fixed waits and menu presses")
    ap.add_argument("--launch", default="", help="JSON command that starts the game (default: run-game.ps1 here)")
    ap.add_argument("--exe", default="", help="the game's exe (which build it is decides the Start and Back keys)")
    ap.add_argument("--start-env", default="", help="JSON file of the game mods' start variables (the editor's Play)")
    ap.add_argument("--unlock-all", action="store_true", help="mark every chapter cleared (default: only the one played)")
    ap.add_argument("--pad", action="store_true",
                    help="use the runtime's scripted controller (no window focus needed; implies --number)")
    ap.add_argument("--netplay", action="store_true",
                    help="set netplay_enabled = true in the settings file next to --exe before the start (a game COPY "
                         "only: the player's install is refused); Multiplayer menus need it")
    ap.add_argument("--netplay-name", default=None, help="netplay_name (at most 15 characters; default: left as it is)")
    ap.add_argument("--netplay-server", default=None,
                    help='netplay_server ("" = LAN only; default: left as it is)')
    ap.add_argument("--pad-daemon", type=int, default=0, metavar="PORT",
                    help="menu presses go to the paddaemon (tools/hodsense/paddaemon.py) on this port, not to the keyboard: "
                         "no window focus; with --number or --stage")
    ap.add_argument("--api-access", default="", metavar="FILE",
                    help="OpenHoD: start the game with game API tokens on an inherited pipe (tools/hodlib/openhodapi.py "
                         "start_with_tokens) and write this client access file (the --api-levels tokens only)")
    ap.add_argument("--api-grants", default="read,control", help="with --api-access: the start's grant levels")
    ap.add_argument("--api-levels", default="read", help="with --api-access: the levels written to the access file")
    ap.add_argument("--api-online", action="store_true", help="with --api-access: an online start (no test token)")
    a = ap.parse_args()
    if a.api_access and not ((a.stage or a.number) and not a.slow and a.launch and not a.no_launch):
        raise SystemExit("--api-access goes with --launch and --number or --stage (the fast start launches the game)")

    global PAD_PORT
    if a.pad_daemon:
        if a.pad or a.slow or not (a.number or a.stage):
            raise SystemExit("--pad-daemon goes with --number or --stage (not with --pad or --slow)")
        PAD_PORT = a.pad_daemon
    if a.netplay:
        apply_netplay(a)
    if a.pad:
        return play_with_pad(a)
    if (a.stage or a.number) and not a.slow:
        exe = (os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
               if a.release else os.path.join(ROOT, "build", "runtime", "harmonyrecomp.exe"))
        use_build_keys(a.exe or exe)
        cmd = ["powershell", "-NoProfile", "-File", os.path.join(ROOT, "run-game.ps1"), "-Exe", exe]
        if a.extra:
            cmd += ["-Extra"] + a.extra.split()
        a.launched_exe = None if a.launch else exe   # (the exe run-game.ps1 starts: the one the fast start prepares)
        if a.launch:
            cmd = json.loads(a.launch)
        return play_fast(a, None if a.no_launch else cmd)
    if not a.no_launch:
        exe = (os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", "harmonyrecomp.exe")
               if a.release else os.path.join(ROOT, "build", "runtime", "harmonyrecomp.exe"))
        close_own_game(exe)
        time.sleep(1)
        cmd = ["powershell", "-NoProfile", "-File", os.path.join(ROOT, "run-game.ps1"), "-Exe", exe]
        if a.extra:
            cmd += ["-Extra"] + a.extra.split()
        print(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())
    elif a.exe:   # (attaching: only the game named with --exe)
        import dump_guest
        dump_guest.set_target(gamepaths.game_exe(a.exe))
    hwnd = None
    for _ in range(60):
        hwnd = find_window()
        if hwnd:
            break
        time.sleep(1)
    if not hwnd:
        raise SystemExit("game window not found")
    time.sleep(14)                      # title screen
    press(hwnd, "start", gap=7)         # -> main menu (save loads)
    dev_unlock_lib.unlock(32)
    if a.number or a.stage:
        # Pick the stage directly: the Single Player page shows the lobby's selected chapter.
        dev_unlock_lib.select_stage(stage=a.stage or None, chapter=a.number)
        press(hwnd, "space", gap=5)     # Single Player (now on Chapter <number>)
        press(hwnd, "s", gap=0.8)       # cursor starts on Change Characters, one row above the list path
    else:
        press(hwnd, "space", gap=5)     # Single Player
        press(hwnd, "s", gap=1.5)       # Select a Chapter
        press(hwnd, "space", gap=4)
        if a.up:
            press(hwnd, "w", a.up, gap=1)
        else:
            press(hwnd, "s", a.chapter - 1, gap=1)
        press(hwnd, "space", gap=2.5)   # choose chapter
    press(hwnd, "s", 3, gap=0.8)        # Start the Game
    press(hwnd, "space", gap=1)
    print("started")


if __name__ == "__main__":
    main()
