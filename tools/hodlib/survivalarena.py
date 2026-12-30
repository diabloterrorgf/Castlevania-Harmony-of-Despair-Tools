"""Survival arena: a Level Editor chapter played as the game's Survival stage (built-in game mod "survival-arena").

Research: docs/research/SURVIVAL_STAGES.md. Survival has no stage choice: sub_82593438 starts list index 0 whenever
the game mode is Survival, and index 0 is always the base game's stage00_00 (the list is keyed by package number).
The stage load then reads that stage's map files and, in Survival, "<its package drive>:data/stage/survival_set.dat"
(and _hard) in place of its own set files. So while the game is in Survival and no stage is running, the Watcher
swaps list entry 0 with the arena chapter's entry; Survival then loads the arena's map and its package's own Survival
set files. When the mode leaves Survival (and no stage is running) it swaps them back. Only two pointers in the stage
manager's list are written: no code, no game files.

An OpenHoD build with "survival-chapters" lists every such level in Survival's own menus (SURVIVAL_CHAPTERS.md). There none of this is
used: the old pick is handed over once (settle, given) and the game takes it as its first choice.
"""
import json
import os
import re
import struct

MOD_ID = "survival-arena"            # the built-in game mod (tools/modloader/mods/survival-arena.hodmod)
CHOICE_FILE = "survival_arena.json"  # (in the Mod Loader's data folder: {"stage": <stage name>} when several are installed)
SET_FILES = ("survival_set.dat", "survival_set_hard.dat")   # (a package's data/stage/: both are always loaded)
BASE_STAGE = "stage00_00"            # list index 0: the base game's first chapter (Survival's own map)

# Guest addresses (TU2: the same in every older build)
STAGE_MANAGER = 0x8291D9C8           # -> the stage manager
GAME_MODE = 0x82933588 + 0xFB8       # game state +0xFB8: 1 = co-op, 2 = Survival
SURVIVAL = 2
SET_PATH = 0x821F3CAC                # the game's "stage/survival_set.dat" (read-only data: the build check)
SET_PATH_TEXT = b"stage/survival_set.dat\0"
OFF_INDEX, OFF_LIST, OFF_LIST_END = 0x0C, 0xCC, 0xD0   # current stage index (-1: none running); list begin / end
ENTRY_NAME = 0x10                    # a list entry (a stage def): +0 chapter, +4 package drive, +0x10 -> stage name
IDLE = 0xFFFFFFFF                    # (+0x0C between stages: sub_82593438 starts a stage only then)
MAX_LIST = 256                       # (more entries than any game has: a damaged read)

# A Level Editor level's Survival layer (SURVIVAL_STAGES.md 3-4, 6 step 1): the optional placements blocks "survival"
# (written as data/stage/survival_set.dat) and "survival_hard" (survival_set_hard.dat; a level without one gets a copy
# of "survival" with Hard's default enemy strength). Every list of a level's placements counts them (PLACEMENT_MODES).
LAYERS = ("survival", "survival_hard")
PLACEMENT_MODES = ("normal", "hard") + LAYERS
STARTS = 6                           # (the lobby takes 6 players: the shipped files place 6 starts)
OFFICIAL_STAGE = BASE_STAGE          # (the shipped survival_set files sit on Chapter 1's map)


def has_layer(project):
    """Whether a level has a Survival layer."""
    return isinstance((project or {}).get("survival"), dict)


def layer_blocks(project):
    """(Normal, Hard) placements blocks of a level's Survival layer (Hard: its own, else Normal's with Hard's default
    strength), or None for a level without one."""
    if not has_layer(project):
        return None
    hard = project.get("survival_hard")
    if not isinstance(hard, dict):
        hard = dict(project["survival"], player_floats="")
    return project["survival"], hard


