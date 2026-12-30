"""Mark chapters cleared (normal + hard) in the running game's save block.

TU2 addresses from external/Harmony-of-Despair/src/chapter_unlock_hooks.h.
"""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_guest import find_pid, open_process, read_guest, write_guest  # noqa: E402

GAME_STATE = 0x82933588
CLEAR_FLAGS = GAME_STATE + 4120 + 14012


def unlock(last=32):
    write_guest(CLEAR_FLAGS, bytes([1, 1]) * last)


def clear_flags(chapter):
    """The chapter's two clear flags (normal, hard) as they are."""
    if not 1 <= chapter <= 32:
        raise SystemExit("chapter %s: 1-32" % chapter)
    k32, h = open_process(find_pid())
    try:
        return read_guest(k32, h, CLEAR_FLAGS + 2 * (chapter - 1), 2)
    finally:
        k32.CloseHandle(h)


def clear_chapter(chapter, flags=b"\x01\x01"):
    """Mark one chapter cleared on normal and hard, which opens it (the rest of the save is left as it is);
    `flags` writes other values (the ones read before, to put them back)."""
    if not 1 <= chapter <= 32:
        raise SystemExit("chapter %s: 1-32" % chapter)
    write_guest(CLEAR_FLAGS + 2 * (chapter - 1), bytes(flags))


# Selected entry of the chapter list: a POSITION in the stage manager's list (+0xCC), not a chapter number.
# The Single Player page opens on it. (Two stages may share a chapter number; both are listed and playable.)
SELECTED_STAGE = GAME_STATE + 0xFC3
STAGE_MANAGER = 0x8291D9C8


def stage_list(name=None):
    """[(chapter, stage name)] in list order, read from the running game (`name`: its exe's full path or name; by
    default dump_guest's target)."""
    k32, h = open_process(find_pid(name))
    try:
        r32 = lambda a: int.from_bytes(read_guest(k32, h, a, 4), "big")  # noqa: E731
        mgr = r32(STAGE_MANAGER)
        begin, end = r32(mgr + 0xCC), r32(mgr + 0xD0)
        out = []
        for a in range(begin, end if begin else 0, 4):   # (as many as the game lists)
            e = r32(a)
            name = read_guest(k32, h, r32(e + 0x10), 32).split(b"\0")[0].decode("latin-1") if e else ""
            out.append((r32(e) if e else 0, name))
        return out
    finally:
        k32.CloseHandle(h)


def select_stage(stage=None, chapter=None):
    """Point the Single Player page (and Start the Game) at a stage, by name or else by chapter number.
    Call at the main menu (the list is built by then)."""
    entries = stage_list()
    for i, (ch, name) in enumerate(entries):
        if (stage and name == stage) or (not stage and ch == chapter):
            if i > 255:
                raise SystemExit("stage %s is at position %d of the list: the lobby's choice is one byte (OpenHoD: "
                                 "stage.play of the game API starts it)" % (name, i))
            write_guest(SELECTED_STAGE, bytes([i]))
            return i, ch
    raise SystemExit("stage %s / chapter %s is not installed: %s" % (stage, chapter, entries))


def select_chapter(number):
    return select_stage(chapter=number)


# The lobby the Single Player page shows (found by comparing memory while using the menus, TU2):
LOBBY_SCREEN = GAME_STATE + 0x1013   # 0 title (and logos), 2 main menu, 3 Single Player page, 4 in a stage
CHARACTER = GAME_STATE + 0xFC0       # character number, then the same + 1; the player's slot keeps it + 1 too
PLAYER_CHARACTER = GAME_STATE + 0x42E0
DIFFICULTY = GAME_STATE + 0xFC4      # 0 normal, 1 hard
# Character numbers. Julius, Richter, Yoko, Maria, Simon and Getsu Fuma come with their character packs (DLC).
CHARACTERS = ["Soma", "Alucard", "Jonathan", "Julius", "Richter", "Shanoa", "Charlotte", "Yoko", "Maria", "Simon",
              "Getsu Fuma",
              # Seats 12-15 (character ids 12-16 - 1): Nathan's seat and the host characters' seats, there only when a
              # game mod places a character there (set_character checks the game's own list first)
              "Seat 12 (Nathan)", "Seat 13 (host)", "Seat 14 (host)", "Seat 15 (host)"]


