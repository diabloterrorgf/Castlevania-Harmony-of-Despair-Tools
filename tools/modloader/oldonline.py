"""The settings of HarmonyRecomp v0.6.0 back as the player had them, for one more release (user, 2026-12-26: its online window is
taken out). Up to 0.10 the Mod Loader's Online window wrote netplay_* lines into that game's harmonyrecomp.toml for one online game
and put the player's own back afterwards, from a backup in loader_data and one beside the file. Somebody who updates in the
middle of such a game, or after a crash in one, still has the changed lines and the backup: this puts them back once that game is
closed. Nothing here writes such lines any more."""
import json
import os
import re
import threading

KEYS = ("netplay_enabled", "netplay_server", "netplay_ip", "netplay_peers", "netplay_name", "netplay_remote_port")
BACKUP = "online_toml_backup.json"
SIDE_BACKUP = ".hodtools-online-backup.json"   # (a second copy next to the toml, in the game folder: <toml>+this. It puts them
# back even when loader_data is gone: a fresh tools folder or a moved one)


def side_backup(toml_path):
    """The backup kept next to the game's settings file."""
    return os.path.abspath(toml_path) + SIDE_BACKUP


def _read(path):
    with open(path, "rb") as f:
        raw = f.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    return text.splitlines(), ("\r\n" if "\r\n" in text else "\n"), bom, text.endswith(("\n", "\r"))


def _write(path, lines, nl, bom, final):
    data = nl.join(lines) + (nl if final or not lines else "")
    tmp = path + ".hodtunnel.tmp"
    with open(tmp, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + data.encode("utf-8"))
    os.replace(tmp, path)


_TABLE = re.compile(r"^\s*\[")


def _key_of(line):
    m = re.match(r"\s*([A-Za-z0-9_\-]+)\s*=", line)
    return m.group(1) if m else None


def _set_lines(lines, values):
    """Each key's line: the first top-level one replaced, any others taken out; a missing key goes at the end of the
    top-level keys. A value None takes the key out."""
    end = next((i for i, line in enumerate(lines) if _TABLE.match(line)), len(lines))
    head, tail = lines[:end], lines[end:]
    for key, line in values.items():
        at = [i for i, x in enumerate(head) if _key_of(x) == key]
        if at:
            if line is None:
                head = [x for i, x in enumerate(head) if i not in at]
            else:
                head[at[0]] = line
                head = [x for i, x in enumerate(head) if i not in at[1:]]
        elif line is not None:
            head.append(line)
    return head + tail


def _restore_one(bp, path=None):
    """One backup file's lines put back (path: the settings file it is next to, else the path it names); it goes once they are. Only
    those lines change: the game writes its window size into the same file when it closes. -> the settings file, or None. A damaged
    backup is kept as .bad."""
    try:
        with open(bp, encoding="utf-8") as f:
            backup = json.load(f)
        named, old = backup["path"], backup["lines"]
        if not isinstance(named, str) or not isinstance(old, dict):
            raise TypeError("not a backup")
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        os.replace(bp, bp + ".bad")   # (kept for a look; never blocks the next start)
        return None
    path = path or named
    held = [k for k in KEYS if k in old]   # (an older version's backup lacks the keys it never changed: kept as they are)
    old = {k: v for k, v in old.items() if k in KEYS and (v is None or isinstance(v, str) and _key_of(v) == k and
                                                          not re.search(r"[\r\n]", v))}   # (one line of its own key)
    if os.path.isfile(path):
        lines, nl, bom, final = _read(path)
        _write(path, _set_lines(lines, {k: old.get(k) for k in held}), nl, bom, final)
    for f in {bp, side_backup(path)}:   # (both copies of this file's backup)
        if os.path.isfile(f):
            os.remove(f)
    return path


class Restorer:
    """Looks for backups and puts them back, at once or when the game they belong to is closed. tomls(): the settings files to look
    beside now; one it named earlier is looked at again (the player may choose another game meanwhile). running(toml): whether
    the game that uses this file runs, which could still write it."""
    WAIT, RETRY = 2.0, 30.0   # s

    def __init__(self, data_dir, tomls, running, log):
        self.data_dir, self.tomls, self.running, self.log = data_dir, tomls, running, log
        self.lock = threading.Lock()
        self.seen = {}   # (normalised path -> path)
        self._stop = threading.Event()
        self._thread = None

    def _waiting(self):
        """[(settings file, whether its backup is the one in loader_data)] still to be put back."""
        out = []
        try:
            with open(os.path.join(self.data_dir, BACKUP), encoding="utf-8") as f:
                out.append((str(json.load(f)["path"]), True))
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError):   # (damaged: _restore_one sets it aside)
            out.append(("", True))
        except OSError:   # (can't be read now: neither used nor set aside)
            out.append((None, True))
        return out + [(p, False) for p in list(self.seen.values()) if os.path.isfile(side_backup(p))]

    def _once(self):
        """One try. -> (whether something is still waiting, whether a try failed)."""
        with self.lock:
            left = failed = False
            for path, own in self._waiting():
                try:
                    if path is None:
                        raise OSError("the backup can't be read")
                    if path and self.running(path):
                        left = True
                        continue
                    if own:
                        done = _restore_one(os.path.join(self.data_dir, BACKUP))
                    else:
                        done = _restore_one(side_backup(path), path)
                    if done:
                        self.log("your online settings in %s are back as they were before the last online game" % done)
                except (OSError, ValueError) as e:   # (ValueError: a settings file that is not UTF-8)
                    self.log("could not put the online settings back yet: %s" % e)
                    left = failed = True
            return left, failed

    def restore_when_closed(self):
        for p in self.tomls():
            if p:
                self.seen.setdefault(os.path.normcase(os.path.abspath(p)), os.path.abspath(p))
        if self._once()[0] and not (self._thread and self._thread.is_alive()):
            self._thread = threading.Thread(target=self._later, name="online-restore", daemon=True)
            self._thread.start()

    def _later(self):
        wait = self.WAIT
        while not self._stop.wait(wait):   # (the loader is closing: the next start looks again)
            left, failed = self._once()
            if not left:
                return
            wait = self.RETRY if failed else self.WAIT   # (a file that stays unreadable: not a log line every 2 s)

    def shutdown(self):
        self._stop.set()
