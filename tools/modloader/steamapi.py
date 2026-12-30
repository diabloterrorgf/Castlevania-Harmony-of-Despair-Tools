"""Whether the Steam client runs on this PC and somebody is signed in, for the Online window. The game talks to Steam itself."""
import ctypes
import sys


def client_status():
    """Whether the Steam client runs and someone is signed in, without starting Steam's library (the registry the
    client keeps: HKCU\\Software\\Valve\\Steam\\ActiveProcess pid / ActiveUser)."""
    if sys.platform != "win32":
        return {"running": False, "signed_in": False}
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as k:
            pid = winreg.QueryValueEx(k, "pid")[0]
            user = winreg.QueryValueEx(k, "ActiveUser")[0]
    except OSError:
        return {"running": False, "signed_in": False}
    return {"running": bool(pid) and _pid_alive(pid), "signed_in": bool(user)}


def _pid_alive(pid):
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)
