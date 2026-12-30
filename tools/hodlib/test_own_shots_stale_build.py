"""A level's enemy made from scratch that has projectiles while its build is from before them (B-tools-own-shots-stale-build):
the level's package says to build the enemy again. No game, DLC or compiler is needed (stand-in host libraries).

  .venv/Scripts/python.exe -I tools/hodlib/test_own_shots_stale_build.py"""
import os
import shutil
import sys
import tempfile
import wave

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import test_enemy_any_address as aa  # noqa: E402
from hodlib import test_enemy_own_same_name as own  # noqa: E402


def main():
    tmp = tempfile.mkdtemp(prefix="hod_shotstale_")
    keep = ce.target_is_openhod, ce.any_names
    ce.target_is_openhod, ce.any_names = lambda: True, lambda: True
    try:
        art, content, game = (os.path.join(tmp, x) for x in ("art", "content", "game"))
        os.makedirs(art)
        os.makedirs(game)
        aa.dlc(content)
        for f in ("a.wav", "b.wav"):
            with wave.open(os.path.join(art, f), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050), w.writeframes(bytes(4410))
        plain = own.enemy(art, own.NAME, aa.U1, shots=False)
        shoots = own.enemy(art, own.NAME, aa.U1)
        own.build(plain, art, os.path.join(tmp, "old"))
        own.build(shoots, art, os.path.join(tmp, "new"))
        # (projectiles its AI never fires)
        own.build(dict(shoots, ai=None, own=dict(shoots["own"], move=plain["own"]["move"])), art, os.path.join(tmp, "quiet"))
        old, new, quiet = (ce.module_store(os.path.join(tmp, x)) for x in ("old", "new", "quiet"))
        # (the AI as it was built: it doesn't fire the new projectiles yet, so its own check sees no change)
        later = dict(shoots, ai=plain["ai"])
        aa.raises(lambda: own.level(content, game, 20, later, art, old), ce.CustomEnemyError,
                  "it has projectiles its last build was made without: build it again in the Enemy Maker",
                  "projectiles newer than the build: refused, with what to do")
        for what, e, store in (("projectiles and a build with them", shoots, new),
                               ("none, though its build has some", plain, quiet), ("none, and a build without", plain, old)):
            try:
                own.level(content, game, 20, e, art, store)
                why = ""
            except ce.CustomEnemyError as ex:
                why = str(ex)
            aa.check(not why, "%s: taken %s" % (what, why))
    finally:
        ce.target_is_openhod, ce.any_names = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(aa.FAILS))
    return 1 if aa.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
