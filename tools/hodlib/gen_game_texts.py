"""Writes tools/hodlib/game_texts.json, the list behind "game:text/<name>" (gamenames.find_text), from the game's English
text table (data/text/textres_en.txrc): the texts in WANTED, named by their English text in lower case with dashes.

  .venv/Scripts/python.exe -I tools/hodlib/gen_game_texts.py            add what is missing
  .venv/Scripts/python.exe -I tools/hodlib/gen_game_texts.py --check    exit 1 when something is missing or differs

The list is FROZEN: mods name texts by it. A name already in the file is kept as it is; a new text is added at the end.
To offer a new text, add its (group, line) to WANTED (OPENHOD_FORMAT2_STAGE_KEYS.md D9, Q6: only what a mod needs).
"""
import json
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import gamenames, library, txrc  # noqa: E402

# (group, line) of the texts a mod may name. Group 12 is the stage titles' group, which also holds the warp mirror's
# prompts: line 26 "Enter mirror" (the stock prompt), line 28 "Enter" (the DOOR tag's).
WANTED = ((12, 28), (12, 26), (0, 68), (1, 68))   # (and the name and description of the Shield Rod, which no item of the game uses)


def game_texts():
    with open(os.path.join(library.GAME_DATA, "data", "text", "textres_en.txrc"), "rb") as f:
        return txrc.read(f.read())[1][0]


def complete(have, cats):
    """have: the file's rows; -> the rows with WANTED's missing texts added at the end."""
    rows, taken = [list(r) for r in have], {r[0] for r in have}
    at = {(r[1], r[2]) for r in have}
    for g, n in WANTED:
        if (g, n) in at:
            continue
        title = cats[g][n]
        name = gamenames.slug(title)
        k = 2
        while name in taken:
            name, k = "%s-%d" % (gamenames.slug(title), k), k + 1
        rows.append([name, g, n, title])
        taken.add(name)
    return rows


def render(rows, note):
    return "{\n \"note\": %s,\n \"texts\": [\n%s\n ]\n}\n" % (json.dumps(note, ensure_ascii=False), ",\n".join(
        "  " + json.dumps(r, ensure_ascii=False) for r in rows))


def main(argv):
    with open(gamenames.TEXT_FILE, encoding="utf-8") as f:
        d = json.load(f)
    have, note = d["texts"], d.get("note", "")
    cats = game_texts()
    rows = complete(have, cats)
    wrong = [r[0] for r in have if cats[r[1]][r[2]] != r[3]]
    if "--check" in argv:
        print("game_texts.json %s" % ("misses %d texts: run gen_game_texts.py" % (len(rows) - len(have)) if len(rows) != len(have)
                                      else "names texts the game has otherwise: %s" % ", ".join(wrong) if wrong else "is complete"))
        return 1 if len(rows) != len(have) or wrong else 0
    with open(gamenames.TEXT_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(rows, note))
    print("%d texts (%d new) -> %s" % (len(rows), len(rows) - len(have), gamenames.TEXT_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
