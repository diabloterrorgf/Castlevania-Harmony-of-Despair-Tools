r"""HoD tools as one program: what the release package's launchers start (compiled into hodtools.exe with Nuitka by
tools/build_exe.py; in this checkout `python tools/hodtools.py <command>` does the same).

  hodtools editor [--port 8765] [--no-browser]     the level editor (builds its library from the game's files first)
  hodtools loader [--no-browser]                   the Mod Loader
  hodtools play --stage stageNN_NN [...]            start the game straight into a stage (what the editor's Play runs)
  hodtools use-game <OpenHoD.exe> | --default which game the tools use
  hodtools check <file.hodmod> [--option id=value]  a mod checked as the Mod Loader checks it: its Lua scripts, its
                                                   status, every hash that differs from what its recipes make
  hodtools build-hashes <file.hodmod> [--out f | --in-place]   the same, then the mod written again with the real
                                                   hashes (hodlib/modcheck.py has the details)
  hodtools test <mod folder | file.hodmod> [-v]   the mod's behaviour scripts run offline (no game) against its
                                                   tests/*.json; --from-log <the game's log> makes a test from a
                                                   hod.debug.record recording (hodlib/modtest.py has the details)
  hodtools new <kind> <name> [--out F]            a working mod skeleton (kinds: script, item, enemy, character,
                                                   level-feature) with notes, a README and hod.* autocomplete
  hodtools pack <mod folder> [-o out.hodmod]      a mod folder (hodmod.json + files/) packed into a .hodmod, checked
                                                   as the Mod Loader reads it (then: hodtools check)
  hodtools modernize <file.hodmod | mod folder> [-o <new folder>]   a format 1 mod written again as format 2 (no slot
                                                   numbers) in a new folder, with a report of what its author must
                                                   decide or change; the mod itself stays as it is (hodlib/modernize.py)
  hodtools reload <mod id> [--watch PATH ...]     hot reload: a Debug script mod's scripts and data swapped into the
                                                   running game through the Mod Loader; --watch reloads after each
                                                   save (hodlib/hotreload.py has the details)

  hodtools enemy-script check | convert | run <file>   a script enemy's Lua checked, an AI in the old language turned
                                                   into Lua, a script run without the game (hodlib/enemychecks.py)

  hodtools items [--type T] [--find TEXT] [--package N] [--json]   the item catalog: type, row, id, name
  hodtools names <text> [--kind K] [--uuid] [--json]   the game: names a format 2 mod uses for the game's own items,
                                                   characters, enemies and stages (game:weapon/confodere)
  hodtools list-chests [--stage 00-03] [--hard | --normal]   the chests of the game's stages: the place a format 2 mod
                                                   writes in loot.chests ("boss" or a number from 1), style, x, y
  hodtools hodsense [--selftest all | --help | COMMAND ...]   Game-sense: reads the running game (players, enemies,
                                                   hits, menus, the save) and presses a ViGEm pad, to check a mod
                                                   without judging screenshots (docs\HODSENSE_FOR_MOD_CREATORS.md)

The editor and the loader also run these themselves: editor-server, loader-server, extract-library,
extract-portraits, extract-sprites, extract-gimmick-sprites.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import longpaths  # noqa: E402,F401  (paths of 260 characters and more, before anything opens a file)


def _run(module_main, prog, rest):
    sys.argv = [prog] + rest
    return module_main()


def main():
    args = sys.argv[1:]
    cmd, rest = (args[0], args[1:]) if args else ("editor", [])
    if cmd in ("editor", "loader"):
        import start
        return _run(start.main, "start", [cmd] + rest)
    if cmd == "editor-server":
        from editor import server
        return _run(server.main, "server", rest)
    if cmd == "loader-server":
        from modloader import modloader
        return _run(modloader.main, "modloader", rest)
    if cmd == "play":
        import play_chapter
        return _run(play_chapter.main, "play_chapter", rest)
    if cmd in ("hodsense", "hodsense-pad", "hodsense-softpad"):   # (tools/hodsense: its modules sit next to this file when compiled)
        if os.name != "nt":
            print("Game-sense works on Windows only", file=sys.stderr)
            return 2
        if cmd == "hodsense-pad":
            sys.argv = ["paddaemon"] + rest
            import paddaemon   # noqa: F401  (a script: it plugs the pad and serves 127.0.0.1:47615 until 'quit')
            return 0
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hodsense"))   # (checkout: the files)
        if cmd == "hodsense-softpad":
            import softpad
            return softpad.main(rest)
        import hodsense
        return hodsense.main(rest)
    if cmd == "extract-library":
        import extract_library
        return _run(extract_library.main, "extract_library", rest)
    if cmd == "extract-portraits":
        import extract_portraits
        return _run(extract_portraits.main, "extract_portraits", rest)
    if cmd == "extract-sprites":
        import extract_sprites
        return _run(extract_sprites.main, "extract_sprites", rest)
    if cmd == "extract-gimmick-sprites":
        import extract_gimmick_sprites
        return _run(extract_gimmick_sprites.main, "extract_gimmick_sprites", rest)
    if cmd in ("check", "build-hashes"):   # (Dana's request 6: modders' real result hashes)
        from hodlib import modcheck
        return modcheck.main([cmd] + rest)
    if cmd == "test":   # (follow-up B part 6: the offline runner, spec v0.20 F)
        from hodlib import modtest
        return modtest.main(rest)
    if cmd == "new":   # (T-tools-mod-templates)
        from hodlib import modnew
        return modnew.main(rest)
    if cmd == "pack":
        from hodlib import modpack
        return modpack.main(rest)
    if cmd == "modernize":   # (T-recomp-fork-mod2-author-tools)
        from hodlib import modernize
        return modernize.main(rest)
    if cmd == "reload":   # (T-api-hot-reload, spec v0.70)
        from hodlib import hotreload
        return hotreload.main(rest)
    if cmd == "enemy-script":   # (T-em-script-enemies step 4)
        from hodlib import enemychecks
        return enemychecks.main(rest)
    if cmd == "items":   # (T-loader-items-dump)
        from hodlib import itemsdump
        return itemsdump.main(rest)
    if cmd == "names":   # (T-recomp-fork-mod-row-index-auto: the names of mod format 2)
        from hodlib import gamenames
        return gamenames.main(rest)
    if cmd == "list-chests":   # (T7: the places a format 2 mod's loot.chests names)
        from hodlib import sharedloot
        return sharedloot.main(rest)
    if cmd == "use-game":
        import use_game
        return _run(lambda: use_game.main(sys.argv[1:]), "use_game", rest)   # (its main takes the arguments)
    sys.stderr.write(__doc__)
    return 2


def _quiet_main():
    from hodlib import apprun
    apprun.allow_ctrl_c()
    try:
        return main()
    except KeyboardInterrupt:   # (Ctrl+C in the window: no traceback; the server child has stopped too)
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    sys.exit(_quiet_main() or 0)
