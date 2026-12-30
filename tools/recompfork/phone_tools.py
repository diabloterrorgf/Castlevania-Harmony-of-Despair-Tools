"""The Mod Loader's Python files for OpenHoD's Android app, as one zip: what tools/modloader/phone.py needs and no more
(no tests, no browser page), and the mods that come with the tools. android_app.py puts it in the app; the app unpacks it once per version.

  py -3 -I tools/recompfork/phone_tools.py OUT.zip"""
import concurrent.futures
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FOLDERS = ("tools/hodlib", "tools/charhost", "tools/modloader", "tools/enemyhost")   # (the last: the script engine's enemy catalogue)
KEEP = (".py", ".json", ".txt", ".lua", ".bin", ".hodmod")   # (code and the tables it reads)
LEAVE = re.compile(r"/(tests?|static|builtin|luals|__pycache__)/|/test_|/testmods2?\.py$"
                   # what publish/publish_snapshot.py keeps out of the public source: our own working tools, and code ported from Dana's
                   # older mods (test_publish_snapshot.py compares the two)
                   r"|/tools/(guards|cotmmodule|nathanmodule)/|/behaviour/proof/|/recompfork/relay_trial\.py$"
                   r"|/tools/(safe_commit|todo_check|changelog_release|make_repo_upload)\.py$")
STAMP = (2026, 1, 1, 0, 0, 0)   # (the same files give the same zip)


def files():
    """The files git knows, so nothing of this PC's own (loader_data, caches, the player's lists) gets in."""
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--"] + list(FOLDERS) + ["tools/*.py"], capture_output=True, check=True)
    names = [n for n in r.stdout.decode("utf-8").split("\0") if n]
    return sorted(n for n in names if n.endswith(KEEP) and not LEAVE.search("/" + n)
                  and (n.count("/") > 1 or n.endswith(".py")))


def make(out):
    names = files()
    if "tools/modloader/phone.py" not in names:
        raise SystemExit("tools/modloader/phone.py is not in git yet")
    size = 0

    def read(name):
        with open(os.path.join(ROOT, *name.split("/")), "rb") as f:
            return f.read()
    with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z, \
            concurrent.futures.ThreadPoolExecutor(8) as pool:
        for n, data in zip(names, pool.map(read, names)):
            size += len(data)
            z.writestr(zipfile.ZipInfo(n, STAMP), data, zipfile.ZIP_DEFLATED)
    os.replace(out + ".part", out)
    return {"files": len(names), "bytes": size, "zip": os.path.getsize(out)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(make(sys.argv[1]))
