"""Tests for forkidentity.py (OpenHoD's hodmods\\identity.txt): entries, the file's text against the fork's parser
rules (src/hod/ids/registry.cpp ParseIdentity), write-when-changed, find, and saveconvert reading its chapter lines."""
import json
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import forkidentity as fi, itemslots, saveconvert  # noqa: E402

FAILS = []
U1 = "11111111-1111-4111-8111-111111111111"
U2 = "22222222-2222-4222-8222-222222222222"
U3 = "33333333-3333-4333-8333-333333333333"
U4 = "44444444-4444-4444-8444-444444444444"
U5 = "55555555-5555-4555-8555-555555555555"
KINDS = {"enemy", "item", "chapter", "character", "package", "cloneclass"}   # (uuid.cpp kWords)


def check(ok, what, got=None):
    if not ok:
        FAILS.append(what)
        print("FAIL:", what, "" if got is None else repr(got))


def fork_parse(text):
    """The fork's ParseIdentity, line for line: [(kind, number, uuid, name)] and the refused line numbers."""
    out, bad = [], []
    for no, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r \t")
        s = line.lstrip(" \t")
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^[ \t]*(\S+)[ \t]+(\S+)[ \t]+(\S+)(?:[ \t]+(.*))?$", line)
        if not m or m.group(1) not in KINDS or not re.match(r"^[0-9]{1,9}\Z", m.group(2)) or \
                not re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z", m.group(3)):
            bad.append(no)
            continue
        out.append((m.group(1), int(m.group(2)), m.group(3), m.group(4) or ""))
    return out, bad


def main():
    glyph, weapon = itemslots.KINDS["glyph"], itemslots.KINDS["weapon"]
    nums = {"glyph": {U1: 8, U2: 3},                   # (3 is an official glyph: left out)
            "weapon": {U3: weapon.count,                # (past the stock range: the extension id, items.h)
                       U2: weapon.count + itemslots.EXT_SPAN},   # (past the extension span: left out)
            "chapter": {U4: 40, U1: 5},                 # (5 is official: left out)
            "package": {U5: 64, U2: 7},                 # (7 is an official DLC: left out)
            "enemy_record": {U3: 200}, "character": {U4: 17}}   # (not written)
    ext = 0x10000 + (3 << 20)   # (the fork's items.h: 0x10000 + (type << 20) + (index - range), weapons type 3)
    e = fi.entries(nums)
    check(e == [("package", 64, U5), ("chapter", 40, U4), ("item", glyph.base + 8, U1), ("item", ext, U3)],
          "entries: kinds, ids, order; an extension id", e)

    names = {U1: "Refectio\nnew line", U4: "  Forty   Rooms ", U5: None}
    t = fi.text(nums, names.get)
    got, bad = fork_parse(t)
    check(not bad, "text: every line the fork's parser accepts", bad)
    check(got == [("package", 64, U5, ""), ("chapter", 40, U4, "Forty Rooms"),
                  ("item", glyph.base + 8, U1, "Refectio new line"), ("item", ext, U3, "")],
          "text: fields and one-line names", got)
    check(t.startswith("#") and t.endswith("\n") and "\r" not in t, "text: comment header, LF")
    check(fi.text({}) == fi.HEADER, "text: an empty numbering is the header only")

    tmp = tempfile.mkdtemp(prefix="fkid_")
    try:
        exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(exe))
        p = fi.path_for(exe)
        check(p == os.path.join(tmp, "game", "hodmods", "identity.txt"), "path_for: the exe folder's hodmods", p)
        check(fi.find(exe, os.path.join(tmp, "content")) is None, "find: none")
        check(fi.write(exe, nums, names.get) is True and os.path.isfile(p), "write: made with its folder")
        check(fi.write(exe, nums, names.get) is False, "write: unchanged text not written again")
        with open(p, "rb") as f:
            check(f.read().decode("utf-8") == t, "write: the text, byte for byte")
        check(not os.path.exists(p + ".tmp"), "write: no temp file left")
        check(fi.write(exe, {"chapter": {U4: 41}}) is True, "write: a changed numbering is written")
        check(saveconvert.read_identity(p) == {41: U4}, "saveconvert reads the chapter line", saveconvert.read_identity(p))
        check(fi.find(exe, None) == p, "find: the exe folder's")
        os.remove(p)
        content = os.path.join(tmp, "content")
        os.makedirs(os.path.join(content, "hodmods"))
        q = os.path.join(content, "hodmods", "identity.txt")
        open(q, "w").write("chapter 40 %s Forty\n" % U4)
        check(fi.find(exe, content) == q, "find: the content folder's when the exe folder has none")

        ip = fi.items_path_for(exe)   # (items.json: itemslots.items_decls)
        check(ip == os.path.join(tmp, "game", "hodmods", "items.json"), "items_path_for: the exe folder's hodmods", ip)
        check(fi.write_items(exe, None) is False and not os.path.exists(ip), "write_items: nothing, no file")
        d = {"version": 1, "items": [{"uuid": U1, "id": ext, "kind": "weapon"}], "layouts": []}
        check(fi.write_items(exe, d) is True and json.load(open(ip, encoding="utf-8")) == d, "write_items: written")
        check(fi.write_items(exe, d) is False, "write_items: unchanged text not written again")
        with open(ip, "rb") as f:
            check(b"\r" not in f.read(), "write_items: LF")
        check(fi.write_items(exe, {"version": 1, "items": [], "layouts": []}) is True and not os.path.exists(ip),
              "write_items: nothing in it removes the file (no other start's declarations)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("forkidentity: %s (%d failure(s))" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
