"""OpenHoD's game, made on the player's Windows PC from their own files (docs/research/WINDOWS_BUILD_ON_PC_PLAN.md). The work is phone_code.py's:
translate, compile, link, stop and go on, keep what an update doesn't change. Here is what a PC does otherwise:

  - the program comes finished, with the list of the game's modules in it; the game itself becomes openhod_game.dll beside it
  - Windows' linker (LLD's) and its files

kit: the folder recompfork/pc_kit.py made. Its programs start without anything installed."""
import os

import phone_code
from phone_code import CodeError, Stopped   # noqa: F401  (for the page)


def programs(kit):
    return {n: [os.path.join(kit, "programs", file)] for n, file in (("rexglue", "rexglue.exe"), ("clang", "clang.exe"), ("ld", "lld-link.exe"))}


class Code(phone_code.Code):
    ENDED = "Windows ended the build: close other programs and go on"
    HERE, FULL = "on this drive", "the drive is full"
    LISTED = False
    MODE = 0o600   # (a file nobody may write to couldn't be replaced or removed later)

    def _link(self, modules, objects, to):
        """The game's DLL and the modules'. Every link takes all its words from a file: there are too many for a command."""
        tasks = []
        for one in [self.recipe["main"]] + [m for m, _ in modules]:
            words = self._fill(self.recipe["link"] + one["link"]) + [os.path.join(self.kit, "ours", n) for n in one["ours"]] + objects[one["folder"]]
            listed = os.path.join(self.work, "link_%s.txt" % one["folder"])
            with open(listed, "w", encoding="utf-8") as f:
                f.write("\n".join('"%s"' % w.replace("\\", "/") if not w.startswith("/") else '"%s"' % w for w in
                                  words + ["/implib:" + os.path.join(self.work, one["folder"] + ".lib"), "/out:" + os.path.join(to, one["library"])]))
            tasks.append((one["library"], self.programs["ld"] + ["@" + listed], 1, lambda: None))
        self._all(tasks, "Putting the game together", 970, 30)