_OPEN = {}   # pid -> (kernel32, handle): the screen is read many times a second while the menus are followed


def _alive(k32, h):
    code = ctypes.c_ulong()
    return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE


def lobby_screen():
    for pid, (k32, h) in list(_OPEN.items()):   # (no tasklist per poll while the same game runs)
        if _alive(k32, h):
            return read_guest(k32, h, LOBBY_SCREEN, 1)[0]
    pid = find_pid()
    if pid not in _OPEN:
        for k32, h in _OPEN.values():   # (an earlier game process)
            k32.CloseHandle(h)
        _OPEN.clear()
        _OPEN[pid] = open_process(pid)
    k32, h = _OPEN[pid]
    return read_guest(k32, h, LOBBY_SCREEN, 1)[0]


MSGBOX = 0x8291D8EC   # *(MSGBOX) + 40 == -2 while a message box is open (the same read Game-sense uses)


def msgbox_open(read=None):
    """True while a game message box is open (the "create save" box on a profile-less fork copy is one). `read` is a
    test seam: read(guest, length) -> bytes; by default the running game's memory."""
    if read is None:
        def read(guest, length):
            for pid, (k32, h) in list(_OPEN.items()):
                if _alive(k32, h):
                    return read_guest(k32, h, guest, length)
            pid = find_pid()
            if pid not in _OPEN:
                for k32, h in _OPEN.values():
                    k32.CloseHandle(h)
                _OPEN.clear()
                _OPEN[pid] = open_process(pid)
            k32, h = _OPEN[pid]
            return read_guest(k32, h, guest, length)
    ptr = int.from_bytes(read(MSGBOX, 4), "big")
    if not 0x80000000 <= ptr < 0xC0000000:
        return False
    return int.from_bytes(read(ptr + 40, 4), "big", signed=True) == -2


# The game's list of the characters it has (built at the title from the base game and the installed character packs):
# a vector of 808-byte records, each starting with the character's id (number + 1) and then its module's path.
CHARACTER_TABLE = 0x8291D968   # -> object; +4/+8: records begin/end
CHARACTER_RECORD = 808


def character_ids():
    """The character ids the running game lists, in its order; None when the list can't be read (not built yet). Any
    count and any id: an OpenHoD build lists every installed character, mod characters from id 0x120 up."""
    k32, h = open_process(find_pid())
    try:
        r32 = lambda a: int.from_bytes(read_guest(k32, h, a, 4), "big")  # noqa: E731
        obj = r32(CHARACTER_TABLE)
        begin, end = r32(obj + 4), r32(obj + 8)
        if not obj or not 0 < begin < end or (end - begin) % CHARACTER_RECORD:
            return None
        ids = {}   # (in order; an empty or a repeated record: not built yet)
        for a in range(begin, end, CHARACTER_RECORD):
            cid = r32(a)
            if not cid or cid in ids:
                return None
            ids[cid] = True
        return list(ids)
    except (OSError, ValueError, TypeError):
        return None
    finally:
        k32.CloseHandle(h)


class CharacterMissing(Exception):
    """The game has no such character (its pack is not installed): retrying can't help."""


def set_character(number):
    """The lobby's character. Its first byte is the character's POSITION in the game's list, not its number: without
    every character pack the list is shorter, and Charlotte's number then points past its end (the stage starts with
    no player and the game crashes) and Shanoa's at Axe Armor (found 2026-11-08, in the game)."""
    if not 0 <= number < len(CHARACTERS):
        raise SystemExit("character %s: 0-%d" % (number, len(CHARACTERS) - 1))
    ids, cid = character_ids(), number + 1
    if ids is None:   # (not built yet: the caller tries again; guessing a position could start a stage with no player)
        raise SystemExit("the game's character list can't be read yet")
    if cid not in ids:
        raise CharacterMissing("%s is not in this game (that character's pack is not installed)" % CHARACTERS[number])
    pos = ids.index(cid)
    if pos > 255:
        raise CharacterMissing("%s is at position %d of the game's list: the lobby's choice is one byte (OpenHoD: "
                               "stage.play of the game API starts it)" % (CHARACTERS[number], pos))
    write_guest(CHARACTER, bytes([pos, cid]))
    write_guest(PLAYER_CHARACTER, bytes([cid]))


def set_difficulty(hard):
    write_guest(DIFFICULTY, bytes([1 if hard else 0]))
