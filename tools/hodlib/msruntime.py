"""Microsoft's Visual C++ Runtime (x64), which the program that makes OpenHoD and OpenHoD itself need. The package doesn't bring it (user,
2026-12-27): HoD Tools says that it is missing and opens Microsoft's own download in the browser; the player installs it. HoD Tools never
downloads or runs it. HoD Tools itself starts without it (hodtools.exe has Python's own vcruntime140.dll and vcruntime140_1.dll beside it).

The pages show it with modloader/static/msruntime.js. docs/research/WINDOWS_BUILD_ON_PC_PLAN.md 11."""
import ctypes
import os
import re

from . import apprun, gamepaths

URL = "https://aka.ms/vc14/vc_redist.x64.exe"   # (Microsoft's permanent link to the newest one: learn.microsoft.com/cpp/windows/latest-supported-vc-redist)
FILES = ("msvcp140.dll", "msvcp140_atomic_wait.dll", "vcruntime140.dll", "vcruntime140_1.dll")
THEIRS = re.compile(r"(msvcp|vcruntime|concrt|vccorlib)\d+(_\w+)?\.dll$", re.I)   # (never in the package or in a copy made with it)
NEEDED = (14, 44)   # (of the Visual Studio our programs are built with: recompfork/pc_kit.py refuses a kit built with a newer one)
NAME = "Microsoft's Visual C++ Runtime"   # (msruntime.js knows a refusal by it)
MISSING = "Windows needs a small part from Microsoft before OpenHoD can be made or started: " + NAME + "."
TOO_OLD = "Windows needs a newer version of a small part from Microsoft before OpenHoD can be made or started: " + NAME + "."

BESIDE = "An old %s lies beside OpenHoD, and Windows takes it in place of its own: move it out of that folder."   # (no download helps there)


def _folder():
    return os.environ.get("HOD_MSRUNTIME_FOLDER") or os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32")   # (named: tests)


def version(path):
    """(major, minor) of a DLL's file version, None when it has none or isn't there."""
    dll, size = ctypes.WinDLL("version"), 0
    if os.path.isfile(path):
        size = dll.GetFileVersionInfoSizeW(ctypes.c_wchar_p(path), None)
    if not size:
        return None
    data, at, length = ctypes.create_string_buffer(size), ctypes.c_void_p(), ctypes.c_uint()
    if not dll.GetFileVersionInfoW(ctypes.c_wchar_p(path), 0, size, data) or \
            not dll.VerQueryValueW(data, ctypes.c_wchar_p("\\"), ctypes.byref(at), ctypes.byref(length)) or length.value < 12:
        return None
    high = ctypes.cast(at, ctypes.POINTER(ctypes.c_uint32))[2]   # (VS_FIXEDFILEINFO.dwFileVersionMS)
    return high >> 16, high & 0xFFFF


def problem(program=None):
    """'' when Windows has it, else the sentence for the player. program: files beside it count too, as Windows looks there first."""
    if os.name != "nt" or gamepaths.under_wine():   # (Wine and Proton have their own, with version numbers of their own)
        return ""
    beside = os.path.dirname(os.path.abspath(program)) if program else None
    old = False
    for name in FILES:
        have = version(os.path.join(beside, name)) if beside else None
        if have and have < NEEDED:
            return BESIDE % name
        have = have or version(os.path.join(_folder(), name))
        if not have:
            return MISSING
        old = old or have < NEEDED
    return TOO_OLD if old else ""


def open_download():
    return apprun.open_url(URL)
