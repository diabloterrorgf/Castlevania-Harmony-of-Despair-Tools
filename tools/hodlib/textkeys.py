"""Mod text by name for OpenHoD (T-recomp-fork-text-keys; docs/research/OPENHOD_TEXT_KEYS.md).

A mod's manifest may hold a `text_keys` block (needs "text-keys"):

    "text_keys": {"menu.help_1": "Open the gate.", "sign.cave": {"en": "A cave.", "ja": "..."}}

Each key is the mod's own (keyed by the mod's UUID, so two mods may use the same key). At each start on an OpenHoD
build whose stamp lists "text-keys", the Mod Loader gives every key of the mods that are on a row n (0-0xFFFF; a key
keeps its row across starts: pins in the loader's data folder) and writes HOD_FEATURE_DATA\\kinds\\text_keys.txt, which
the fork's text lookup port reads (src/hod/textkeys.h). The key's text id is 0xFFFE0000 | n: the game API's text.key
gives it to scripts and tools; the lookup answers it in the game's language, else English, else the first given.
"""
import json
import os
import re

FORK_FEATURE = "text-keys"     # (openhod.json "features")
FORK_FILE = "text_keys.txt"    # (HOD_FEATURE_DATA\kinds\text_keys.txt)
FORK_HEADER = "textkeys 1"
PINS_FILE = "text_key_pins.json"   # (the loader's data folder: {"<mod uuid>/<key>": n})
BASE = 0xFFFE0000
ROWS = 0x10000
LANGS = ("en", "ja", "de", "fr", "es", "it")
MAX_KEYS = 4096        # per mod
MAX_TEXT = 1023        # UTF-8 bytes of one string (as text-add's)
KEY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}\Z")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def _text_ok(s):
    if not isinstance(s, str) or not s:
        return False
    if any(ord(c) < 0x20 and c != "\n" or ord(c) == 0x7F for c in s):
        return False
    return len(s.encode("utf-8")) <= MAX_TEXT


def parse_block(block):
    """The manifest's text_keys block -> {key: {lang: text}}. Raises ValueError with the reason."""
    if not isinstance(block, dict) or not block:
        raise ValueError("text_keys: an object of 1-%d keys" % MAX_KEYS)
    if len(block) > MAX_KEYS:
        raise ValueError("text_keys: more than %d keys" % MAX_KEYS)
    out = {}
    for key, val in block.items():
        if not isinstance(key, str) or not KEY_RE.match(key):
            raise ValueError("text_keys: key %r: letters, digits, _ - . (1-64)" % (key,))
        texts = {"en": val} if isinstance(val, str) else val
        if not isinstance(texts, dict) or not texts or set(texts) - set(LANGS):
            raise ValueError("text_keys.%s: a text, or {lang: text} with lang from %s" % (key, " ".join(LANGS)))
        for lang, s in texts.items():
            if not _text_ok(s):
                raise ValueError("text_keys.%s.%s: 1-%d UTF-8 bytes, no control characters except a newline" % (
                    key, lang, MAX_TEXT))
        out[key] = dict(texts)
    return out


def load_pins(data_dir):
    """{"<mod uuid>/<key>": n} kept from earlier starts ({} when none or unreadable)."""
    try:
        with open(os.path.join(data_dir, PINS_FILE), encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(got, dict):
        return {}
    return {k: v for k, v in got.items() if isinstance(k, str) and isinstance(v, int) and 0 <= v < ROWS}


def save_pins(data_dir, pins):
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, PINS_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(pins, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def assign(mods, pins):
    """mods: [(mod uuid, {key: {lang: text}})] of the mods that are on. Returns (rows, pins): rows {n: (uuid, key,
    texts)}; a key keeps its pinned row unless another key of this start holds it, new keys take the lowest free rows.
    pins is the new pin map (the old one plus the new keys; pins of mods that are off are kept, their rows reserved).
    Raises ValueError when a mod has no UUID or more than 65536 keys are needed."""
    pins = dict(pins or {})
    rows, todo = {}, []
    for uuid, keys in mods:
        uuid = (uuid or "").lower()
        if not UUID_RE.match(uuid):
            raise ValueError("a mod with text_keys needs a uuid")
        for key in sorted(keys):
            name = "%s/%s" % (uuid, key)
            n = pins.get(name)
            if n is not None and n not in rows:
                rows[n] = (uuid, key, keys[key])
            else:
                todo.append((name, uuid, key, keys[key]))
    held = set(rows) | set(pins.values())
    free = (n for n in range(ROWS) if n not in held)
    for name, uuid, key, texts in todo:
        n = next(free, None)
        if n is None:   # (every row pinned: rows of mods that are off are given out again)
            n = next((m for m in range(ROWS) if m not in rows), None)
            if n is None:
                raise ValueError("more than %d text keys" % ROWS)
            pins = {k: v for k, v in pins.items() if v != n}
        rows[n] = (uuid, key, texts)
        pins[name] = n
    return rows, pins


def _escape(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n")


def fork_text(rows):
    """The kinds\\text_keys.txt text for rows ({n: (uuid, key, {lang: text})}); "" when there are none."""
    if not rows:
        return ""
    out = [FORK_HEADER]
    for n in sorted(rows):
        uuid, key, texts = rows[n]
        out.append("key %04x %s %s" % (n, uuid, key))
        for lang in LANGS:
            if lang in texts:
                out.append("text %04x %s %s" % (n, lang, _escape(texts[lang])))
    return "\n".join(out) + "\n"


def text_id(n):
    return BASE | n
