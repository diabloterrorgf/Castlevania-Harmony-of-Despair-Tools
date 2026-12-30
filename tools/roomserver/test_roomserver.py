"""The room server: its rules, its limits and its brake, on this PC without Cloudflare (dev.mjs); the known answers of the sealing.
Needs Node 22 or newer, no package.

  py -3 -I tools/roomserver/test_roomserver.py"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    node = shutil.which("node")
    runs = [[sys.executable, "-I", os.path.join(HERE, "make_sealing_vectors.py"), "--check"]]
    if node:
        runs += [[node, os.path.join(HERE, "test_worker.mjs")] + extra for extra in ([], ["--sleep"])]
    else:
        print("test_roomserver: no Node on this PC, only the known answers are checked")
    failed = 0
    for cmd in runs:
        failed += subprocess.run(cmd, timeout=300).returncode != 0
    print("test_roomserver: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
