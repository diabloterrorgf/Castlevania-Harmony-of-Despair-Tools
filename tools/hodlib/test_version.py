"""HoD Tools' version stands in one place, version.py: .venv/Scripts/python.exe -I tools/hodlib/test_version.py"""
import os
import re
import subprocess
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import version  # noqa: E402

FAILS = []


def ok(what, good, detail=""):
    print(("ok   " if good else "FAIL ") + what + ("" if good else "  " + str(detail)))
    if not good:
        FAILS.append(what)


ok("numbers for Windows", version.numeric("0.11.0-SUPERALPHA") == "0.11.0.0" and version.numeric("1.2.3") == "1.2.3.0")
for bad in ("1.0", "v1.0.0", "1.0.0.0", ""):
    try:
        version.numeric(bad)
        ok("refused: %r" % bad, False)
    except ValueError:
        pass
ok("NUMERIC follows VERSION", version.NUMERIC == version.numeric(version.VERSION))

# 1.0.0 follows 0.10.1-SUPERALPHA: wherever a version is compared, and files made before stay readable.
sys.path[:0] = [os.path.join(TOOLS, "modloader"), os.path.join(TOOLS, "recompfork")]
import android_app  # noqa: E402
import forkinstall  # noqa: E402
ok("OpenHoD builds: 1.0.0 is the newest", max(("0.10.1-SUPERALPHA", "1.0.0", "v0.6.0-hod.4", "0.9.1"), key=forkinstall._vkey) == "1.0.0")
ok("the app: 1.0.0 is an update of every earlier number", android_app.version_code("1.0.0") > android_app.version_code("0.10.1-SUPERALPHA"))
old = {"tool": "HoD Level Editor", "version": "0.10.1-SUPERALPHA", "level_format": 12}
ok("a file made by 0.10.1-SUPERALPHA keeps its stamp", version.read_made_with(old) == old)
ok("... and says so", version.describe(old) == "HoD Level Editor 0.10.1-SUPERALPHA")
ok("a file made now", version.made_with(version.EDITOR) == {"tool": "HoD Level Editor", "version": version.VERSION})
ok("no word behind the number", re.fullmatch(r"\d+\.\d+\.\d+", version.VERSION), version.VERSION)

# An assignment of a version of its own anywhere in the tools: what 0.9.1 did in version.py beside the published 0.10.1.
names = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "tools", "publish"], capture_output=True, check=True).stdout.decode().split("\0")
own = re.compile(r"""(?m)^\s*(?:set\s+|const\s+|let\s+|var\s+)?(?:TOOLS?_|HOD_TOOLS_)?VERSION\s*=\s*["']?\d+\.\d+\.\d+""")
others = ("tools/hodlib/ffmpegtools.py", "tools/hodlib/steamless.py", "tools/hodproxy/behaviour/wamr/vendor_wamr.py")   # (another program's version)
second = []
for n in names:
    if n.endswith((".py", ".js", ".ps1", ".cmd", ".sh", ".html")) and n not in ("tools/hodlib/version.py",) + others:
        with open(os.path.join(ROOT, n), encoding="utf-8", errors="replace") as f:
            if own.search(f.read()):
                second.append(n)
ok("no second place with the version", not second, second)

print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
