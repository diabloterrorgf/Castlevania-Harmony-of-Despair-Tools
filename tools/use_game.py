"""Choose which installed game the editor, the mod loader and Play use (writes paths.json next to tools/).

  python tools/use_game.py                       show the game in use
  python tools/use_game.py <OpenHoD.exe>   use that game: its data, DLC and saves are found from the exe
                                                 (OpenHoD only)
  python tools/use_game.py --default             back to what is found by itself (the checkout's own game)

Restart the editor and the mod loader afterwards (they read the paths when they start).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import gamepaths, openhodplace  # noqa: E402

PATHS_JSON = os.path.join(gamepaths.ROOT, "paths.json")


def show():
    p = gamepaths.detect()
    print("Game:          ", p["exe"] or "(not found)")
    print("Game files:    ", p["game_data"] or "(not found)")
    print("DLC and saves: ", p["content_root"] or "(not found)")
    print("Chosen in:     ", PATHS_JSON if os.path.exists(PATHS_JSON) else "(found by itself)")


def main(argv):
    if not argv:
        return show()
    if argv[0] == "--default":
        if os.path.exists(PATHS_JSON):
            os.remove(PATHS_JSON)
        return show()
    exe = os.path.abspath(argv[0])
    try:
        exe = openhodplace.chosen(exe)
    except openhodplace.PlaceError as e:
        raise SystemExit(str(e)) from None
    game_data = next((c for c in gamepaths.game_data_candidates(exe) if gamepaths.valid_game_data(c)), None)
    if not game_data:
        raise SystemExit("the game's files were not found next to %s (game-data or assets folder)" % exe)
    cands = gamepaths.content_candidates(exe)
    found = [c["path"] for c in cands if gamepaths.content_has_title(c["path"])]
    content = found[0] if found else cands[0]["path"]   # (never played yet: the folder the game will use)
    with open(PATHS_JSON, "w", encoding="utf-8") as f:
        json.dump({"exe": exe, "game_data": os.path.abspath(game_data), "content_root": os.path.abspath(content)}, f, indent=1)
    show()


if __name__ == "__main__":
    main(sys.argv[1:])
