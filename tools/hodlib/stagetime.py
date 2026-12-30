"""A stage's time limit, and the Mod Loader's watcher that sets it while the game runs (Enhanced Level Editor
Features game mod; until 2026-12-06 its own game mod, Custom time limit).

Research: docs/research/TIME_LIMIT.md. Every stage starts with a 30:00 countdown: the stage-start code
(sub_82592B18) writes 1800.0 (Survival: 180.0) into the stage manager's limit field once, and each frame
(sub_825950B0) compares elapsed + penalty with it. A level asks for its own limit (whole minutes, MIN_MINUTES to
MAX_MINUTES); its chapter carries it as "time_limit" (seconds) and needs the game mod MOD_ID. While the game
runs, Watcher.tick() reads the stage manager and, right after a stage whose package asks for a limit starts,
writes that limit over the game's own 1800.0. Nothing else is changed.
"""
import json
import os
import re
import struct

MOD_ID = "collision-shapes"          # the built-in game mod that runs it: Enhanced Level Editor Features
# (until 2026-12-06 the game mod "time-limit", Custom time limit: folded into it. Chapters, packs and loader data that
# name the old id or uuid mean MOD_ID: kinds.NEED_ALIASES, levelrefs.FOLDED_UUIDS)
LEGACY_ID = "time-limit"
LEGACY_UUID = "c1aecf54-2b89-568d-bb23-656c766fd572"
DEFAULT_SECONDS = 1800               # the game's own limit (30:00)
MIN_MINUTES, MAX_MINUTES = 3, 99     # (the HUD shows at most 99:59.99; under 3 minutes is Survival's own round)
DEFAULT_MINUTES = 30
SHORT_MINUTES = 10                   # (the level check says a limit under this is very short)

# Guest addresses (TU2: the same in every older build)
STAGE_MANAGER = 0x8291D9C8           # -> the stage manager (dev_unlock_lib.STAGE_MANAGER)
GAME_MODE = 0x82933588 + 0xFB8       # game state +0xFB8: 2 = Survival (its own 180 s, never changed)
SURVIVAL = 2
LIMIT_CONST = 0x821DC920             # the game's 1800.0, read by the stage-start code
OFF_INDEX, OFF_LIST, OFF_LIST_END = 0x0C, 0xCC, 0xD0   # current stage's index; stage list begin / end
OFF_ELAPSED, OFF_LIMIT = 0x50, 0x64
ENTRY_NAME = 0x10                    # a stage list entry: +0 chapter, +0x10 -> the stage's name
GAME_LIMIT = struct.pack(">f", float(DEFAULT_SECONDS))   # 44 E1 00 00
MAX_LIST = 256                       # (more entries than any game has: a damaged read)


def minutes_ok(v):
    """Whether v is a time limit a level may ask for (whole minutes, MIN_MINUTES to MAX_MINUTES)."""
    return isinstance(v, int) and not isinstance(v, bool) and MIN_MINUTES <= v <= MAX_MINUTES


