"""Files whose full path has 260 characters or more (B-fork-long-paths-not-opened): opened by this process.

Windows refuses them ("cannot find the path") unless the process is marked for long paths. Python's manifest asks for the
mark, but Windows gives it only where the system setting LongPathsEnabled is on, and most PCs have it off. The mark is one
bit of this process's own environment block (PEB.IsLongPathAwareProcess, Windows 10 1607 and later), so enable() sets it,
as the Go runtime does for every Go program and OpenHoD for itself (src/hod/platform/longpaths.h there). No system setting
is read or changed, and no other process is affected.

Importing the module enables them; hodlib/gamepaths.py and tools/hodtools.py do. Programs the tools start (ffmpeg, the
compiler, cmd) are not covered, and Windows starts no program whose own path is that long.
"""
import ctypes
import os

LIMIT = 260   # the first length Windows refuses without the mark
_AWARE = 0x80


def _ntdll():
    n = ctypes.WinDLL("ntdll")
    n.RtlGetCurrentPeb.restype = ctypes.c_void_p
    n.RtlAreLongPathsEnabled.restype = ctypes.c_ubyte
    return n


def on():
    """Whether this process opens such paths now."""
    if os.name != "nt":
        return True
    try:
        return bool(_ntdll().RtlAreLongPathsEnabled())
    except (OSError, AttributeError):   # (a Windows before 1607)
        return False


def enable():
    """Mark this process. True when long paths work from here on; False on a Windows without the mark."""
    if os.name != "nt" or on():
        return True
    try:
        n = _ntdll()
        n.RtlAreLongPathsEnabled
        bits = ctypes.c_ubyte.from_address(n.RtlGetCurrentPeb() + 3)
    except (OSError, AttributeError, TypeError):
        return False
    before = bits.value
    bits.value = before | _AWARE
    if on():
        return True
    bits.value = before
    return False


def start_refusal(exe):
    """Why Windows can't start this program because of its path's length, for the player; None when it can."""
    n = len(os.path.abspath(exe))
    if os.name != "nt" or n < LIMIT:
        return None
    return ("Windows can't start the game from this folder: the full path of %s has %d characters, and Windows allows "
            "at most %d. Move the game to a folder with a shorter path, such as C:\\Games\\HoD." % (os.path.basename(exe), n, LIMIT - 1))


enable()
