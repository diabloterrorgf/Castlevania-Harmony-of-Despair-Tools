"""The Mod Loader's notes about levels with more music zones than the game holds (modloader._music_zones_text).

  py -3 -I tools/modloader/test_music_zone_notes.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import modloader  # noqa: E402
from hodlib import musiczones, toolcaps  # noqa: E402

failed = 0


def check(what, ok):
    global failed
    print(("ok    " if ok else "FAIL  ") + what)
    failed += not ok


def run(fork, counts):
    """(text, notes) of a start on OpenHoD (fork) or the older game, with {stage: how many zones}."""
    z = {"x": 0, "y": 0, "w": 16, "h": 16, "cue": "BGM_A"}
    keep = modloader._fork_music_zones, modloader.marketplace, musiczones.zones_from_content, toolcaps.is_fork
    modloader._fork_music_zones = lambda exe: fork
    modloader.marketplace = lambda cfg: ""
    musiczones.zones_from_content = lambda content, exe=None: {s: [dict(z)] * n for s, n in counts.items()}
    toolcaps.is_fork = lambda exe: fork
    try:
        notes = []
        return modloader._music_zones_text({"exe": os.path.join(HERE, "no_such_game.exe")}, notes), notes
    finally:
        modloader._fork_music_zones, modloader.marketplace, musiczones.zones_from_content, toolcaps.is_fork = keep


old = toolcaps.WREX["music_zones"]
text, notes = run(False, {"stage40_00": old + 1, "stage41_00": old})
check("the older game: no file (the Lua script switches)", text is None)
check("the older game: one note names the game, its number and only the level over it: %r" % notes,
      len(notes) == 1 and "(%d)" % old in notes[0] and "stage40_00 has %d" % (old + 1) in notes[0]
      and "stage41_00" not in notes[0] and "OpenHoD is" not in notes[0])
check("the older game: no note at its number", run(False, {"stage41_00": old}) == (None, []))
most = musiczones.FORK_MAX_ZONES
text, notes = run(True, {"stage40_00": most + 1, "stage41_00": 2})
check("OpenHoD: the level over its number is left out and named, the other runs: %r" % notes,
      len(notes) == 1 and "stage40_00 has %d" % (most + 1) in notes[0] and "stage40_00" not in text
      and text.count("stage41_00") == 2)
text, notes = run(True, {"stage40_00": old + 1})
check("OpenHoD: more than the older game's number: no note", notes == [] and text.count("stage40_00") == old + 1)
sys.exit(1 if failed else 0)