def layer_problems(project, is_boss=None):
    """Warnings about a level's Survival layer (the build goes on): fewer than STARTS player starts, a boss, a boss
    chest (a treasureBox of style 4: opening it clears the stage). is_boss(name) -> bool names the bosses; without it,
    only boss chests are found."""
    blocks = layer_blocks(project)
    if not blocks:
        return []
    out = []
    for word, q in zip(("Survival", "Survival Hard"), blocks):
        n = len(q.get("players") or [])
        if n < STARTS:
            out.append("%s has %d player start%s: a Survival lobby holds %d players, so place %d (they may share spots)"
                       % (word, n, "" if n == 1 else "s", STARTS, STARTS))
        bosses = sorted({str(e.get("name")) for e in q.get("enemies") or [] if is_boss and is_boss(str(e.get("name")))})
        if bosses:
            out.append("%s places a boss (%s): Survival ends on its timer or when one player is left, and a beaten "
                       "boss can end the stage" % (word, ", ".join(bosses)))
        chests = 0
        for g in q.get("gimmicks") or []:
            if str(g.get("name") or "").lstrip("+") != "treasureBox":
                continue
            try:
                b = bytes.fromhex(g.get("params") or "")
            except (TypeError, ValueError):
                continue
            chests += len(b) >= 4 and int.from_bytes(b[:4], "big") == 4
        if chests:
            out.append("%s has a boss chest (a treasureBox of style 4): opening it clears the stage, which ends "
                       "Survival" % word)
    return out


def official_layer(stage_dir):
    """The shipped Survival set files (in the base game's data/stage folder `stage_dir`) as a level's "survival" and
    "survival_hard" placements blocks (the library's stage.json format). They place on Chapter 1's map."""
    from .stage import SetFile
    out = {}
    for key, f in zip(LAYERS, SET_FILES):
        with open(os.path.join(stage_dir, f), "rb") as fh:
            sf = SetFile.parse(fh.read())
        out[key] = {
            "players": [list(p) for p in sf.players],
            "player_floats": sf.player_floats.hex(),
            "spawners": [{"x1": s.x1, "y1": s.y1, "x2": s.x2, "y2": s.y2, "name": s.name, "params": s.params.hex(),
                          "tail": s.tail.hex()} for s in sf.spawners],
            "enemies": [{"x": e.x, "y": e.y, "name": e.name, "flags": e.flags, "params": e.params.hex()}
                        for e in sf.enemies],
            "gimmicks": [{"x": g.x, "y": g.y, "name": g.name, "params": g.params.hex(), "mid": g.mid.hex(),
                          "flags": g.flags} for g in sf.gimmicks],
        }
    return out


def _arena_problem(folder):
    """Why a package folder's Survival set files can't be used, or None."""
    from .stage import SetFile
    for f in SET_FILES:
        p = os.path.join(folder, "data", "stage", f)
        try:
            with open(p, "rb") as fh:
                sf = SetFile.parse(fh.read())
        except OSError:
            return "%s is missing" % f
        except (ValueError, struct.error, UnicodeDecodeError):
            return "%s is not a set file" % f
        if not sf.players:
            return "%s has no player starts" % f
    return None


def arenas_from_content(content_dir):
    """[{"stage", "folder", "problem"}] for the installed packages in content_dir that carry Survival set files
    (data/stage/survival_set.dat or _hard): chapters the Mod Loader installed (HoDMod_NN) and the Level Editor's
    (HoDEditor_NN). "problem" is None for a usable arena."""
    from .stagetime import _stage_of
    out = []
    try:
        names = sorted(os.listdir(content_dir)) if content_dir and os.path.isdir(content_dir) else []
    except OSError:
        names = []
    for d in names:
        full = os.path.join(content_dir, d)
        if d.endswith(".old") or not d.startswith(("HoDMod_", "HoDEditor_")) or not os.path.isdir(full):
            continue
        if not any(os.path.isfile(os.path.join(full, "data", "stage", f)) for f in SET_FILES):
            continue
        stage = _stage_of(full)
        out.append({"stage": stage, "folder": d,
                    "problem": _arena_problem(full) if stage else "its stage definition can't be read"})
    return out


def _read_choice(data_dir):
    """CHOICE_FILE's object; {} for none or a damaged one."""
    try:
        with open(os.path.join(data_dir, CHOICE_FILE), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError, TypeError, RecursionError):
        return {}
    return v if isinstance(v, dict) else {}


def _write_choice(data_dir, v):
    """CHOICE_FILE with what `v` holds; an empty one is removed."""
    path = os.path.join(data_dir, CHOICE_FILE)
    v = {k: x for k, x in v.items() if x is not None}
    if not v:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return
    os.makedirs(data_dir, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f)
    os.replace(tmp, path)


def chosen(data_dir):
    """The player's pick among several arenas (CHOICE_FILE in the Mod Loader's data folder), or None."""
    v = _read_choice(data_dir).get("stage")
    return v if isinstance(v, str) and v else None


