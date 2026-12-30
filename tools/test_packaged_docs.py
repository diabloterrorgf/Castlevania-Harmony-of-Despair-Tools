"""The release package's docs and examples for mod makers (make_package.ship_docs): every file they point at is in the package, and none
of them tells about this PC, our sessions or private things.

  py -3 -I tools/test_packaged_docs.py

A pointer is a Markdown link, or a path or file name of docs/, examples/ or a .md file in the text. Paths under tools/ are the tools' source, which
the package doesn't have and the reference says so: they must exist in this checkout. NOTES are long design notes that name many of our own files:
they say at their top that those aren't in the package.
"""
import os
import re
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(HERE, "hodsense")]
import hs_private    # noqa: E402
import leakcheck     # noqa: E402
import make_package  # noqa: E402
from hodlib import modpack   # noqa: E402

NOTES = ("docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md", "docs/research/ROM_ART_RECIPES.md", "docs/research/CHEST_POOLS.md")
NOTE = "that aren't in the release package are the tools' own notes"
# Names the reader's own mod or tool makes, or that the text says to be somewhere else.
OTHERS = {"results.md", "README.md", "KITS.md", "NOTICE.md"}   # (NOTICE.md: NOTICE.txt at the package's top)
# Files under tools/ that a start of Game-sense writes, or the reader.
WRITTEN = ("tools/hodsense/data/", "tools/hodsense/hodsense.local.json")
# Words of our own work that no mod maker should read.
OURS = re.compile(r"\bcoordinator\b|\(the user\b|\(user[ ,]|\buser's (card|decision|chat)|\blocal_[0-9a-f]{8}|\b[Hh]odfork|\bgame_train\d|\bRESERVE\b|side-session|"
                  r"[A-Z]:[\\/]+Users[\\/]+(?!<)|_START_HERE\b|KNOWN_BUGS|TEST_STATUS_INDEX|game-test-results")
# The same for NOTES, which our own sessions write into: their notes go into BEHAVIOUR_API_SPEC_NOTES.md and ROM_ART_RECIPES_NOTES.md.
TALK = re.compile(r"\b(Opus|Sonnet|Haiku)\b|\bReserve \d|\bGTC \d|[Uu]ser's OK|\b[Tt]he user (asked|chose|said|accepted|settled|confirmed)|^User(,| rules)|\b(proxy|plan|reserve) session\b|\bDana\b|"
                  r"`?\b[TCB]-(recomp|api|bh|fork|proxy|online|mods|charmods|sense|overlay|loader|tools)-[a-z0-9]|\bwork/[a-z]\w*_1\d|[A-Z]:[\\/]+STEAM|review(er)? round|\d majors?\b|\b[Gg]ame checks? owed|\b[Oo]wed (\(|in (the )?game)|\b[Rr]eserve \d|\brunner \d|\bwork/\w+/|\b[Uu]ser (asked|approved|decision|pick|request)|\bT-docs-", re.M)
FAILED = []


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        FAILED.append(what)


def pointers(text, folder, md):
    """The files a text points at, from the package's top folder: [(as written, [places to look])]."""
    out = []
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text) if md else ():
        if re.search(r"[./]", link) and not re.match(r"[a-z]+:", link):   # ("[x](list)" in a line of code is no link)
            out.append((link, [os.path.normpath(os.path.join(folder, link))]))
    for name in re.findall(r"(?<![\w/.\\<>*-])((?:docs|examples)[/\\][\w./\\-]+)", text):
        name = name.replace("\\", "/").rstrip("./-")
        out.append((name, [os.path.normpath(name)]))
    for name in re.findall(r"(?<![\w/.\\<>*-])([A-Z][A-Z0-9_]+\.md)\b", text):
        out.append((name, None))
    return out


def main():
    with tempfile.TemporaryDirectory() as out:
        make_package.ship_docs(out)
        files = sorted(os.path.relpath(os.path.join(d, f), out).replace("\\", "/") for d, _, fs in os.walk(out) for f in fs)
        names = {f.rsplit("/", 1)[-1] for f in files}
        check("docs/research/behaviour_api/SCRIPT_VALUES.md" in files and "examples/script_features/README.md" in files, "%d files of docs and examples" % len(files))
        gone, source, ours, count = [], [], [], 0
        for rel in files:
            if not rel.endswith((".md", ".lua", ".json", ".c", ".h", ".ps1", ".cmd", ".py")):
                continue
            with open(os.path.join(out, rel), encoding="utf-8") as f:
                text = f.read()
            if rel in NOTES:
                check(NOTE in text[:1500], "%s says which files the package doesn't have" % rel)
                ours += ["%s:%d %s" % (rel, text.count("\n", 0, m.start()) + 1, m.group()) for m in TALK.finditer(text)]
            for m in OURS.finditer(text):
                ours.append("%s:%d %s" % (rel, text.count("\n", 0, m.start()) + 1, m.group()))
            for name, places in pointers(text, os.path.dirname(rel), rel.endswith(".md")):
                count += 1
                if name in OTHERS or rel in NOTES and name.startswith("docs/research/") or re.search(r"/test_\w+\.py$", name):
                    continue
                if not (name in names if places is None else any(os.path.exists(os.path.join(out, p)) for p in places)):
                    gone.append("%s: %s" % (rel, name))
            for name in re.findall(r"(?<![\w/.\\<>*-])(tools/[\w./-]+\.(?:py|lua|h|cpp|json|md|cmd))\b", text):
                if not name.startswith(WRITTEN) and not os.path.exists(os.path.join(ROOT, name)):
                    source.append("%s: %s" % (rel, name))
        packed, refused = 0, []
        for rel in files:   # (as a mod maker does it: hodtools pack <folder>)
            if rel.endswith("/hodmod.json"):
                try:
                    modpack.pack(os.path.join(out, os.path.dirname(rel)))
                    packed += 1
                except (ValueError, OSError) as e:
                    refused.append("%s: %s" % (os.path.dirname(rel), e))
            elif rel.endswith(".hodmod"):
                with zipfile.ZipFile(os.path.join(out, rel)) as z:
                    for n in z.namelist():
                        text = z.read(n).decode("utf-8", "replace")
                        ours += ["%s %s: %s" % (rel, n, m.group()) for m in OURS.finditer(text)]
                        ours += ["%s %s: a private name or number" % (rel, n)] if hs_private.Masker().found(text) else []
        check(packed > 30 and not refused, "each of %d example folders can be packed %s" % (packed, refused))
        check(count > 100 and not gone, "every one of %d pointers leads to a file of the package %s" % (count, sorted(set(gone))))
        check(not source, "every tools/ path is in the source %s" % sorted(set(source)))
        check(not ours, "nothing about our own work in them %s" % ours[:20])
        leaks = [os.path.relpath(p, out) for p in leakcheck.scan([out])]
        check(not leaks, "no file names this PC's user folder %s" % leaks)
        private, found = hs_private.Masker(), []
        if not hs_private.private_words():
            print("skip  the private names (publish/private_words.txt isn't here): account numbers only")
        for rel in files:
            with open(os.path.join(out, rel), encoding="utf-8", errors="replace") as f:
                if private.found(f.read()):
                    found.append(rel)
        check(not found, "no account name or number of the user %s" % found)
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
