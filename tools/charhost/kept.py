"""Character host templates read without checking them again and again: template.load() for callers that ask often (the
Mod Loader's scan reads every template for every mod).

Not in template.py: every built host module's cache key has that file's bytes in it (build.host_key), so a change there
makes every player's host modules be built again."""
import hashlib
import os
import pickle

from . import template

_LOADED = {}   # (path -> (the file's bytes, the checked template pickled); in memory only)


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def load(name):
    """template.load(name), its errors too. The file is read every time, but checked only when its bytes are not the ones
    checked last: a changed or damaged file is always noticed, whatever its size and time say. Each caller gets a copy
    of its own."""
    path = os.path.join(template.TEMPLATES, name + ".json") if isinstance(name, str) and template.NAME_RE.match(name) \
        else None
    try:
        raw = _bytes(path) if path else None
    except OSError:
        raw = None   # (template.load says what is wrong)
    hit = _LOADED.get(path)
    if hit and raw is not None and hit[0] == raw:
        return pickle.loads(hit[1])
    t = template.load(name, template.TEMPLATES)
    try:
        if raw is not None and _bytes(path) == raw:   # (the same before and after: it is what template.load read)
            _LOADED[path] = (raw, pickle.dumps(t, pickle.HIGHEST_PROTOCOL))
    except OSError:
        pass
    return t


def stamp():
    """The template files as they are now, in one hash of their names and bytes: what was read with the help of the
    templates (a mod naming one, hodmod.Patch) is still right while it is the same."""
    h, folder = hashlib.sha256(), template.TEMPLATES
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if f.endswith(".json"):
            try:
                data = _bytes(os.path.join(folder, f))
            except OSError as e:
                data = ("unreadable: %s" % e).encode("utf-8", "replace")
            h.update(("%s %d " % (f, len(data))).encode("utf-8", "replace") + data)
    return h.hexdigest()