def pick(arenas, chosen=None):
    """(stage name or None, message): the arena to play. One usable arena is played; with several, the one named by
    `chosen` (the player's pick); none when nothing usable is installed."""
    ok = [a for a in arenas if not a["problem"]]
    if chosen and any(a["stage"] == chosen for a in ok):
        return chosen, "Survival plays %s" % chosen
    if chosen and any(a["stage"] == chosen for a in arenas):
        bad = next(a for a in arenas if a["stage"] == chosen)
        return None, "the chosen arena %s can't be used: %s" % (chosen, bad["problem"])
    if len(ok) == 1:
        return ok[0]["stage"], "Survival plays %s" % ok[0]["stage"]
    if not ok:
        if arenas:
            return None, "no usable arena: " + "; ".join("%s: %s" % (a["stage"] or a["folder"], a["problem"])
                                                          for a in arenas)
        return None, "no installed chapter is a Survival arena (Survival keeps its own stage)"
    return None, "%d chapters are Survival arenas (%s): pick one (Survival keeps its own stage until then)" % (
        len(ok), ", ".join(a["stage"] for a in ok))


def loader_state(content_dir, data_dir):
    """What the Mod Loader's page shows on the Survival arena row: {"arenas": arenas_from_content, "chosen": the saved
    pick or None, "plays": the arena the next start plays or None, "message": pick's words}."""
    arenas = arenas_from_content(content_dir)
    for a in arenas:   # (the chapter's title for the picker: the Mod Loader's install note, or the editor's level)
        a["title"] = None
        for note, keys in (("mod.json", ("title",)), ("editor_project.json", ("title", "name"))):
            try:
                with open(os.path.join(content_dir, a["folder"], note), encoding="utf-8") as f:
                    info = json.load(f)
            except (OSError, ValueError, RecursionError):
                continue
            t = next((info[k] for k in keys if isinstance(info, dict) and isinstance(info.get(k), str) and info[k].strip()), None)
            if t:
                a["title"] = " ".join(t.split())[:60]
                break
    c = chosen(data_dir)
    plays, msg = pick(arenas, c)
    return {"arenas": arenas, "chosen": c, "plays": plays, "message": msg}


def save_choice(data_dir, stage):
    """Save the player's pick (CHOICE_FILE), or remove it for stage None (Survival keeps its own stage while several
    arenas are installed). The next start reads it. Raises ValueError for a stage name that isn't one."""
    if stage is not None and (not isinstance(stage, str) or not stage or len(stage) > 15 or
                              not all(ch.isalnum() or ch == "_" for ch in stage)):
        raise ValueError("not a stage name: %r" % (stage,))
    _write_choice(data_dir, {"stage": stage, HANDED: _read_choice(data_dir).get(HANDED)})


# The old pick goes to a "survival-chapters" game once: a start writes FORK_FILE and notes "given" (given); the game deletes the file when
# it takes the pick. Every start writes the kinds folder anew, so each looks first (settle): the file gone means taken, for good. The
# note stays in CHOICE_FILE, because a player with one arena has no pick saved: without it that arena would be handed over again.
HANDED = "openhod"   # (CHOICE_FILE: "given" or "taken")


def settle(data_dir, fork_file):
    """At every start, before the kinds files are written: what became of a pick given at an earlier one. fork_file: the path of FORK_FILE.
    -> whether the game has taken it (now or before)."""
    v = _read_choice(data_dir)
    if v.get(HANDED) == "given":
        v[HANDED] = None if os.path.isfile(fork_file) else "taken"   # (still there: this start may take the file away or give it again)
        try:
            _write_choice(data_dir, v)
        except OSError:   # (the next start looks again)
            pass
    return v.get(HANDED) == "taken"


def given(data_dir):
    """Notes that this start wrote FORK_FILE."""
    _write_choice(data_dir, dict(_read_choice(data_dir), **{HANDED: "given"}))


FORK_FILE = "survival_arena.txt"   # (OpenHoD: HOD_FEATURE_DATA\kinds\survival_arena.txt, the fork's src/hod/survivalarena.h)
FORK_HEADER = "survivalarena 1"


def fork_text(stage):
    """The file an OpenHoD build with "survival-arena" reads (its stage start in source plays the arena; no watcher):
    "survivalarena 1", then the arena's stage name (pick's answer). "" for None (no arena: no file, Survival keeps its
    own stage). Raises ValueError on a name the fork would refuse (it would then ignore the file)."""
    if stage is None:
        return ""
    if not isinstance(stage, str) or not re.match(r"^[A-Za-z0-9_.-]{1,31}\Z", stage):
        raise ValueError("a Survival arena stage name the game's stage start can't take: %r" % (stage,))
    return "%s\n%s\n" % (FORK_HEADER, stage)