def seconds_ok(v):
    """Whether v is a chapter's time_limit (seconds): whole minutes in range."""
    return isinstance(v, int) and not isinstance(v, bool) and v % 60 == 0 and minutes_ok(v // 60)


def project_seconds(project):
    """A level project's time limit in seconds, 0 when its custom time limit is off or is the game's own 30:00 (then
    nothing needs the mod). Raises ValueError for a limit that is on but out of range (the editor's level check says
    the same)."""
    if not isinstance(project, dict) or not project.get("custom_time_limit"):
        return 0
    m = project.get("time_limit_minutes", DEFAULT_MINUTES)
    if not minutes_ok(m):
        raise ValueError("the custom time limit must be a whole number of minutes from %d to %d (Level settings)"
                         % (MIN_MINUTES, MAX_MINUTES))
    return 0 if m * 60 == DEFAULT_SECONDS else m * 60


def manifest_seconds(m):
    """A chapter's (manifest or mod.json) time limit in seconds, 0 for none, an invalid one or the game's own 30:00."""
    v = m.get("time_limit") if isinstance(m, dict) else None
    return v if seconds_ok(v) and v != DEFAULT_SECONDS else 0


def show(seconds):
    """'12:00' for 720."""
    return "%d:%02d" % (seconds // 60, seconds % 60)


def _stage_of(folder):
    """The stage name in a content package folder's stage definition (data/stage/stageNN_def.dat), or None."""
    from .stage import StageDef
    d = os.path.join(folder, "data", "stage")
    try:
        for f in os.listdir(d):
            if f.startswith("stage") and f.endswith("_def.dat"):
                with open(os.path.join(d, f), "rb") as fh:
                    defs = StageDef.parse_all(fh.read(0x98 * 4))
                if len(defs) == 1:
                    return defs[0].stage
    except OSError:
        pass
    return None


def limits_from_content(content_dir):
    """{stage name: seconds} for the installed packages in content_dir that ask for a time limit: chapters installed
    by the Mod Loader (HoDMod_NN, mod.json "time_limit") and the level editor's installs and Play copies
    (HoDEditor_NN, the level in editor_project.json)."""
    out = {}
    try:
        names = sorted(os.listdir(content_dir)) if content_dir and os.path.isdir(content_dir) else []
    except OSError:
        names = []
    for d in names:
        full = os.path.join(content_dir, d)
        if d.endswith(".old") or not os.path.isdir(full):
            continue
        secs = 0
        try:
            if d.startswith("HoDMod_"):
                with open(os.path.join(full, "mod.json"), encoding="utf-8") as f:
                    secs = manifest_seconds(json.load(f))
            elif d.startswith("HoDEditor_"):
                with open(os.path.join(full, "editor_project.json"), encoding="utf-8") as f:
                    secs = project_seconds(json.load(f))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            secs = 0
        if secs and secs != DEFAULT_SECONDS:
            stage = _stage_of(full)
            if stage:
                out[stage] = secs
    return out


FORK_FILE = "stage_time.txt"   # (OpenHoD: HOD_FEATURE_DATA\kinds\stage_time.txt, the fork's src/hod/stagetime.h)
FORK_HEADER = "stagetime 1"


def fork_text(limits):
    """The file an OpenHoD build with "stage-time" reads (its stage start in source sets each listed stage's limit; no
    watcher): "stagetime 1", then "<stage> <seconds>" per stage of limits ({stage name: seconds}), sorted. "" when no
    stage asks for its own limit (then no file: every stage keeps 30:00). Raises ValueError on a stage name or a limit
    the fork would refuse (it would then ignore the whole file)."""
    rows = []
    for stage, secs in sorted((limits or {}).items()):
        if not isinstance(stage, str) or not re.match(r"^[A-Za-z0-9_.-]{1,31}\Z", stage):
            raise ValueError("a stage name the game's time limit table can't hold: %r" % (stage,))
        if not seconds_ok(secs):
            raise ValueError("stage %s: a time limit of %r seconds (whole minutes from %d to %d)" % (
                stage, secs, MIN_MINUTES, MAX_MINUTES))
        if secs != DEFAULT_SECONDS:
            rows.append("%s %d" % (stage, secs))
    return "\n".join([FORK_HEADER] + rows) + "\n" if rows else ""


class GameMismatch(Exception):
    """The running game's clock is not the one the watcher was made for."""


class Watcher:
    """Sets the time limit of the stages in `limits` ({stage name: seconds}) in a running game (proc: hodmod.Proc).
    tick() about 10 times a second; it writes only over the game's own 1800.0, never in Survival."""

    def __init__(self, proc, limits):
        self.proc, self.limits = proc, dict(limits)
        self.checked = False

    def _u32(self, a):
        b = self.proc.guest(a, 4)
        return struct.unpack(">I", b)[0] if b and len(b) == 4 else None

    def stage(self):
        """(stage manager address, the current stage's name), or (None, None) when the game is not that far yet."""
        mgr = self._u32(STAGE_MANAGER)
        if not mgr:
            return None, None
        idx, begin, end = self._u32(mgr + OFF_INDEX), self._u32(mgr + OFF_LIST), self._u32(mgr + OFF_LIST_END)
        if idx is None or not begin or end is None or end < begin or (end - begin) // 4 > MAX_LIST or idx >= (end - begin) // 4:
            return mgr, None
        e = self._u32(begin + 4 * idx)
        p = self._u32(e + ENTRY_NAME) if e else None
        raw = self.proc.guest(p, 16) if p else None
        if not raw:
            return mgr, None
        return mgr, raw.split(b"\0")[0].decode("latin-1")

    def tick(self):
        """One look at the game: returns (stage, seconds) when it set a limit, else None. Raises GameMismatch when
        the game's own 1800.0 is not where it should be (another game build: nothing is written)."""
        mgr = self._u32(STAGE_MANAGER)
        if not mgr:
            return None
        if not self.checked:   # (once the game is up: its constant, read-only data the stage start loads)
            c = self.proc.guest(LIMIT_CONST, 4)
            if c is None:   # (a read that failed: tried again next time)
                return None
            if c != GAME_LIMIT:
                raise GameMismatch("this game's stage clock is not the one this mod was made for: nothing was changed")
            self.checked = True
        if self.proc.guest(mgr + OFF_LIMIT, 4) != GAME_LIMIT:
            return None   # (not a fresh stage start: already set, Survival's 180, or between stages)
        if self._u32(GAME_MODE) == SURVIVAL:
            return None
        mgr2, name = self.stage()
        secs = self.limits.get(name) if name and mgr2 == mgr else None
        if not secs or secs == DEFAULT_SECONDS:
            return None
        if self.proc.guest(mgr + OFF_LIMIT, 4) != GAME_LIMIT:   # (read again right before writing)
            return None
        from .hodmod import GUEST_BASE
        self.proc.write(GUEST_BASE + mgr + OFF_LIMIT, struct.pack(">f", float(secs)))
        return name, secs
