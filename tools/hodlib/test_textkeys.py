"""Tests for hodlib/textkeys.py: the text_keys block, rows pinned across starts, the fork's file text (its parser is
the fork's src/hod/textkeys.cpp, tested in src/hod/tests/test_textkeys.cpp with the same format), and a manifest with
the block through hodmod.parse_manifest.  Run: py -3 -I tools/hodlib/test_textkeys.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import textkeys  # noqa: E402

FAILS = []


def check(ok, what):
    if not ok:
        FAILS.append(what)
        print("FAIL", what)


A = "0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978"
B = "11111111-2222-4333-8444-555555555555"


def raises(f, *a):
    try:
        f(*a)
    except ValueError:
        return True
    return False


# ---- the block
got = textkeys.parse_block({"menu.help_1": "Open the gate.", "sign": {"en": "A cave.", "ja": "洞窟"}})
check(got == {"menu.help_1": {"en": "Open the gate."}, "sign": {"en": "A cave.", "ja": "洞窟"}}, "parse")
for bad, what in [({}, "empty"), ([], "not an object"), ({"a b": "x"}, "a key with a space"), ({"k" * 65: "x"}, "key 65"),
                  ({"k": ""}, "empty text"), ({"k": {"pt": "x"}}, "a language not of the six"), ({"k": {}}, "no text"),
                  ({"k": "a\tb"}, "a tab"), ({"k": "x" * 1024}, "1024 bytes"), ({"k": "é" * 512}, "1024 UTF-8 bytes"),
                  ({"k": 5}, "a number")]:
    check(raises(textkeys.parse_block, bad), "refused: " + what)
check(textkeys.parse_block({"k": "line\nline"}) == {"k": {"en": "line\nline"}}, "a newline is kept")
check(textkeys.parse_block({"k": "x" * 1023}), "1023 bytes")

# ---- rows and pins
rows, pins = textkeys.assign([(A, {"b": {"en": "B"}, "a": {"en": "A"}}), (B, {"a": {"en": "other"}})], {})
check({n: (u, k) for n, (u, k, _t) in rows.items()} == {0: (A, "a"), 1: (A, "b"), 2: (B, "a")}, "first start: rows 0-2")
check(pins == {A + "/a": 0, A + "/b": 1, B + "/a": 2}, "pins")
# B off; A gets a new key: A's keys keep their rows, B's row 2 stays reserved, the new key takes 3
rows2, pins2 = textkeys.assign([(A.upper(), {"a": {"en": "A"}, "b": {"en": "B"}, "c": {"en": "C"}})], pins)
check({n: k for n, (_u, k, _t) in rows2.items()} == {0: "a", 1: "b", 3: "c"} and pins2[B + "/a"] == 2,
      "keys keep their rows; a mod that is off keeps its pins")
rows3, _ = textkeys.assign([(B, {"a": {"en": "other"}})], pins2)
check(list(rows3) == [2], "B back on: its old row")
check(raises(textkeys.assign, [("", {"a": {"en": "x"}})], {}), "a mod with no uuid")
check(textkeys.text_id(3) == 0xFFFE0003, "the text id")

# ---- the file
txt = textkeys.fork_text({1: (A, "b", {"ja": "洞", "en": "x\\y\nz"}), 0: (A, "a", {"de": "d"})})
check(txt == "textkeys 1\n"
             "key 0000 %s a\ntext 0000 de d\n"
             "key 0001 %s b\ntext 0001 en x\\\\y\\nz\ntext 0001 ja 洞\n" % (A, A), "file text: rows sorted, "
      "languages in order, escapes")
check(textkeys.fork_text({}) == "", "no rows: no file")
rows4, _ = textkeys.assign([], {})
check(rows4 == {}, "no mods")

# ---- pins on disk
with tempfile.TemporaryDirectory() as d:
    check(textkeys.load_pins(d) == {}, "no pins file")
    textkeys.save_pins(d, {A + "/a": 7, "bad": -1})
    check(textkeys.load_pins(d) == {A + "/a": 7}, "pins read back (out-of-range ones dropped)")
    with open(os.path.join(d, textkeys.PINS_FILE), "w") as f:
        f.write("[")
    check(textkeys.load_pins(d) == {}, "a damaged pins file")

# ---- the manifest block
from hodlib import hodmod  # noqa: E402
base = {"format": "hodmod", "format_version": 1, "id": "tk-test", "title": "Text keys test", "version": 1, "uuid": A}
try:
    p = hodmod.parse_manifest(dict(base, needs=["text-keys"], text_keys={"hello": "Hello"}), set())
    check(p["text_keys"] == {"hello": {"en": "Hello"}}, "manifest: the block")
except hodmod.PatchError as e:
    check(False, "manifest refused: %s" % e)
for m, what in [(dict(base, text_keys={"hello": "Hello"}), "the block without the need"),
                (dict(base, needs=["text-keys"]), "the need without the block"),
                (dict(base, needs=["text-keys"], text_keys={"a b": "x"}), "a bad key")]:
    try:
        hodmod.parse_manifest(m, set())
        check(False, "manifest: refused: " + what)
    except hodmod.PatchError:
        pass

print("test_textkeys: %s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