class GameMismatch(Exception):
    """The running game's Survival code is not the one the watcher was made for."""


class Watcher:
    """Keeps the stage list's entry 0 swapped with the arena's entry while a running game (proc: hodmod.Proc) is in
    Survival, and in the game's own order otherwise. tick() about 10 times a second. It writes only while no stage is
    running, and works out the order from the list itself each time, so a list the game rebuilt is simply seen again."""

    def __init__(self, proc, arena):
        self.proc, self.arena = proc, arena
        self.checked = False

    def _u32(self, a):
        b = self.proc.guest(a, 4)
        return struct.unpack(">I", b)[0] if b and len(b) == 4 else None

    def _name(self, entry):
        p = self._u32(entry + ENTRY_NAME) if entry else None
        raw = self.proc.guest(p, 16) if p else None
        return raw.split(b"\0")[0].decode("latin-1") if raw else None

    def _list(self, mgr):
        """(begin address, [entry pointers], [stage names]) of the stage list, or None for a list not there yet."""
        begin, end = self._u32(mgr + OFF_LIST), self._u32(mgr + OFF_LIST_END)
        if not begin or end is None or end < begin or (end - begin) % 4 or (end - begin) // 4 > MAX_LIST:
            return None
        n = (end - begin) // 4
        raw = self.proc.guest(begin, 4 * n) if n else b""
        if raw is None or len(raw) != 4 * n:
            return None
        ptrs = list(struct.unpack(">%dI" % n, raw))
        names = [self._name(p) for p in ptrs]
        if None in names:
            return None
        return begin, ptrs, names

    def _swap(self, mgr, begin, ptrs, i, j):
        """Swap list entries i and j, unless a stage started meanwhile (OSError when a write did not hold)."""
        if self._u32(mgr + OFF_INDEX) != IDLE:   # (read again right before writing)
            return False
        from .hodmod import GUEST_BASE
        # (entry j first: until the second write the list holds entry i twice, never a missing stage)
        self.proc.write(GUEST_BASE + begin + 4 * j, struct.pack(">I", ptrs[i]))
        try:
            self.proc.write(GUEST_BASE + begin + 4 * i, struct.pack(">I", ptrs[j]))
        except OSError:   # (the first one put back: never a list without one of its stages)
            self.proc.write(GUEST_BASE + begin + 4 * j, struct.pack(">I", ptrs[j]))
            raise
        return True

    def tick(self, leaving=False):
        """One look at the game: "swapped" or "restored" when it changed the list, else None. leaving: put the game's
        own order back (the Mod Loader is letting go of the game). Raises GameMismatch for another game build."""
        mgr = self._u32(STAGE_MANAGER)
        if not mgr:
            return None   # (the game not up yet: no build check before it, as stagetime's)
        if not self.checked:
            c = self.proc.guest(SET_PATH, len(SET_PATH_TEXT))
            if c is None or len(c) != len(SET_PATH_TEXT) or not c.strip(b"\0"):   # (a read that failed, or memory not filled yet: tried again next time;
                return None                        #  GT-2c 2026-12-05: a check this early refused the older PC build's own game)
            if c != SET_PATH_TEXT:
                raise GameMismatch("this game's Survival stage loading is not the one this mod was made for "
                                   "(%08X holds %r): nothing was changed" % (SET_PATH, c))
            self.checked = True
        if self._u32(mgr + OFF_INDEX) != IDLE:
            return None   # (not that far yet, or a stage is running: never changed under it)
        got = self._list(mgr)
        if not got:
            return None
        begin, ptrs, names = got
        survival = self._u32(GAME_MODE) == SURVIVAL and not leaving
        if survival and names[0] == BASE_STAGE and self.arena in names[1:]:
            return "swapped" if self._swap(mgr, begin, ptrs, 0, names.index(self.arena, 1)) else None
        if not survival and names[0] == self.arena and BASE_STAGE in names[1:]:
            return "restored" if self._swap(mgr, begin, ptrs, 0, names.index(BASE_STAGE, 1)) else None
        return None

    def in_list(self):
        """Whether the running game lists the arena (False also before the list is there)."""
        mgr = self._u32(STAGE_MANAGER)
        got = self._list(mgr) if mgr else None
        return bool(got) and self.arena in got[2]
