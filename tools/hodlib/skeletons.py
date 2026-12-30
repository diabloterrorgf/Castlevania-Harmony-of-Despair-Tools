"""The stage goes on when every player is a skeleton: a level's own choice (T-recomp-fork-skeletons-go-on), OpenHoD only.

In the game a stage has failed once every player is dead or a skeleton, and a beaten skeleton costs 3:00 of the clock. A level with
"skeletons_go_on": true (Level settings, "Skeletons fight on") goes on: no time is lost, a lone player comes back as a skeleton
too, and at the clear each skeleton becomes itself again, as only a living player can open the boss chest. The stage still ends
by its clear, its time and Quit Stage. A level's script can say the same for the running stage: hod.skeletons_go_on(on).

The chapter's manifest and mod.json carry the key, so it is in the level's content hashes and its online fingerprint
(levelsettings). A start writes kinds\\skeletons.txt (the fork's src/hod/skeletons/skeletons.h) for a build whose stamp lists
FEATURE; another build is refused, as the level would end there at once (modloader._skeletons).
"""
import re

KEY = "skeletons_go_on"              # in the level, the chapter's manifest and mod.json: true, or not there
FEATURE = "skeletons-go-on"          # (openhod.json "features")
FILE = "skeletons.txt"
HEADER = "skeletons 1"
STAGE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,31}\Z")
SCRIPT_RE = re.compile(r"\bskeletons_go_on\b")   # (the script's own way: hod.skeletons_go_on)


def on(v):
    """Whether a level project, manifest or mod.json asks for it: only true does."""
    return isinstance(v, dict) and v.get(KEY) is True


def text(stages):
    """The kind file for these stages' names, sorted; "" for none (then no file)."""
    rows = sorted({s for s in stages if isinstance(s, str) and STAGE_RE.match(s)})
    return "\n".join([HEADER] + rows) + "\n" if rows else ""
