"""How the tools start one another: as Python scripts in this checkout, as commands of the one compiled program
(hodtools.exe, built by tools/build_exe.py with Nuitka) in the release package. Nothing needs Python on a player's
machine then, and nothing is downloaded."""
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPILED = "__compiled__" in globals()   # (Nuitka sets it in every module it compiles)

# command -> the script that does it (a path under tools/)
SCRIPTS = {
    "editor-server": ("editor", "server.py"),
    "loader-server": ("modloader", "modloader.py"),
    "play": ("play_chapter.py",),
    "extract-library": ("extract_library.py",),
    "extract-portraits": ("extract_portraits.py",),
    "extract-sprites": ("extract_sprites.py",),
    "extract-gimmick-sprites": ("extract_gimmick_sprites.py",),
    "use-game": ("use_game.py",),
    "hodsense-pad": ("hodsense", "paddaemon.py"),   # (Game-sense's ViGEm pad daemon)
    "hodsense-softpad": ("hodsense", "softpad.py"),   # (its software pads: no driver)
}


def program():
    """The running program's own file: the compiled hodtools(.exe) (sys.executable does not name it there)."""
    if os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf))
        if n:
            return buf.value
    elif os.path.exists("/proc/self/exe"):
        return os.path.realpath("/proc/self/exe")
    return os.path.abspath(sys.argv[0])


def allow_ctrl_c():
    """Ctrl+C reaches this program (and what it starts) even when whatever started it had it switched off: Windows
    passes "ignore Ctrl+C" on to child processes."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
        except (AttributeError, OSError):
            pass


def open_url(url):
    """Open a page in the default browser, started from the user's home folder: a browser that was not running yet
    keeps the folder it was started from as its own, and would hold the tools' folder (it could not be deleted)."""
    home = os.path.expanduser("~")
    if os.name == "nt":
        try:
            os.startfile(url, "open", cwd=home)
            return True
        except (OSError, TypeError, ValueError):
            pass
    import subprocess
    for opener in (["xdg-open"], ["open"]):
        try:
            subprocess.Popen(opener + [url], cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            continue
    import webbrowser
    return webbrowser.open(url)


def run_child(cmd, cwd=None):
    """Run a command and wait for it; Ctrl+C stops it too (and leaves no server running): its exit code, or 130."""
    import subprocess
    proc = subprocess.Popen(cmd, cwd=cwd)
    try:
        while True:   # (in short waits: on Windows a plain wait does not notice Ctrl+C until the child ends)
            try:
                return proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
    except KeyboardInterrupt:
        try:
            proc.wait(timeout=3)   # (it got the Ctrl+C too: let it end on its own first)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        raise


def command(name, *args):
    """The command line that runs one of the tools' commands."""
    if name not in SCRIPTS:
        raise ValueError("no such command: %s" % name)
    if COMPILED:
        return [program(), name, *args]
    return [sys.executable, "-I", os.path.join(TOOLS, *SCRIPTS[name]), *args]
