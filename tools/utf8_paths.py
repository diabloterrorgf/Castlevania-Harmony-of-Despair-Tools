"""Gives a program of ours UTF-8 as its Windows code page, so that it opens files in every folder: C:\\Users\\Jörg, a desktop with a Korean name.
Our small programs and the SDK's translator take their paths as plain bytes (main, fopen, toml++). Without this Windows hands them those in
the PC's old code page, which lacks most letters. Counts from Windows 10 1903 on. For copies that are passed on: recompfork/pc_kit.py, make_package.py."""
import glob
import os
import subprocess
import tempfile

MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
  </requestedPrivileges></security></trustInfo>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>
  </windowsSettings></application>
</assembly>
"""


def has(exe):
    with open(exe, "rb") as f:
        return b">UTF-8</activeCodePage>" in f.read()


def give(exe):
    """Puts it into the program file (Windows' own mt.exe, of the SDK that builds our programs)."""
    kits = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Windows Kits", "10", "bin")
    mt = sorted(glob.glob(os.path.join(glob.escape(kits), "10.*", "x64", "mt.exe")), key=lambda p: [int(n) for n in p.split(os.sep)[-3].split(".")])
    if not mt:
        raise SystemExit("mt.exe of the Windows SDK isn't in %s" % kits)
    fd, path = tempfile.mkstemp(suffix=".manifest")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(MANIFEST)
        r = subprocess.run([mt[-1], "-nologo", "-manifest", path, "-outputresource:%s;#1" % os.path.abspath(exe)], capture_output=True, text=True, errors="replace")
    finally:
        os.remove(path)
    if r.returncode or not has(exe):
        raise SystemExit("%s didn't get its code page: %s" % (exe, (r.stdout + r.stderr).strip()))
