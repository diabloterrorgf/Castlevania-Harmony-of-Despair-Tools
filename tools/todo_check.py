"""todo_check.py: flag to-do items that are marked open although the evidence says they are closed.

Design: docs/research/TODO_TRACKING.md. Read-only: it never edits a file.

    py -3 -I tools/todo_check.py                     stale report (both parts below)
    py -3 -I tools/todo_check.py --open [--area A]   open ledger items, by priority (after the migration)
    py -3 -I tools/todo_check.py --item ID           one item: its rows and the commits that name it
                                                     (a T-/C-/B- id, or an owed-game-tests number)
    py -3 -I tools/todo_check.py --notes DIR         also scan a notes folder's .md files for pointers

Part 1, ledgers (after the migration). Ids: T-<area>-<slug> in docs/start_here/TASKS.md (+ TASKS_HISTORY.md),
C-<area>-<slug> in docs/research/TEST_STATUS_INDEX.md, B-<area>-<slug> in docs/research/proxy_notes/KNOWN_BUGS.md
(+ KNOWN_BUGS_HISTORY.md). Flags: duplicate ids; a row still open although the newest commit trailer for it closes
it ("Closes: T-x", "Fixes: B-x", "Drops: <id>", "Checked: C-x PASS"; "Reopens: <id>" cancels an older close; a
PARTIAL or FAIL check closes nothing and replaces an older PASS); trailers naming an id no ledger or history file has;
ids in start-here files,
the ledgers and a notes folder that no ledger has ("dangling"), or that a line calls open while the ledger says closed.
Accepted limits and watch items are "standing": neither open nor closed.
Part 2, legacy (works on today's files): the numbered items of owed-game-tests.md. An item counts as closed when its
newest mark says PASS / OBSOLETE / superseded / no game needed, when a "Results" section of that file says "<n> PASS",
or when the 2026-12-05 triage lists it as done later / obsolete / no game needed (its "still owed" list wins). Lines
in start-here files, KNOWN_BUGS.md and TEST_STATUS_INDEX.md that call such an item owed are flagged, and so are items
whose own mark says owed while a later section of the file closes them, and open items with PASS result rows.
Part 2 is skipped once the file is frozen (a "**Frozen" line in its first 10 lines; TODO_TRACKING.md §7 M5).
Every flag is a lead, not a verdict. Exit code 0 (a report); --strict returns 1 when anything is flagged.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS = "docs/start_here/TASKS.md"
TASKS_HISTORY = "docs/start_here/TASKS_HISTORY.md"
CHECKS = "docs/research/TEST_STATUS_INDEX.md"
BUGS = "docs/research/proxy_notes/KNOWN_BUGS.md"
BUGS_HISTORY = "docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md"
LEDGERS = (TASKS, TASKS_HISTORY, CHECKS, BUGS, BUGS_HISTORY)
OWED = "docs/start_here/enemy_maker_scripts/owed-game-tests.md"
RESULTS = "docs/start_here/enemy_maker_scripts/game-test-results.md"
POINTER_FILES = ["docs/start_here/*_START_HERE.md", "docs/start_here/MULTI_INSTANCE_HARNESS.md", TASKS, CHECKS, BUGS]

ID_RE = re.compile(r"\b([TCB])-[a-z0-9]+(?:-[a-z0-9]+)+\b")
TRAILER_RE = re.compile(r"^(Closes|Fixes|Drops|Reopens|Checked):[ \t]*(.+)$", re.M)
VERDICT_RE = re.compile(r"(C-[a-z0-9]+(?:-[a-z0-9]+)+)[ \t]+(PASS|PARTIAL|FAIL)\b")
STRIKE_RE = re.compile(r"~~.*?~~")
OPEN_WORDS = re.compile(r"\b(owed|open|todo|to do|not (?:yet )?(?:built|run|tried)|still)\b", re.I)


def read(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def git_log(args):
    try:
        r = subprocess.run(["git", "-C", ROOT, "log"] + args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
        return r.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


# ---------------------------------------------------------------- part 1: ledgers

def table_rows(text):
    """Yield (line_no, {header: cell}, section, line) for markdown table rows (not the header or rule line)."""
    section, header = "", None
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            section, header = line.lstrip("#").strip(), None
            continue
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        yield n, dict(zip(header, cells)), section, line


def task_state(status):
    s = re.sub(r"[*`]", "", status).strip().lower()   # **done 12-06** reads as done
    return "closed" if s.startswith("done") or s.startswith("dropped") else "open"


def check_state(status):
    s = status.lower()
    if re.search(r"owed|partial|fail|pending|needs\b", s):
        return "open"
    if re.search(r"pass|offline-proven|no game check needed|obsolete|superseded|dropped", s):
        return "closed"
    return "open"


def bug_items(text, history=False):
    """Yield (id, state, section) for bullets that start with **B-...**. The state comes from the nearest `#`/`##`
    heading (Open, Accepted limits, Watch items), so `### Proxy` under `## Open` stays open."""
    section, top = "", ""
    for line in text.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip()
            if len(line) - len(line.lstrip("#")) <= 2:
                top = section
            continue
        m = re.match(r"\s*[-*]\s+\**(B-[a-z0-9-]+)", line)
        if m and ID_RE.fullmatch(m.group(1)):
            if history:
                state = "closed"
            else:
                state = "open" if top.lower().startswith("open") else "standing"
            yield m.group(1), state, section


def load_ledgers():
    """{id: [(file, line_no, state, status, pri, line)]}; state is open / closed / standing."""
    items = {}
    for rel, state_of in ((TASKS, task_state), (TASKS_HISTORY, None), (CHECKS, check_state)):
        text = read(rel)
        if text is None:
            continue
        for n, row, section, line in table_rows(text):
            m = ID_RE.fullmatch(row.get("id", "").strip("`* "))
            if m:
                status = row.get("status", "")
                state = "closed" if state_of is None else state_of(status)
                items.setdefault(m.group(0), []).append((rel, n, state, status, row.get("pri", ""), line))
    for rel, hist in ((BUGS, False), (BUGS_HISTORY, True)):
        text = read(rel)
        if text is None:
            continue
        lines = text.splitlines()
        n_of = {}
        for n, line in enumerate(lines, 1):
            m = re.match(r"\s*[-*]\s+\**(B-[a-z0-9-]+)", line)
            if m:
                n_of.setdefault(m.group(1), n)
        for i, state, section in bug_items(text, hist):
            n = n_of.get(i, 0)
            items.setdefault(i, []).append((rel, n, state, section, "", lines[n - 1] if n else ""))
    return items


def trailer_events(since):
    """(hash, subject, kind, id, closes) oldest first. closes is True (a close, or Checked PASS) or False (Reopens, or
    a Checked PARTIAL / FAIL: a newer verdict that closes nothing replaces an older PASS)."""
    out = git_log(["--reverse", "--since=" + since, "--format=%h%x1f%s%x1f%b%x1e"])
    for rec in out.split("\x1e"):
        parts = rec.strip().split("\x1f")
        if len(parts) < 3:
            continue
        h, subj, body = parts[0], parts[1], parts[2]
        for kind, rest in TRAILER_RE.findall(body):
            if kind == "Checked":
                for m in VERDICT_RE.finditer(rest):
                    yield h, subj, kind, m.group(1), m.group(2) == "PASS"
                continue
            for m in ID_RE.finditer(rest):
                yield h, subj, kind, m.group(0), kind != "Reopens"


def pointer_lines(notes_dir):
    files = []
    for pat in POINTER_FILES:
        files += sorted(glob.glob(os.path.join(ROOT, pat)))
    if notes_dir:
        files += sorted(glob.glob(os.path.join(notes_dir, "*.md")))
    seen = set()
    for p in files:
        p = os.path.normpath(p)
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        r = os.path.relpath(p, ROOT).replace("\\", "/")
        r = p if r.startswith("..") else r
        with open(p, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f, 1):
                yield r, n, line.rstrip("\n")


def ledger_report(since, notes_dir):
    items = load_ledgers()
    if not items:
        return ["(ledgers: no T-/C-/B- ids yet: the migration in TODO_TRACKING.md has not run; part 1 skipped)"]
    flags = []
    for i, recs in sorted(items.items()):
        if len(recs) > 1:
            flags.append("DUPLICATE %s: %s" % (i, "; ".join("%s:%s" % (r[0], r[1]) for r in recs)))
    last = {}
    for h, subj, kind, i, closes in trailer_events(since):
        if i not in items:
            flags.append("UNKNOWN ID %s in commit %s (%s): %s" % (i, h, kind, subj[:80]))
            continue
        if closes is not None:
            last[i] = (h, subj, kind, closes)
    for i, (h, subj, kind, closes) in sorted(last.items()):
        if not closes:
            continue
        for r in items[i]:
            if r[2] == "open":
                flags.append("STALE %s: %s:%s still open (%s), but commit %s says %s%s: %s" % (
                    i, r[0], r[1], r[3][:40], h, kind, " PASS" if kind == "Checked" else "", subj[:70]))
    own = {(r[0], r[1]) for recs in items.values() for r in recs}
    for path, n, line in pointer_lines(notes_dir):
        if (path, n) in own:
            continue
        clean = STRIKE_RE.sub("", line)
        for m in ID_RE.finditer(clean):
            i = m.group(0)
            if i not in items:
                flags.append("DANGLING %s: %s:%s points to an id no ledger has" % (i, path, n))
            elif all(r[2] == "closed" for r in items[i]) and OPEN_WORDS.search(clean):
                flags.append("POINTER %s: %s:%s calls it open; the ledger says closed" % (i, path, n))
    return flags


# ---------------------------------------------------------------- part 2: legacy owed numbers

NUM_RE = re.compile(r"(?<![\w.#x$+-])([1-9]\d{0,2})(?:\s*-\s*([1-9]\d{0,2}))?"
                    r"(?![\w.%:]|\s*(?:px|ms|s\b|MiB|KiB|HP|fps|frames?\b))")
CLOSED_MARK = re.compile(r"\bPASS\b|OBSOLETE|superseded|no game (?:check )?needed|nothing left to run", re.I)
OPEN_MARK = re.compile(r"still owed|not run|not judged|\bFAIL\b|needs the user|\bpartial\b|in part\b|not measured|"
                       r"never run|not tried|(?-i:\bONLINE\b)", re.I)
CLOSING_PAREN = re.compile(r"\([^()]*\b(?:PASS|OBSOLETE|passed|done)\b[^()]*\)", re.I)


def numbers(text, lo=1, hi=400):
    found = []
    for m in NUM_RE.finditer(text):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if lo <= a <= hi and a <= b <= hi and b - a <= 60:
            found += range(a, b + 1)
    return found


def leading_marks(rest):
    marks = []
    while rest.startswith("("):
        depth, end = 0, None
        for k, ch in enumerate(rest):
            depth += ch == "("
            depth -= ch == ")"
            if depth == 0:
                end = k
                break
        if end is None:
            break
        marks.append(rest[1:end])
        rest = rest[end + 1:].lstrip()
    return marks


def parse_owed():
    """({n: (line_no, closed, why, first_mark)}, in-file flags) from owed-game-tests.md."""
    text = read(OWED)
    if text is None:
        return {}, []
    lines = text.splitlines()
    items, inner = {}, []
    for n, line in enumerate(lines, 1):
        m = re.match(r"(\d{1,3})\.\s+(.*)", line)
        if not m or int(m.group(1)) in items:   # the first list is canonical; later "Item 301, ..." re-items repeat
            continue
        marks = leading_marks(m.group(2))
        first = marks[0] if marks else ""
        closed = bool(first) and bool(CLOSED_MARK.search(first)) and not OPEN_MARK.search(first)
        items[int(m.group(1))] = (n, closed, ("mark: " + first[:70]) if closed else "", first)
    in_results = False
    triage_closed, triage_open, results_closed = {}, set(), {}
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            in_results = line.startswith("## Results")
            continue
        m = re.match(r"- (Done later|Obsolete|No game needed|Still owed|Needs the user|Online)\b", line)
        if m:
            body, k = line, n
            while k < len(lines) and lines[k].startswith("  "):
                body += " " + lines[k].strip()
                k += 1
            body = re.split(r";\s*character-host", body.split(":", 1)[1])[0]
            closes = m.group(1) in ("Done later", "Obsolete", "No game needed")
            for seg in body.split(","):
                if closes and "in part" in seg:
                    continue
                for num in numbers(re.sub(r"\(.*?\)", "", seg) if closes else seg):
                    if closes:
                        triage_closed[num] = "%s:%d triage list" % (OWED, n)
                    else:
                        triage_open.add(num)
        if in_results:
            for m in re.finditer(r"((?:\d{1,3}\s*/\s*)*\d{1,3})\s+PASS\b", line):
                for num in numbers(m.group(1)):
                    results_closed[num] = "%s:%d Results section" % (OWED, n)
    for num in triage_open:   # the triage's lists overlap (172-223 done later, 207 with 176/188/200 still owed)
        triage_closed.pop(num, None)
    triage_closed.update(results_closed)   # a later Results section wins over both
    for num, why in sorted(triage_closed.items()):
        if num in items and not items[num][1]:
            ln, _, _, first = items[num]
            if re.search(r"still owed", first, re.I):
                inner.append("IN-FILE %s:%d item %d: its mark says still owed, but %s closes it" % (OWED, ln, num, why))
            items[num] = (ln, True, why, first)
    return items, inner


def results_hints(items):
    """Open owed items that have only PASS rows in game-test-results.md (low confidence: other numbering schemes)."""
    text = read(RESULTS) or ""
    hits = {}
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\|\s*(?:owed\s+|item\s+)?(\d{2,3})\s+[a-zA-Z(][^|]*\|\s*\**(PASS|FAIL|PARTIAL)", line)
        if m:
            hits.setdefault(int(m.group(1)), []).append((n, m.group(2)))
    found = []
    for num, (ln, closed, _, _) in sorted(items.items()):
        rows = hits.get(num)
        if closed or not rows or not all(v == "PASS" for _, v in rows):
            continue
        found.append("CHECK %s:%d item %d is open; %s has PASS rows starting '%d ' at lines %s"
                     % (OWED, ln, num, RESULTS, num, ", ".join(str(n) for n, _ in rows[:4])))
    return found


FROZEN_RE = re.compile(r"^\*\*Frozen\b", re.M)


def owed_frozen():
    """True once the to-do migration froze owed-game-tests.md: a line starting **Frozen in its first 10 lines. Its open
    items are C-em-<n> rows in the index from then on, so the legacy numbers are history, not claims."""
    text = read(OWED)
    return bool(text) and bool(FROZEN_RE.search("\n".join(text.splitlines()[:10])))


def legacy_report(notes_dir):
    if owed_frozen():
        return ["(legacy: owed-game-tests.md is frozen; its open items are C-em-<n> rows in %s)" % CHECKS]
    items, flags = parse_owed()
    if not items:
        return ["(legacy: owed-game-tests.md not found)"]
    for path, n, line in pointer_lines(notes_dir):
        clean = CLOSING_PAREN.sub("", STRIKE_RE.sub("", line))
        nums = set()
        for m in re.finditer(r"\bowed\b(?!-)", clean, re.I):
            if re.search(r"§|KST", clean[max(0, m.start() - 40):m.start()]):
                continue   # a results-section name ("§ ... KST owed items ..."): evidence, not a claim
            tail = re.split(r"\||\.\s|;\s|\bPASS\b", clean[m.end():m.end() + 110])[0]
            nums.update(numbers(tail, lo=100))
        for num in sorted(nums):
            it = items.get(num)
            if it and it[1]:
                flags.append("DISAGREE %s:%d says owed %d; %s closes it" % (path, n, num, it[2] or OWED))
    return flags + results_hints(items)


# ---------------------------------------------------------------- queries

def show_open(area):
    items = load_ledgers()
    if not items:
        print("No T-/C-/B- ids yet (not migrated). Today: the coordinator start-here (status, section 4), "
              "TEST_STATUS_INDEX.md, owed-game-tests.md, KNOWN_BUGS.md.")
        return
    rows = []
    for i, recs in items.items():
        if area and not i.startswith(i[0] + "-" + area + "-"):
            continue
        for f, n, state, status, pri, line in recs:
            if state == "open":
                rows.append((pri if pri.isdigit() else "9", i, status, f, n))
    for pri, i, status, f, n in sorted(rows):
        print("%s  %-40s %-30s %s:%s" % (pri if pri != "9" else "-", i, status[:30], f, n))


def show_item(key):
    if ID_RE.fullmatch(key):
        recs = load_ledgers().get(key, [])
        for f, n, state, status, pri, line in recs:
            print("%s:%s [%s] %s" % (f, n, state, line[:200]))
        if not recs:
            print("no ledger row has %s" % key)
        print(git_log(["--format=%h %ad %s", "--date=short", "--fixed-strings", "--grep=" + key]).strip()
              or "(no commit names it)")
        return
    if key.isdigit():
        items, _ = parse_owed()
        it = items.get(int(key))
        if not it:
            print("no owed item %s" % key)
            return
        print("%s:%d item %s: %s" % (OWED, it[0], key, "closed (%s)" % it[2] if it[1] else "open"))
        for f in results_hints({int(key): (it[0], False, "", "")}):
            print(f)
        return
    print("give a T-/C-/B- id or an owed-game-tests number")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--area")
    ap.add_argument("--item")
    ap.add_argument("--notes", help="also scan this notes folder's .md files for pointers")
    ap.add_argument("--since", default="120.days", help="how far back to read commit trailers (git --since)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when anything is flagged")
    a = ap.parse_args()
    if a.open:
        show_open(a.area)
        return 0
    if a.item:
        show_item(a.item)
        return 0
    flags = ledger_report(a.since, a.notes)
    legacy = legacy_report(a.notes)
    real = [f for f in flags + legacy if not f.startswith("(")]
    print("== Part 1: ledgers (T-/C-/B- ids)")
    print("\n".join(flags) if flags else "nothing flagged")
    print("== Part 2: legacy owed numbers (owed-game-tests.md)")
    print("\n".join(legacy) if legacy else "nothing flagged")
    print("== %d flagged. A flag is a lead, not a verdict: open the evidence, then fix the item in its ledger "
          "(docs/research/TODO_TRACKING.md)." % len(real))
    return 1 if (a.strict and real) else 0


if __name__ == "__main__":
    sys.exit(main())
