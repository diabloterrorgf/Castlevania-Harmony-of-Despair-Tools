"""Writing over the player's files (saves, what the tools keep beside them, the game's settings) when they are marked read-only: copied from
a CD or out of a backup. Windows refuses to replace or delete such a file. The mark is no wish to keep a save as it is: the game takes
it off too (fork src/hod/ports/savefile_game.cpp, B-fork-save-readonly-never-saves). It comes off only when a write was refused because of it,
and is put back when the write fails all the same, so a file that can't be written is left as it was found.

And writing whole files: a file of the player's, or of an installed level, is never opened for writing while it is the only good one (write_whole)."""
import os
import shutil
import stat
import sys
import time
import uuid


def _unmark(path):
    """Takes the read-only mark off -> the file's mode before, or None when it had none (or it can't be taken off)."""
    try:
        mode = os.stat(path).st_mode
        if mode & stat.S_IWUSR:
            return None
        os.chmod(path, mode | stat.S_IWUSR)
        return mode
    except OSError:
        return None


def _mark(path, mode):
    try:
        os.chmod(path, stat.S_IMODE(mode))
    except OSError:
        pass


def replace(tmp, path, keep_mark=False, tries=20, wait=0.1, before=None):
    """os.replace over a file that may be read-only, or held by another program for a moment (tried for 2 s). keep_mark: the new file is
    read-only when the old one was (settings a player locked on purpose). before(): called before each try, may raise."""
    was, kept = None, None
    if keep_mark:
        try:
            mode = os.stat(path).st_mode
            kept = None if mode & stat.S_IWUSR else mode
        except OSError:
            pass
    try:
        for k in range(tries):
            try:
                if before:
                    before()
                os.replace(tmp, path)
                break
            except PermissionError:
                if k == tries - 1:
                    raise
                mode = _unmark(path)
                if mode is None:
                    time.sleep(wait)
                else:
                    was = mode
    except BaseException:
        if was is not None:
            _mark(path, was)
        raise
    if kept is not None:
        _mark(path, kept)


def write_whole(path, data):
    """data (bytes) in the file, or the file as it was: written beside it and on the disk before it takes its place, so a full disk
    or a power cut never leaves half a file, or an empty one, where a good one was."""
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:8])   # (ownfiles.LEFTOVER knows these: one that a power cut leaves counts for nothing)
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:   # (what went wrong before is what is told)
            pass


def write_new(path, data):
    """data in a file of a folder that isn't in use yet. Closed here: open(p, "wb").write(data) says nothing when the disk is full, as a
    small file's bytes are written only when it is closed, and an error of a file that closes by itself is dropped."""
    with open(path, "wb") as f:
        f.write(data)


def remove(path):
    """os.remove, a read-only file too."""
    try:
        os.remove(path)
    except PermissionError:
        was = _unmark(path)
        if was is None:
            raise
        try:
            os.remove(path)
        except OSError:
            _mark(path, was)
            raise


def rmtree(path, ignore_errors=False):
    """shutil.rmtree, read-only files and folders in it too."""
    def again(fn, p, e):
        was = _unmark(p) if isinstance(e, PermissionError) and fn in (os.remove, os.unlink, os.rmdir) else None
        try:
            if was is None:
                raise e
            fn(p)
        except OSError:
            if was is not None:
                _mark(p, was)
            if not ignore_errors:
                raise
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=again)
    else:
        shutil.rmtree(path, onerror=lambda fn, p, info: again(fn, p, info[1]))


def plain(e):
    """An error for the player: a refused file or folder in plain words, anything else as it is."""
    at = getattr(e, "filename2", None) or getattr(e, "filename", None)
    if not isinstance(e, PermissionError) or not isinstance(at, str):
        return str(e)
    return ("HoD Tools can't write in %s: another program may have a file there open (a backup or sync program, for example), or "
            "the folder is protected. Close that program, or allow writing to the folder, and try again" % (os.path.dirname(at) or at))
