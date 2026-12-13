"""Editor and build-tool caps (one place for the editor page, Play / Install, chapter packages and the Mod Loader).

The caps were chosen for the Wrexxial / HoD proxy route:

  music_zones        zones in a level (hodlib/musiczones.py; the Lua script tests every zone for each local player each
                     frame)
  chest_pools        level chest pools (editor data only: nothing of a pool reaches the game, only the chests' params)
  chest_pool_items   items in one level chest pool (each one is an (item, chance) word pair in the chest's params)
  patrol_paths       patrol paths in one layer of a level (a path keeps 32 points)
  patrol_links       enemies on patrol paths in one level
  own_wall_pictures  own pictures per kind (ewall / bwall) in a level
"""

WREX = {"music_zones": 64, "chest_pools": 100, "chest_pool_items": 100, "patrol_paths": 64, "patrol_links": 512,
        "own_wall_pictures": 32}


_DETECTED = []   # (the exe the tools find by themselves, looked for once)


def tool_exe():
    """The game exe the tools are set to: the Mod Loader's setting (its config), else the one the tools detect. One answer
    for the editor page, Play / Install, chapter packages and the Mod Loader, so they never disagree on a cap."""
    try:
        from modloader import modloader as ml
        exe = (ml.config() or {}).get("exe")
        if exe:
            return exe
    except Exception:   # (no Mod Loader here, or no config yet)
        pass
    if not _DETECTED:
        try:
            from . import gamepaths
            _DETECTED.append(gamepaths.detect().get("exe"))
        except Exception:
            _DETECTED.append(None)
    return _DETECTED[0]


def limits(exe=None):
    """The caps for the game at `exe` (None: tool_exe()): a dict with the keys of WREX (a fresh copy)."""
    return dict(WREX)


def limit(name, exe=None):
    return limits(exe)[name]
